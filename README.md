# My Money (Мои деньги)

[![tests](https://github.com/Shakhon0/expense-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/Shakhon0/expense-tracker/actions/workflows/tests.yml)

A personal finance tracker: a **FastAPI REST API** and an installable **web app (PWA)** on top of it.
Income and expenses, accounts in 16 currencies, budgets with phone notifications, savings goals,
recurring payments, analytics, and Apple Pay payments that record themselves. The interface comes in 9 languages.

**Live:** https://moi-dengi.onrender.com · **[Try the demo](https://moi-dengi.onrender.com/?demo&lang=en)** (no sign-up; [česky](https://moi-dengi.onrender.com/?demo&lang=cs)) · **API docs:** https://moi-dengi.onrender.com/docs · [Русская версия](README.ru.md)

<p>
  <img src="docs/screenshots/home.png" width="200" alt="Home screen: money left this month and spending by category">
  <img src="docs/screenshots/budgets.png" width="200" alt="Budgets: monthly limits per category">
  <img src="docs/screenshots/accounts.png" width="200" alt="Accounts in different currencies">
  <img src="docs/screenshots/calendar.png" width="200" alt="Calendar and analytics">
</p>

## What it does

- **Demo without signing up** (`POST /auth/demo`): every visitor gets a separate account with half a year of made-up
  records in their language. It has no password, its token lives for a day, then the account is deleted.
- **Operations**: income and expenses with categories, notes, search, filters, one-tap repeats of frequent payments.
- **Assistant «Ask about your money»** (Claude Haiku 5.5 with tool use): "how much did I spend on cafés this month?",
  "compare with last month", "will I stay within my budgets?". The model gets read-only tools (period summary,
  monthly trend, operation search, accounts, budgets, goals, recurring payments) that run on the server and only see
  the asking user's rows; nothing is written and the chat isn't stored. Daily limit per user, clear errors when the
  API is down or out of credit, tests with a scripted fake model.
- **Quick button**: an iPhone shortcut (Action button, back tap, Lock Screen, Siri) listens to a phrase and records it
  through `POST /hooks/say` without opening the app; on Android, icon shortcuts open voice entry, a new expense or the
  assistant. Its personal key can only add operations.
- **Quick entry by voice or text**: type or say "coffee at Starbucks 150 crowns" and the form opens filled in —
  amount, currency, date ("yesterday", "20.12") and a category learned from your past operations. Rule-based, no AI.
- **Accounts in any of 16 currencies** (CZK, EUR, USD, GBP, KZT, UAH, PLN…) and transfers between them.
  Totals are converted into the user's main currency by the **Czech National Bank** rate of each operation's day.
- **Budgets**: a monthly limit per category; a **push notification** at 80 % and when the limit is exceeded.
- **Savings goals** with a deadline and "how much to put aside per month".
- **Recurring payments** (rent, subscriptions, salary) that add themselves every month.
- **Apple Pay automation**: an iPhone Shortcut sends each card payment to the API; the account is picked by card,
  the category by the shop's previous category.
- **Analytics**: calendar of daily spending, breakdown by category, 6-month trend.
- **Export / import**: Excel (with formulas) and CSV; import understands Russian, Czech and English headers.
- **9 interface languages** (en, cs, ru, zh, es, hi, fr, ar with right-to-left layout, pt), including exports,
  error messages, emails and notifications.
- Installs on the home screen and opens without a network (service worker), dark theme.

## Tech stack

| Layer | Tools |
|---|---|
| API | Python 3.12, FastAPI, Pydantic v2 |
| Database | SQLAlchemy 2.0, Alembic migrations, PostgreSQL (Neon) in production, SQLite locally |
| Auth & security | JWT, Argon2id password hashes, rate limiting, strict Content-Security-Policy |
| Frontend | Vanilla JavaScript PWA (no framework, no build step), Web Push, Intl API for languages |
| Ops | Docker, Render, GitHub Actions (lint + tests on SQLite and PostgreSQL + weekly encrypted backup), Sentry, Telegram alerts |
| Tests | pytest: 270+ tests, run on SQLite and PostgreSQL |

## Architecture

```mermaid
flowchart LR
    subgraph Client["Phone / browser"]
        PWA["Web app (PWA)<br/>app/static"]
        SC["iPhone Shortcut<br/>(Apple Pay)"]
    end
    subgraph Server["FastAPI on Render (Docker)"]
        R["routers/<br/>HTTP endpoints"]
        S["services/<br/>money, rates, push, texts"]
        C["core/<br/>DB, security, rate limit"]
    end
    DB[("PostgreSQL<br/>Neon")]
    CNB["Czech National Bank<br/>exchange rates"]
    PUSH["Apple / Google<br/>push services"]
    PWA -- "JSON + JWT" --> R
    SC -- "X-Api-Key" --> R
    R --> S --> C --> DB
    S -- "daily rates" --> CNB
    S -- "budget alerts" --> PUSH
```

```
app/
  main.py              entry point: creates the app, connects routers, security headers, serves the web app
  models.py            database tables (SQLAlchemy); every user-owned row has user_id
  schemas.py           request / response shapes (Pydantic), shown in /docs
  core/                infrastructure
    database.py        engine and a session per request
    db_upgrade.py      applies Alembic migrations on startup
    legacy_schema.py   one-off upgrade for databases older than Alembic
    security.py        password hashing, JWT tokens, current user
    ratelimit.py       limits for login, sign-up, password reset, Apple Pay
    dates.py           "today" in Prague time, date validation
  services/            business logic used by several endpoints
    money.py           accounts, conversion to the main currency, budget limits
    rates.py           Czech National Bank rates: download, cache in DB, fallbacks
    push.py            Web Push: keys, budget checks, delivery
    texts.py           server-side texts in 9 languages
    mailer.py          email over SMTP
    monitoring.py      Sentry and Telegram error alerts
  routers/             HTTP endpoints, one file per area (59 endpoints)
    auth.py  categories.py  transactions.py  stats.py  budgets.py  recurring.py
    accounts.py  goals.py  automation.py  notifications.py  import_export.py
  static/              the web app
    index.html         page markup
    css/app.css        styles
    js/*.js            one file per screen (home, budgets, accounts, goals, calendar…)
    i18n/*.js          translations
migrations/            Alembic migrations (0001 … 0006)
tests/                 pytest: API, security, migrations, currencies, notifications, languages
scripts/               maintenance tools (privacy page builder, translation key extractor, password reset)
```

## Engineering decisions

- **Money is `Decimal` / `Numeric(12, 2)`**, never `float`, so 0.1 + 0.2 is exactly 0.3. Amounts travel as strings in JSON.
- **Every operation stores two amounts**: in its account's currency and in the user's main currency
  (`amount_base`, converted by the rate of that day). Totals add up `amount_base`, so currencies never mix.
  If the rate isn't available yet, the operation is left out of totals with a visible warning and converted later.
- **Exchange rates are resilient**: ČNB's JSON API first, its text files as a fallback, a cache in the database,
  and a 5-minute pause for a source that failed, so an outage never slows the app down.
- **Users are isolated**: every query filters by `user_id`; tests check that one user can't reach another's data.
- **Security**: Argon2id password hashes; tokens issued before a password change stop working;
  login attempts are rate-limited per email and per IP; CSP allows only scripts from our own server;
  push subscriptions are accepted only for real push services (no server-side request forgery);
  personal API keys are stored as hashes.
- **Backups**: every Monday GitHub Actions dumps the production database, restores it into an empty
  PostgreSQL and compares row counts, then encrypts the dump (AES-256) before storing it.
- **Notifications**: each budget level (80 %, 100 %) is sent once per month, recorded in the database;
  sending happens after the response, so saving an expense stays fast.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 for the app and http://127.0.0.1:8000/docs for the API.
Without `DATABASE_URL` the app uses a local SQLite file; tables are created on first start.

## Tests and code style

```bash
pytest -q                                                       # in-memory SQLite
TEST_POSTGRES_URL=postgresql://user:pass@localhost/db pytest -q  # the same tests on PostgreSQL
ruff check . && ruff format --check .                           # lint and formatting
```

GitHub Actions runs all three on every push.

## Database migrations

The app applies new Alembic migrations on startup. After changing `app/models.py`:

```bash
alembic revision --autogenerate -m "what changed"
alembic upgrade head
```

## Deployment

Docker image on **Render** (Frankfurt), database on **Neon** PostgreSQL (Frankfurt).
Every push to `main` deploys automatically. Configuration is environment variables:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (required in production) |
| `SECRET_KEY` | signs login tokens |
| `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` | password reset emails (optional) |
| `ANTHROPIC_API_KEY` | the assistant (optional; `ASSISTANT_DAILY_LIMIT`, default 30 questions a day per user, `ASSISTANT_TOTAL_DAILY_LIMIT`, default 500 for the whole server) |
| `SENTRY_DSN`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | error reports (optional) |
| `CONTACT_EMAIL`, `OPERATOR_NAME` | shown on the privacy page |
| `SHORTCUT_URL` | ready-made Apple Pay shortcut (optional) |
| `SAY_SHORTCUT_URL` | iCloud link to the quick-button shortcut (optional; built by `scripts/build_shortcut.py`) |
| `ANDROID_PACKAGE`, `ANDROID_CERT_SHA256` | Android app on Google Play: Digital Asset Links, see [docs/google-play](docs/google-play/README.md) |

## Privacy

GDPR-oriented: no ads, no analytics, no third-party scripts or fonts; data export and account deletion
are built in. The policy is at [/privacy](https://moi-dengi.onrender.com/privacy) and account deletion steps
at [/delete-account](https://moi-dengi.onrender.com/delete-account), both in all 9 languages.

## Author

Shakhnazar Bitenov · [GitHub](https://github.com/Shakhon0)
