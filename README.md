# Pokémon Sniper

**Pokémon TCG trading & reselling intelligence system** for the Dutch / European market.
It monitors Pokémon TCG products across retailers, tracks prices and stock, calculates
real net profit and alerts you to worthwhile purchasing opportunities. It never buys
or pays on its own: every order is confirmed by you.

> **Status: all phases (0–8) built.** All 18 pages work. The app has been hardened and is
> ready to deploy, but it has **not** been deployed. A free test setup on Render is described
> in [`docs/deployment.md`](docs/deployment.md). Telegram, the AI Analyst and retailer
> scanning have not been tested against the live services yet. See [Roadmap](#roadmap).

## What works today

The app itself is in Dutch. The list of improvements from December 2026 is in
[`docs/verbeterpunten.md`](docs/verbeterpunten.md).

- **Login** – a single private account, created the first time you open the app.
  Passwords are hashed (bcrypt); login attempts are rate-limited (5 per minute).
- **Overview dashboard** – every number comes from the database. Modules that are not
  built yet say *"Not built yet"* instead of showing a fake zero.
- **Charts** – stock availability, average retail price and scanner activity (last 30 days).
- **Demo data** – optional fictional data (Settings → *Load demo data*) so you can explore
  the dashboard. Every demo row is labelled **DEMO** and can be removed with one click
  without touching real data.
- **Settings** – dark/light theme, password change.
- **Set Manager** – create sets before release (name, code, language, region, release date,
  status, description). A set with a release date gets a monitoring schedule automatically.
- **Product Manager** – every product type (plus your own custom types), EAN/GTIN with
  check-digit validation, official product code, target / max / expected resale price,
  quantities, priority. Each language and variant is its own product.
  - *Duplicate check*: matches on EAN first, then product code, then set code + exact name.
    Name similarity is only shown as a suggestion and is never treated as the same product.
  - *Shops & links*: link a product to shops with its product page URL and per-order limit.
  - *Record check*: until automatic scanning exists, open the link and record stock and price
    yourself. This is stored as real data (source "manual") and shows on the Overview.
- **Search by description** – on the start screen and in the Product Manager: describe a product in
  your own words (Dutch, English, some German; typing mistakes are fine), e.g. *blikje met de
  vuurdraak*. Works without an AI service; the words it knows are in
  `backend/app/services/search_words.py`.
- **Shop Manager** – retailers with monitoring method, status, terms notes and rules/limits
  (max per order, no resale, no automation, ...). A starter list of NL/EU retailers can be
  added with one click; all start as *Unverified* (Pokémon Center as *No automation*).
  "Active" can only be set by a real, successful scan, never by hand.
- **Release Planner** – list and calendar view. Tick which products to watch; at the
  scheduled time (default: the day before release, 00:00 Amsterdam time) monitoring switches
  on automatically. Start now, pause or resume at any time. Prices and quantities can be
  edited inline.
- **Live Stock & scanner** – latest stock and price for every product–shop link, scanner
  status per shop (Active / Waiting / Paused / Error / Manual), scan-now, pause/resume,
  alerts and a scanner log.
  - Automatic scanning only runs for a shop when **you** confirmed its terms allow it,
    recorded when you checked, and picked an adapter.
  - The built-in adapter reads the schema.org product data (price + availability) that shops
    publish in their product pages. It identifies itself honestly, obeys robots.txt, waits
    ≥10 s between requests to the same shop, retries only temporary errors (with
    exponential backoff), and **stops at any bot check, 403 or 429**. Nothing is bypassed.
  - If the EAN on the page differs from the product's EAN, the result is not stored.
  - Restocks, first-time listings and price drops become alerts, each stored exactly once.
  - **Tested against a simulated local shop, not against a real retailer yet** (the build
    environment cannot reach retailer sites). See `docs/data-sources.md`.
- **Market Intelligence** – completed sales and asking prices per product, kept strictly
  apart. Cardmarket has no open API and eBay's sold-price API is restricted, so **sold prices
  are entered by you** (with source, date, link). eBay *current listings* (asking prices) can
  be fetched with free eBay API keys; barcode matches count, name-search matches must be
  verified by you first.
- **Price History** – 7 / 30 / 90 / 365 days / all; median and average sale price, lowest
  listing, lowest shop price; filter by shop and source; chart or table; observation counts.
- **Profit Calculator** – purchase, shipping, fees, packaging, other costs and a tax
  assumption → total cost, revenue, selling costs, net profit, margin, ROI and break-even
  price in conservative / normal / optimistic scenarios. Defaults live in Settings.
- **Opportunity Scanner** – score 0–100 from 9 visible components (price vs market, net
  profit, margin, ROI, liquidity, price stability, availability, saturation, data quality).
  Market value uses verified completed sales only; without them a product can't rise above
  *Neutral*. Your minimum profit / margin / ROI are configurable.
- **Purchase Manager** – prepare a purchase (from the Opportunity Scanner or by hand) and the
  app checks: fresh in-stock observation (≤ 60 min), current price, your maximum price, the
  shop's purchase limit, your maximum quantity (bought + reserved), total budget, per-purchase
  limit, set/product/shop budgets, expected profit, and shop rules (no resale = blocked).
  Statuses: *Detected → Needs attention / Ready for your review → In your cart → Confirmed by
  you → Ordered* (or Failed / Cancelled). Confirming re-runs every check and needs an explicit
  tick. **The app never adds to a cart, orders or pays**: you buy on the shop's website and
  then register what you actually paid. Only one open purchase per product + shop.
  Budget: total, reserved (open purchases), spent (registered orders), remaining.
- **Multi-Shop Acquisition** – spreads a quantity over shops with stock, within each shop's
  limit, your maximum quantity and your budget, including shipping (with free-shipping
  thresholds). Strategies: *cheapest total* or *fewest shops*. Shops whose terms forbid
  resale are left out. Saving and confirming a plan creates normal purchases to review.
- **Bulk purchase** – compares buying N units at retail with the supplier quotes you entered
  (minimum quantity, expiry, resale permission, verified or not).
- **Wholesale Finder** – your own list of distributors/wholesalers: requirements, minimum
  order, contact status (lead → contacted → account requested → approved/rejected), quotes.
  Nothing is looked up or invented automatically; "verified" requires a source link.
- **Inventory Manager** – every registered order becomes stock automatically; stock you
  already owned can be added by hand. Record sales (platform, price, fees, shipping) per
  item; you can't sell more than you have. Shows cost of stock, estimated value (verified
  completed-sales median, otherwise your expected resale price marked *estimate*, otherwise
  unknown), unrealized profit after selling costs, and realized profit per sale.
