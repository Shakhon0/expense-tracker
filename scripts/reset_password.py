"""Сменить пароль аккаунта в локальной базе.

Запуск (из папки проекта):
    .venv/bin/python -m scripts.reset_password
Пароль вводится скрыто и нигде не сохраняется в открытом виде.
"""

import getpass

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User

with SessionLocal() as db:
    users = db.scalars(select(User).order_by(User.id)).all()
    if not users:
        raise SystemExit("В базе нет ни одного аккаунта — просто зарегистрируйтесь на сайте.")
    print("Аккаунты:")
    for u in users:
        print(f"  {u.id}. {u.email}")
    email = input("Email аккаунта (Enter — первый в списке): ").strip().lower() or users[0].email
    user = next((u for u in users if u.email == email), None)
    if not user:
        raise SystemExit(f"Аккаунт {email} не найден.")

    while True:
        p1 = getpass.getpass("Новый пароль (минимум 8 символов, при вводе не отображается): ")
        if len(p1) < 8:
            print("Слишком короткий, нужно минимум 8 символов.")
            continue
        if getpass.getpass("Повторите пароль: ") != p1:
            print("Пароли не совпадают, попробуйте ещё раз.")
            continue
        break

    user.password_hash = hash_password(p1)
    db.commit()
    print(f"Готово: пароль для {user.email} изменён. Теперь войдите на сайте с новым паролем.")
