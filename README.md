# Expense Tracker API

Учёт доходов и расходов: REST API + веб-приложение (PWA) с аккаунтами, бюджетами, регулярными платежами и аналитикой.

**Стек:** Python, FastAPI, SQLAlchemy 2.0, Pydantic v2, JWT-аутентификация, SQLite локально / PostgreSQL на сервере, Docker, Render, pytest.

Подробная пошаговая инструкция (запуск, превью iPhone, деплой): **[ИНСТРУКЦИЯ.md](ИНСТРУКЦИЯ.md)**.

## Запуск

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Документация Swagger: http://127.0.0.1:8000/docs. Там можно потыкать все эндпоинты прямо из браузера.

Тесты:

```bash
pytest -q
```

## Структура

```
app/
  main.py            # создание приложения, подключение роутеров
  database.py        # engine, сессия, get_db
  models.py          # таблицы Category и Transaction
  schemas.py         # Pydantic-схемы запросов и ответов
  routers/
    categories.py    # CRUD категорий
    transactions.py  # CRUD транзакций + фильтры
    stats.py         # баланс, статистика за месяц, тренд
tests/test_api.py
```

## Эндпоинты

### Категории
| Метод | Путь | Описание |
|---|---|---|
| POST | `/categories` | создать `{ "name": "Еда", "type": "expense" }` |
| GET | `/categories?type=expense` | список (фильтр по типу необязателен) |
| GET | `/categories/{id}` | одна категория |
| PATCH | `/categories/{id}` | переименовать |
| DELETE | `/categories/{id}` | удалить (транзакции остаются, но без категории) |

### Транзакции
| Метод | Путь | Описание |
|---|---|---|
| POST | `/transactions` | создать |
| GET | `/transactions` | список с фильтрами и пагинацией |
| GET | `/transactions/{id}` | одна транзакция |
| PATCH | `/transactions/{id}` | частичное обновление |
| DELETE | `/transactions/{id}` | удалить |

Фильтры `GET /transactions`:
`date_from`, `date_to` (YYYY-MM-DD, включительно), `type`, `category_id`, `min_amount`, `max_amount`, `search` (по описанию), `sort` (`date`, `-date`, `amount`, `-amount`), `limit`, `offset`.

### Аккаунт
| Метод | Путь | Описание |
|---|---|---|
| POST | `/auth/register` | регистрация `{email, password}` → токен |
| POST | `/auth/login` | вход → токен |
| GET | `/auth/me` | кто я |

Все остальные эндпоинты требуют заголовок `Authorization: Bearer <token>`, и каждый пользователь видит только свои данные.

### Бюджеты и регулярные платежи
| Метод | Путь | Описание |
|---|---|---|
| GET | `/budgets?year=&month=` | лимиты и сколько потрачено (`ok` / `warning` / `over`) |
| PUT / DELETE | `/budgets/{category_id}` | задать / убрать лимит |
| GET / POST | `/recurring` | список / создать регулярный платёж |
| PATCH / DELETE | `/recurring/{id}` | изменить, поставить на паузу / удалить |
| POST | `/recurring/apply` | создать наступившие платежи (вызывается автоматически) |

### Статистика
| Метод | Путь | Описание |
|---|---|---|
| GET | `/stats/balance?date_from=&date_to=` | доходы, расходы, баланс (без дат — за всё время) |
| GET | `/stats/monthly?year=2026&month=11` | итоги месяца, разбивка по категориям с %, средний расход в день |
| GET | `/stats/trend?months=6` | доходы/расходы по последним N месяцам |

## Примеры

```bash
curl -X POST localhost:8000/categories -H "Content-Type: application/json" \
  -d '{"name":"Еда","type":"expense"}'

curl -X POST localhost:8000/transactions -H "Content-Type: application/json" \
  -d '{"amount":349.90,"type":"expense","date":"2026-11-28","category_id":1,"description":"Lidl"}'

curl "localhost:8000/transactions?date_from=2026-11-01&date_to=2026-11-30&type=expense"
curl "localhost:8000/stats/monthly?year=2026&month=11"
curl "localhost:8000/stats/balance"
```

## Решения, о которых стоит знать

- **Деньги хранятся в `Numeric(12, 2)` и `Decimal`**, а не во `float`, чтобы не было ошибок вида 0.1 + 0.2 = 0.30000000000000004. В JSON суммы приходят строкой (`"349.90"`).
- **Сумма всегда положительная**, а направление задаёт `type` (`income` / `expense`).
- **Категория привязана к типу.** Расход нельзя положить в категорию дохода, API вернёт 422.
- **Средний расход в день** для текущего месяца считается по прошедшим дням, а не по всем дням месяца.

## Идеи для развития

1. Мультивалютность (CZK/EUR/KZT) с курсами ЧНБ.
2. Экспорт/импорт CSV, импорт банковской выписки.
3. Alembic вместо самописной миграции.
4. GitHub Actions: тесты на каждый push.
5. Восстановление пароля по email.
