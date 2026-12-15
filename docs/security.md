# Security

What the app protects and how. Checked in Phase 8; the tests in
`backend/tests/test_security.py` keep these promises from silently breaking.

## Login and sessions
- One private account. Passwords are hashed with bcrypt and never returned by the API.
- Sessions use a random token. Only its SHA-256 hash is stored in the database.
- The session cookie is `HttpOnly` and `SameSite=Lax`. In production it is also `Secure`.
- Login is rate-limited (5 attempts per minute); other routes have a general limit.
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
- Frontend pages: the same basic headers from `next.config.ts`. A full Content-Security-Policy
  is not set yet because the inline theme script would need a per-request nonce.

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
Checked on 2026-12-15: `pip-audit -r backend/requirements.txt` and
`npm audit --omit=dev` both reported no known vulnerabilities. Re-run them before each deploy.

## Things you still need to do yourself
- Use a strong password for the app account.
- Keep the server's operating system and the dependencies updated.
- Take regular database backups (`pg_dump`, or the hosting provider's backups).
