"""The assistant: questions about your own money, answered by Claude from your data (read-only)."""

import logging
import os

import anthropic
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dates import today as local_today
from app.core.ratelimit import limiter
from app.core.security import get_current_user
from app.models import AssistantUsage, User
from app.schemas import AskIn, AskOut, AssistantStatus
from app.services import assistant

router = APIRouter(prefix="/assistant", tags=["assistant"])
log = logging.getLogger("uvicorn.error")

DAILY_LIMIT = int(os.getenv("ASSISTANT_DAILY_LIMIT", "30"))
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


def _left(usage: AssistantUsage | None) -> int:
    return max(0, DAILY_LIMIT - (usage.count if usage else 0))


@router.get("", response_model=AssistantStatus)
def assistant_status(db: Session = Depends(get_db), user: User = Depends(get_current_user), client=Depends(get_client)):
    """Is the assistant on, and how many questions are left today."""
    return AssistantStatus(enabled=client is not None, daily_limit=DAILY_LIMIT, left_today=_left(_used_today(db, user)))


@router.post("/ask", response_model=AskOut)
def ask(data: AskIn, db: Session = Depends(get_db), user: User = Depends(get_current_user), client=Depends(get_client)):
    """Answer the last question. The page sends the recent conversation; nothing is stored here."""
    if client is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant is off on this server")
    usage = _used_today(db, user)
    if _left(usage) <= 0:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Assistant daily limit reached")
    limiter.hit("assistant", str(user.id), limit=8, window=60)

    messages = [m.model_dump() for m in data.messages][-HISTORY:]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    if not messages or messages[-1]["role"] != "user":
        raise HTTPException(422, "The last message must be the question")

    try:
        answer = assistant.ask(client, db, user, messages)
    except assistant.AssistantGaveUp:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant could not answer")
    except (anthropic.RateLimitError, anthropic.APIConnectionError, anthropic.InternalServerError) as e:
        log.warning("assistant: Claude is busy or unreachable: %s", e)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant is busy")
    except anthropic.APIStatusError as e:
        # a wrong key, no credit left, a model name that doesn't exist: the owner has to act
        log.error("assistant: Claude API error %s: %s", e.status_code, e.message)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Assistant is unavailable")

    if usage is None:
        usage = AssistantUsage(user_id=user.id, day=local_today(), count=0)
        db.add(usage)
    usage.count += 1
    db.commit()
    return AskOut(answer=answer, left_today=_left(usage))
