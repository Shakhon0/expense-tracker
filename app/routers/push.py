"""Turning budget notifications on and off for a device (Web Push)."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import push
from ..auth import get_current_user
from ..database import get_db
from ..i18n import tr
from ..models import PushSubscription, User

router = APIRouter(prefix="/push", tags=["notifications"])


class Keys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class SubscriptionIn(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: Keys


class EndpointIn(BaseModel):
    endpoint: str = Field(max_length=1000)


@router.get("/key")
def public_key(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Открытый ключ сервера: браузер передаёт его службе уведомлений при подписке."""
    return {"public_key": push.vapid_keys(db)[1]}


@router.post("/subscribe", status_code=status.HTTP_201_CREATED)
def subscribe(data: SubscriptionIn, background: BackgroundTasks,
              db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Включить уведомления о бюджетах на этом устройстве. Сразу приходит проверочное уведомление."""
    if not push.allowed_endpoint(data.endpoint):
        raise HTTPException(422, "Unknown push service")
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == data.endpoint))
    if sub is None:
        sub = PushSubscription(endpoint=data.endpoint, user_id=user.id)
        db.add(sub)
    sub.user_id, sub.p256dh, sub.auth = user.id, data.keys.p256dh, data.keys.auth  # same device, new owner/keys
    db.commit()
    private_pem, _ = push.vapid_keys(db)
    payload = {"title": tr(user.lang, "push_test_title"), "body": tr(user.lang, "push_test_body"),
               "url": "/#budgets", "tag": "push-on"}
    background.add_task(push.deliver, [{"endpoint": sub.endpoint, "p256dh": sub.p256dh, "auth": sub.auth}],
                        payload, private_pem, db.get_bind())
    return {"status": "on"}


@router.post("/unsubscribe", status_code=status.HTTP_204_NO_CONTENT)
def unsubscribe(data: EndpointIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Выключить уведомления на этом устройстве."""
    sub = db.scalar(select(PushSubscription).where(
        PushSubscription.endpoint == data.endpoint, PushSubscription.user_id == user.id))
    if sub:
        db.delete(sub)
        db.commit()


@router.post("/status")
def subscription_status(data: EndpointIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Включены ли уведомления для этого устройства у этого пользователя."""
    found = db.scalar(select(PushSubscription.id).where(
        PushSubscription.endpoint == data.endpoint, PushSubscription.user_id == user.id))
    return {"on": found is not None}