- **Budget Manager** – total budget and per-purchase limit, budgets per set / product / shop
  with usage bars, reserved / spent / remaining, and spending vs sales revenue per month.
- **Deal History** – each registered order is saved as a *Bought* deal with the score, price,
  expected profit and market median at that moment. *Skip* / *Watch* from the Opportunity
  Scanner records the other decisions. Hindsight: realized vs expected profit for bought
  deals, and a clearly labelled hypothetical for skipped ones.
- **Telegram alerts** (Settings) – your own bot sends restocks, new listings, price drops,
  new opportunities and release starts. Pick categories; each event is sent once; demo data
  is never sent; only alerts from the last 6 hours are sent; stops on Telegram rate limits.
  The bot token lives in `backend/.env` (`TELEGRAM_BOT_TOKEN`), never in the database, and is
  masked in logs. **Tested against a simulated Telegram API, not the real one** (the build
  environment cannot reach Telegram): use *Send test message* after setup.
- **Restock Intelligence** (Live Stock page) – from the recorded stock history per product
  and shop: number of restocks, usual weekday/hour (Amsterdam time), days between restocks,
  how long stock lasts, and a rough next-restock estimate only after 3+ restocks, with a
  confidence label.
- **Market Saturation Detector** (Market Intelligence page) – listings trend, recorded sales
  speed, weeks of supply, asking-vs-sold gap and your own units → Low / Medium / High, with
  the reasons. Unknown when there is no data.
- **AI Analyst** (optional) – ask questions about your data. Only a summary built from the
  database is sent (shown on the page), and the model must cite where each number comes
  from and say when data is missing. Needs `ANTHROPIC_API_KEY` in `backend/.env`; without it
  the page shows the summary and the rest of the app is unaffected.
- **History is protected** – products and shops with stock/price history cannot be deleted
  (switch monitoring off instead), so no data is lost.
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
| Retailer adapters | one class per data source | `backend/app/adapters` |
| Scanner | polite HTTP client + scan runner | `backend/app/scanners` |
| Notifications | Telegram, alerts | `backend/app/services/telegram.py`, `alerts.py` |
| Frontend | Next.js, React, TypeScript, Tailwind, Recharts | `frontend` |
| Research notes | which data sources are allowed | `docs/data-sources.md` |
| Deployment | Docker, docker-compose, Render Blueprints (free test + paid) | `docs/deployment.md` |
| Security | what is protected and how | `docs/security.md` |

The browser only talks to the Next.js server; requests to `/api/...` are forwarded to the
backend. Money is stored in whole euro cents so profit maths never has rounding errors.

## Tests

```bash
cd backend && .venv/bin/python -m pytest      # backend tests (SQLite)
# the same tests against PostgreSQL (uses an empty test database):
TEST_DATABASE_URL=postgresql+psycopg://user:pw@localhost/sniper_test .venv/bin/python -m pytest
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
- Every API route except health and login requires a login (checked by a test).
- Requests that change data must come from the app's own address (blocks cross-site attacks).
- With `ENVIRONMENT=production` the backend refuses to start with unsafe settings.
- Full details: [`docs/security.md`](docs/security.md).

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
| 2 | Set Manager, Product Manager, Shop Manager, Release Planner | ✅ |
| 3 | Scanner, stock snapshots, scheduling, retailer adapters | ✅ |
| 4 | Market intelligence, price history, profit calculator, opportunity score | ✅ |
| 5 | Purchase Manager, multi-shop acquisition, bulk purchasing, wholesale finder | ✅ |
| 6 | Inventory, budget, deal history | ✅ |
| 7 | Telegram, restock intelligence, saturation detector, AI Analyst | ✅ |
| 8 | Hardening, security tests, PostgreSQL check, deployment files | ✅ (not deployed) |
