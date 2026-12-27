"""The assistant: questions about your own money, answered by Claude from your data (read-only)."""

import logging
import os

import anthropic
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dates import today as local_today
from app.core.ratelimit import limiter
from app.core.security import get_current_user
from app.models import AssistantUsage, User
from app.schemas import AskIn, AskOut, AssistantStatus
from app.services import assistant, demo

router = APIRouter(prefix="/assistant", tags=["assistant"])
log = logging.getLogger("uvicorn.error")

DAILY_LIMIT = int(os.getenv("ASSISTANT_DAILY_LIMIT", "30"))
# all users together: a ceiling for the bill, whatever anyone does (about $1 a day)
TOTAL_DAILY_LIMIT = int(os.getenv("ASSISTANT_TOTAL_DAILY_LIMIT", "500"))
# demo accounts: enough to try it; all demos together can't use up the questions of real users
DEMO_DAILY_LIMIT = 5
DEMO_TOTAL_DAILY_LIMIT = int(os.getenv("ASSISTANT_DEMO_TOTAL_DAILY_LIMIT", "50"))
HISTORY = 10  # earlier messages sent to the model with a new question

_client = None


def get_client():
    """Dependency: the Anthropic client, made once. None = the assistant is off on this server."""
    global _client
    if _client is None:
        _client = assistant.make_client()
    return _client


def _used_today(db: Session, user: User) -> AssistantUsage | None:
    return db.scalar(
        select(AssistantUsage).where(AssistantUsage.user_id == user.id, AssistantUsage.day == local_today())
    )


def _limit(user: User) -> int:
    return min(DAILY_LIMIT, DEMO_DAILY_LIMIT) if demo.is_demo(user) else DAILY_LIMIT


def _left(user: User, usage: AssistantUsage | None) -> int:
    return max(0, _limit(user) - (usage.count if usage else 0))


def _reserve(db: Session, user: User) -> AssistantUsage:
    """Count the question before it is asked. One UPDATE with the limit inside, so questions sent at the
    same moment can't slip past it, and one that costs money but gets no answer still counts."""
    day = local_today()
    asked = db.scalar(select(func.coalesce(func.sum(AssistantUsage.count), 0)).where(AssistantUsage.day == day))
    if asked >= TOTAL_DAILY_LIMIT:
        log.warning("assistant: the server's daily limit (%s) is reached", TOTAL_DAILY_LIMIT)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant is unavailable")
    if demo.is_demo(user):
        by_demos = db.scalar(
            select(func.coalesce(func.sum(AssistantUsage.count), 0))
            .join(User, User.id == AssistantUsage.user_id)
            .where(AssistantUsage.day == day, User.email.endswith(demo.DOMAIN))
        )
        if by_demos >= DEMO_TOTAL_DAILY_LIMIT:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Assistant daily limit reached")
    if _used_today(db, user) is None:
        db.add(AssistantUsage(user_id=user.id, day=day, count=0))
        try:
            db.commit()
        except IntegrityError:  # another question created today's row a moment ago
            db.rollback()
    taken = db.execute(
        update(AssistantUsage)
        .where(AssistantUsage.user_id == user.id, AssistantUsage.day == day, AssistantUsage.count < _limit(user))
        .values(count=AssistantUsage.count + 1)
        .execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    if not taken:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Assistant daily limit reached")
    usage = _used_today(db, user)
    db.refresh(usage)
    return usage


def _give_back(db: Session, usage: AssistantUsage) -> None:
    """Claude refused or was unreachable: nothing was spent, so the question isn't counted."""
    db.rollback()
    db.execute(
        update(AssistantUsage)
        .where(AssistantUsage.id == usage.id, AssistantUsage.count > 0)
        .values(count=AssistantUsage.count - 1)
        .execution_options(synchronize_session=False)
    )
    db.commit()


@router.get("", response_model=AssistantStatus)
def assistant_status(db: Session = Depends(get_db), user: User = Depends(get_current_user), client=Depends(get_client)):
    """Is the assistant on, and how many questions are left today."""
    return AssistantStatus(
        enabled=client is not None, daily_limit=_limit(user), left_today=_left(user, _used_today(db, user))
    )


@router.post("/ask", response_model=AskOut)
def ask(data: AskIn, db: Session = Depends(get_db), user: User = Depends(get_current_user), client=Depends(get_client)):
    """Answer the last question. The page sends the recent conversation; nothing is stored here."""
    if client is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant is off on this server")
    limiter.hit("assistant", str(user.id), limit=8, window=60)

    messages = [m.model_dump() for m in data.messages][-HISTORY:]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    if not messages or messages[-1]["role"] != "user":
        raise HTTPException(422, "The last message must be the question")
    usage = _reserve(db, user)

    try:
        answer = assistant.ask(client, db, user, messages)
    except assistant.AssistantGaveUp:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant could not answer")
    except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e:
        _give_back(db, usage)
        log.warning("assistant: Claude is busy or unreachable: %s", e)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant is busy")
    except anthropic.APIStatusError as e:
        _give_back(db, usage)
        # a wrong key, no credit left, a model name that doesn't exist: the owner has to act
        log.error("assistant: Claude API error %s: %s", e.status_code, e.message)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant is unavailable")

    return AskOut(answer=answer, left_today=_left(user, usage))
