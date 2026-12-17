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

Title, short and full description in all 8 languages, written for Play search: [listings.md](listings.md).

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
