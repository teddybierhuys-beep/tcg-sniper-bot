# Pokémon Sniper

**Pokémon TCG trading & reselling intelligence system** for the Dutch / European market.
It monitors Pokémon TCG products across retailers, tracks prices and stock, calculates
real net profit and alerts you to worthwhile purchasing opportunities. It never buys
or pays on its own: every order is confirmed by you.

> **Status: Phase 1 (foundation) complete.** Login, database, dashboard shell and a
> working Overview page. See [Roadmap](#roadmap) for what comes next.

## What works today

- **Login** – a single private account, created the first time you open the app.
  Passwords are hashed (bcrypt); login attempts are rate-limited (5 per minute).
- **Overview dashboard** – every number comes from the database. Modules that are not
  built yet say *"Not built yet"* instead of showing a fake zero.
- **Charts** – stock availability, average retail price and scanner activity (last 30 days).
- **Demo data** – optional fictional data (Settings → *Load demo data*) so you can explore
  the dashboard. Every demo row is labelled **DEMO** and can be removed with one click
  without touching real data.
- **Settings** – dark/light theme, password change.
- **Database** – SQLite in development, PostgreSQL-ready, managed with Alembic migrations.

## Starting the app (step by step)

You need **Python 3.12+** and **Node.js 20+** installed.

```bash
git clone https://github.com/teddybierhuys-beep/pokemon-sniper.git
cd pokemon-sniper
scripts/setup.sh     # one time: installs everything, creates backend/.env and the database
scripts/dev.sh       # starts the app
```

Then open **http://localhost:3000**. The first time, you'll be asked to create your account.

<details>
<summary>Starting the parts by hand (Windows, or if the scripts don't work)</summary>

```bash
# Backend (terminal 1)
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
cp ../.env.example .env                          # then set SECRET_KEY in .env
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000

# Frontend (terminal 2)
cd frontend
npm install
npm run dev
```
</details>

## How it is built

| Part | Technology | Folder |
|---|---|---|
| Backend API | Python, FastAPI, SQLAlchemy, Alembic | `backend/app` |
| Database models | one file per area | `backend/app/models` |
| Business logic | services | `backend/app/services` |
| Retailer adapters | (Phase 3) | `backend/app/adapters` |
| Scanner | (Phase 3) | `backend/app/scanners` |
| Notifications | (Phase 7) | `backend/app/notifications` |
| Frontend | Next.js, React, TypeScript, Tailwind, Recharts | `frontend` |
| Research notes | which data sources are allowed | `docs/data-sources.md` |

The browser only talks to the Next.js server; requests to `/api/...` are forwarded to the
backend. Money is stored in whole euro cents so profit maths never has rounding errors.

## Tests

```bash
cd backend && .venv/bin/python -m pytest      # backend tests
cd frontend && npm run lint && npm run build  # frontend checks
```

## Backups

```bash
backend/.venv/bin/python scripts/backup_db.py   # copies the SQLite DB to backend/backups/
```
For PostgreSQL use `pg_dump`.

## Security notes

- Secrets live in `backend/.env`, which is never committed. Use `.env.example` as the template.
- No payment details are ever stored. The app never completes a payment.
- Session cookies are `HttpOnly` and `SameSite=Lax`; set `COOKIE_SECURE=true` when served over HTTPS.
- Sensitive values (passwords, tokens, cookies) are filtered out of logs.

## Operating rules

Pokémon Sniper monitors and advises; it does **not** create fake accounts, bypass purchase
limits, CAPTCHAs, queues or bot protection, rotate identities or proxies, or auto-pay.
Retailers that do not permit automated access are handled through official APIs, feeds or
a manual-link workflow. See `docs/data-sources.md`.

## Roadmap

| Phase | Contents | Status |
|---|---|---|
| 0 | Inspection & plan | ✅ |
| 1 | Foundation: backend, database, login, dashboard, overview | ✅ |
| 2 | Set Manager, Product Manager, Shop Manager, Release Planner | next |
| 3 | Scanner, stock snapshots, scheduling, retailer adapters | |
| 4 | Market intelligence, price history, profit calculator, opportunity score | |
| 5 | Purchase Manager, multi-shop acquisition, bulk purchasing, wholesale finder | |
| 6 | Inventory, budget, deal history | |
| 7 | Telegram, restock intelligence, saturation detector, AI Analyst | |
| 8 | Hardening, deployment | |
