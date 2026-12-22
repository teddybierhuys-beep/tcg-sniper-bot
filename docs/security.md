# Security

What the app protects and how. Last full check: 2026-12-22, including a simulated attack on a local
test copy (never on the live app). The tests in `backend/tests/test_security.py`,
`test_workspaces.py` and `test_hardening.py` keep these promises from silently breaking.

## Separation between businesses
- Tables with a business's own data (stock, purchases, sales, targets, alerts, ...) are filtered per
  business for every query (`app/database/tenancy.py`).
- The catalogue (sets, products, EANs) and observations (shop stock, prices, market sales, scanner log)
  have shared rows, managed by the app owner, next to rows of one business. What a customer adds is only
  visible to that customer and never changes what others see.
- Target prices, quantities and notes per product are stored per business (`product_plans`).

## The shop scanner
- A product link must be on the shop's own website, checked when it is saved and again before it is opened.
- The scanner refuses private and internal addresses and does not follow redirects to another website, so
  a link can't be used to reach the server's own network.
- A page that only customers linked counts for those customers only. If the shop refuses that page, only
  that page is stopped; the shop keeps working for everyone else.

## Input
- Requests larger than 256 KB are refused (413) before they are read into memory.
- Values the database can't store give a readable message (422 or 409) instead of a server error.

## Payments
- Mollie's messages only contain a payment number; the payment itself is fetched from Mollie. A repeated or
  late message never restarts a cancelled subscription, and switching plans ends the old subscription first.

## Login and sessions
- Passwords are hashed with bcrypt and never returned by the API. Longer passwords than bcrypt can read
  (72 bytes) are hashed first, so every character counts.
- Login takes as long for an unknown name as for a known one, so it doesn't reveal who has an account.
- A new password logs out all devices and disables password links that are still open.
- Sessions use a random token. Only its SHA-256 hash is stored in the database.
- The session cookie is `HttpOnly` and `SameSite=Lax`. In production it is also `Secure`.
- Login is rate-limited (5 attempts per minute per visitor); other routes have a general limit.
  On Render every request reaches the app through Cloudflare and Render's proxy, so the visitor
  is recognised by the `True-Client-IP` header that Cloudflare sets (setting `CLIENT_IP_HEADER`;
  empty = the connection's own address). Without it all visitors shared one counter. When the app
  runs somewhere without such a proxy, set `CLIENT_IP_HEADER=` (empty), because visitors could
  otherwise make up the header themselves.
- Account lock: after 10 wrong passwords or codes in a row (from any address) the account is locked
  for 15 minutes (`LOGIN_MAX_FAILURES`, `LOGIN_LOCK_MINUTES`). The owner can lift it for a team
  member (Team & logins: "Tweestap uitzetten"); the app owner with `OWNER_RESET_CODE`.

## Two-step verification
- Optional for every login, switched on in Settings (or "Mijn account" in simple mode) with an
  authenticator app (TOTP, RFC 6238: Google/Microsoft Authenticator, 1Password, ...). Owners who
  haven't switched it on see a reminder bar.
- The key is stored encrypted with `SECRET_KEY`; a code works only once.
- After the password the API returns a short-lived (5 minutes) encrypted ticket instead of a
  session; the session only starts after a correct code. One-time "choose your password" links
  and "forgot password" e-mails also still ask for the code.
- Never locked out for good: 10 one-time recovery codes (only their hashes are stored); the
  owner of a business can switch it off for a team member; `OWNER_RESET_CODE` switches it off
  for the app owner.
- Every `/api` route except `/api/health` and the login routes returns 401 without a login.
  A test walks the full route list, so a new route without protection fails the tests.

## Cross-site protection
- Requests that change data (POST, PUT, PATCH, DELETE) are refused (403) when their
  `Origin`/`Referer` is not the app's own address (`FRONTEND_ORIGIN`).
- Request bodies must be JSON (415 otherwise), so a plain HTML form on another site
  cannot submit to the API.

## Response headers
- API: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`,
  `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Cache-Control: no-store`, and a
  strict `Content-Security-Policy` (`default-src 'none'`).
- In production: `Strict-Transport-Security` (HTTPS only).
- Frontend pages: the same basic headers from `next.config.ts`, plus a Content-Security-Policy:
  scripts, styles, fonts and data requests only from the app itself, no plugins, no framing, forms
  only post to the app. Inline scripts are still allowed (`'unsafe-inline'`): Next.js and the theme
  script need them and the pages are pre-rendered, which rules out per-request nonces.

## Production start-up checks
With `ENVIRONMENT=production` the backend **refuses to start** unless:
- `COOKIE_SECURE=true`
- `SECRET_KEY` is a random value of at least 32 characters
- `FRONTEND_ORIGIN` starts with `https://`
- `DATABASE_URL` points to PostgreSQL (not SQLite)

The interactive API docs (`/docs`, `/openapi.json`) are switched off in production.

## Secrets
- Secrets come from environment variables (`backend/.env` locally), never from the
  database or the repository. `.env` files are git-ignored.
- `TELEGRAM_BOT_TOKEN`, `ANTHROPIC_API_KEY`, eBay keys and `SECRET_KEY` are never returned
  by the API (tested) and are masked in logs (`key=value` secrets, Telegram bot URLs,
  `sk-ant-` keys).
- No card numbers, CVV codes or payment credentials are stored anywhere. The app never pays.

## Dependencies
Checked on 2026-12-22: `pip-audit -r backend/requirements.txt` and
`npm audit --omit=dev` both reported no known vulnerabilities. Re-run them before each deploy.

## Things you still need to do yourself
- Use a strong password for the app account.
- Keep the server's operating system and the dependencies updated.
- Take regular database backups (`pg_dump`, or the hosting provider's backups).
