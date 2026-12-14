#!/bin/bash
# Двойной клик -> установка зависимостей (первый раз) и запуск сервера
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 не найден. Установи его с https://www.python.org/downloads/ и запусти снова."
  read -p "Нажми Enter, чтобы закрыть..."
  exit 1
fi
if [ ! -d .venv ]; then
  echo "Первый запуск: ставлю зависимости (около минуты)..."
  python3 -m venv .venv || { read -p "Ошибка venv. Enter, чтобы закрыть..."; exit 1; }
  .venv/bin/pip install -q --upgrade pip
fi
# Always make sure dependencies are up to date (fast when nothing changed)
.venv/bin/pip install -q -r requirements-dev.txt || { read -p "Ошибка установки. Enter, чтобы закрыть..."; exit 1; }
(sleep 3 && open "http://127.0.0.1:8000/") &
echo "Сайт: http://127.0.0.1:8000   Превью iPhone: http://127.0.0.1:8000/phone  (чтобы остановить — закрой это окно или нажми Ctrl+C)"
.venv/bin/uvicorn app.main:app --reload
