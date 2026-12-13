# Expense Tracker API

[![tests](https://github.com/Shakhon0/expense-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/Shakhon0/expense-tracker/actions/workflows/tests.yml)

Учёт доходов и расходов: REST API + веб-приложение (PWA) с аккаунтами, счетами в разных валютах (курсы ЧНБ), переводами, бюджетами, целями накоплений, регулярными платежами, аналитикой и автоматическим учётом оплат через Apple Pay.

**Стек:** Python, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, JWT-аутентификация, SQLite локально / PostgreSQL на сервере, Docker, Render, pytest, GitHub Actions.

Живая версия: https://moi-dengi.onrender.com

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
pytest -q                                                    # на SQLite в памяти
TEST_POSTGRES_URL=postgresql://user:pass@localhost/db pytest -q   # те же тесты на PostgreSQL
```

CI (`.github/workflows/tests.yml`) на каждый push запускает тесты дважды: на SQLite и на PostgreSQL. Раз в неделю `.github/workflows/backup.yml` делает зашифрованную копию живой базы и проверяет, что она восстанавливается.

Миграции базы — Alembic. При старте приложение само применяет новые миграции (`app/db_setup.py`). Новая миграция после изменения моделей:

```bash
alembic revision --autogenerate -m "что изменилось"
alembic upgrade head
```

## Структура

```
app/
  main.py            # создание приложения, подключение роутеров
  database.py        # engine, сессия, get_db
  db_setup.py        # применение миграций Alembic при старте
  models.py          # таблицы SQLAlchemy
  schemas.py         # Pydantic-схемы запросов и ответов
  auth.py            # хеширование паролей, JWT, текущий пользователь
  emailer.py         # отправка писем по SMTP
  rates.py           # курсы ЧНБ (загрузка, кэш в базе, пересчёт в кроны)
  routers/
    auth.py          # регистрация, вход, восстановление и смена пароля
    categories.py    # CRUD категорий
    transactions.py  # CRUD транзакций + фильтры + быстрый ввод
    stats.py         # баланс, статистика за месяц, тренд
    budgets.py       # лимиты по категориям
    recurring.py     # регулярные платежи
    data_io.py       # экспорт CSV/Excel, импорт CSV
    accounts.py      # счета, остатки, переводы, курсы
    goals.py         # цели накоплений
    hooks.py         # личные ключи и приём оплат из Apple Pay / Android
  static/            # веб-приложение (PWA)
migrations/          # миграции Alembic
tests/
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
| POST | `/auth/forgot-password` | письмо со ссылкой для сброса пароля (действует 1 час) |
| POST | `/auth/reset-password` | новый пароль по ссылке `{token, password}` → токен |
| POST | `/auth/change-password` | сменить пароль `{current_password, new_password}` |

| DELETE | `/auth/me` | удалить аккаунт и все данные `{password}` |

После смены пароля старые токены перестают работать (выход на других устройствах).

**Защита от перебора** (`app/ratelimit.py`): 5 неверных паролей на один email → вход для него закрыт на 15 минут; не больше 20 попыток входа за 10 минут, 10 регистраций и 5 писем сброса в час с одного IP; 60 оплат в минуту на один ключ Apple Pay. Ответ — `429` с заголовком `Retry-After`.

**Конфиденциальность:** страница `/privacy`; контакт и имя администратора данных берутся из переменных `CONTACT_EMAIL` (иначе `SMTP_USER`) и `OPERATOR_NAME`. Шрифт Onest раздаётся с самого сервера (`app/static/fonts`, лицензия OFL), без Google Fonts.

Все остальные эндпоинты требуют заголовок `Authorization: Bearer <token>`, и каждый пользователь видит только свои данные.

### Бюджеты и регулярные платежи
| Метод | Путь | Описание |
|---|---|---|
| GET | `/budgets?year=&month=` | лимиты и сколько потрачено (`ok` / `warning` / `over`) |
| PUT / DELETE | `/budgets/{category_id}` | задать / убрать лимит |
| GET / POST | `/recurring` | список / создать регулярный платёж |
| PATCH / DELETE | `/recurring/{id}` | изменить, поставить на паузу / удалить |
| POST | `/recurring/apply` | создать наступившие платежи (вызывается автоматически) |

### Счета, переводы, валюты
| Метод | Путь | Описание |
|---|---|---|
| GET | `/accounts` | счета с остатками + общий итог в кронах по курсу ЧНБ |
| POST / PATCH / DELETE | `/accounts`, `/accounts/{id}` | создать / изменить (в т.ч. архив) / удалить пустой |
| GET / POST | `/transfers` | переводы между своими счетами (не доход и не расход) |
| DELETE | `/transfers/{id}` | удалить перевод |
| GET | `/rates?on=` | курсы ЧНБ для CZK, EUR, USD, KZT |

Валюта операции = валюта счёта. У каждого пользователя есть **основная валюта** (`PATCH /auth/settings {base_currency}`: CZK, KZT, EUR или USD, по умолчанию CZK). В каждой операции хранится `amount_base` — сумма в основной валюте по курсу ЧНБ на день операции (пересчёт идёт через кроны); итоги, графики и бюджеты считаются по ней. При смене основной валюты все операции пересчитываются. Курсы кэшируются в таблице `exchange_rates`: ЧНБ спрашивается не чаще раза в день (KZT — раз в месяц), а если он недоступен, берётся последний известный курс.

### Цели накоплений
| Метод | Путь | Описание |
|---|---|---|
| GET / POST | `/goals` | цели с прогрессом, `monthly_needed` — сколько откладывать в месяц |
| PATCH / DELETE | `/goals/{id}` | изменить / в архив / удалить |
| POST | `/goals/{id}/contributions` | отложить (или забрать — отрицательной суммой) |

### Apple Pay и Android
| Метод | Путь | Описание |
|---|---|---|
| GET / POST / DELETE | `/api-keys` | личные ключи для автоматизаций (хранится только хеш) |
| POST | `/hooks/payment` | оплата из «Команд» iPhone: `{amount: "149,90 Kč", merchant, card}` или Android: `{text: "..."}`; заголовок `X-Api-Key` |

Счёт выбирается по названию карты, категория — как в прошлый раз у этого магазина, оплата в другой валюте пересчитывается в валюту карты, повтор в течение 3 минут не дублируется.

### Экспорт и импорт
| Метод | Путь | Описание |
|---|---|---|
| GET | `/export/transactions.csv` | CSV (те же фильтры: `date_from`, `date_to`, `type`, `category_id`) |
| GET | `/export/transactions.xlsx` | Excel: лист операций и лист итогов по категориям (формулы) |
| POST | `/import/transactions?dry_run=` | загрузка CSV (тело запроса = файл); `dry_run=true` — только проверить |

Импорт понимает `,` / `;`, заголовки на русском и английском, даты `2026-12-01` и `01.12.2026`, суммы вида `1 250,50 Kč`; одинаковые операции не дублируются.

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

1. Импорт банковских выписок напрямую (например, API Fio banky).
2. Нативное iOS-приложение с FinanceKit.
3. Общие бюджеты на двоих.
