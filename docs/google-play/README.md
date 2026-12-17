# Google Play release kit

Everything needed to publish the app on Google Play as a Trusted Web Activity (TWA):
an Android app that opens https://moi-dengi.onrender.com full screen.

## Images

| File | Use in Play Console |
| --- | --- |
| `feature-graphic.png` | Feature graphic, 1024 × 500 |
| `1-home.png` … `4-calendar.png` | Phone screenshots, 1080 × 1920 |
| `../../app/static/icons/icon-512.png` | App icon, 512 × 512 |

## Store listing

**App name** (max 30 characters): EN `My Money`, RU `Мои деньги`

**Short description** (max 80):

- EN: `Track spending, budgets and accounts in 16 currencies. Private, no ads.`
- RU: `Учёт трат, бюджеты и счета в 16 валютах. Без рекламы и слежки.`

**Full description, EN:**

```
My Money is a simple personal finance tracker: see where your money goes, set limits and keep accounts in different currencies.

• Add an expense in a few taps, with your own categories.
• Monthly budgets per category, with a notification at 80 % and 100 % of the limit.
• Accounts and cards in 16 currencies. Totals are converted at the Czech National Bank rate for the day of each payment.
• Transfers between accounts, savings goals and recurring payments such as rent or subscriptions.
• Calendar of spending and monthly analytics.
• Apple Pay and Android payments can be recorded automatically through a personal key.
• Export everything to Excel or CSV, import from CSV.
• 8 languages: English, Русский, 中文, Español, हिन्दी, Français, العربية, Português.

Private by design: no ads, no analytics, no tracking cookies. Your data is stored in the EU (Frankfurt) and you can download it or delete your account at any time.

My Money is a tracker for your own records. It does not connect to your bank, does not move money and does not offer loans or investments.
```

**Full description, RU:**

```
«Мои деньги» — простой учёт личных финансов: видно, куда уходят деньги, есть лимиты и счета в разных валютах.

• Трата добавляется в несколько касаний, категории — ваши собственные.
• Бюджеты на месяц по категориям, с уведомлением при 80 % и 100 % лимита.
• Счета и карты в 16 валютах. Итоги пересчитываются по курсу Чешского национального банка на день каждой операции.
• Переводы между счетами, цели накоплений и регулярные платежи — аренда, подписки.
• Календарь трат и аналитика за месяц.
• Оплаты через Apple Pay и Android могут записываться сами — по личному ключу.
• Выгрузка всего в Excel или CSV, загрузка из CSV.
• 8 языков: English, Русский, 中文, Español, हिन्दी, Français, العربية, Português.

Без рекламы, аналитики и следящих cookie. Данные хранятся в ЕС (Франкфурт); их можно скачать или удалить вместе с аккаунтом в любой момент.

«Мои деньги» — это учёт ваших записей. Приложение не подключается к банку, не переводит деньги и не предлагает кредиты или инвестиции.
```

**Category:** Finance. **Contains ads:** No. **In-app purchases:** No.

**Links:**

- Privacy policy: https://moi-dengi.onrender.com/privacy
- Account deletion: https://moi-dengi.onrender.com/delete-account

## Data safety form

| Question | Answer |
| --- | --- |
| Does the app collect or share user data? | Yes, collects. Shares: **No** (hosting and database providers process data on our behalf; that is not "sharing" in Play's terms) |
| Is all data encrypted in transit? | Yes (HTTPS only) |
| Can users request that their data be deleted? | Yes, in the app and at /delete-account |
| **Personal info → Email address** | Collected, required. Purpose: Account management |
| **Financial info → Other financial info** (the user's own transactions, budgets, accounts) | Collected, required. Purpose: App functionality |
| **App info and performance → Crash logs** | Only if `SENTRY_DSN` is set on the server: collected, not optional, purpose **Analytics** (finding bugs). With Sentry off: not collected |
| Location, contacts, photos, messages, device IDs, purchase history | Not collected |

Payment card numbers are never collected: Apple Pay automations send only the amount, the shop and the card's name.

## Content and other forms

- **Target audience:** 18+ (finance app, no content for children).
- **Content rating questionnaire:** no violence, no user-to-user communication, no gambling.
- **Financial features declaration:** the app offers none of: banking, loans, payments, crypto, investments. Choose "My app doesn't provide any financial features" if it is offered; describe it as a personal budgeting tool.
- **Government app / news app / health:** No.

## Server settings for the Android app

After the first upload, Play Console → Test and release → **App integrity** shows two SHA-256 certificate fingerprints: the **app signing key** (Google's) and the **upload key** (yours). Put both on Render:

| Variable | Value |
| --- | --- |
| `ANDROID_PACKAGE` | the package name you chose in PWABuilder, e.g. `com.onrender.moi_dengi.twa` |
| `ANDROID_CERT_SHA256` | both fingerprints, comma-separated |

Check: https://moi-dengi.onrender.com/.well-known/assetlinks.json must list them. Until then the Android app shows a browser bar at the top.
