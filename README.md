# FMCG Pulse: a live shop dashboard

A simulated corner shop that trades around the clock, and a dashboard that shows what sold, what earned money, what to restock and what to expect next.

**Live demo:** https://virtual-fmcg-shop.vercel.app (the free server sleeps when idle, so the first visit can take up to a minute)

![Overview: revenue, profit, categories and busy hours](docs/overview.png)

## What it answers

| Page | Question |
|---|---|
| **Overview** | How are sales, profit and orders doing compared with the period before? When is the shop busy? |
| **Products** | Which products really make money, and which sell well but earn little? |
| **Stock** | What will run out before a delivery can arrive, and how much should be ordered? |
| **Forecast** | What will the next 14 days bring, and how far off is the forecast usually? |
| **Insights** | What is bought together? Which days were unusual? |
| **Ask** | Plain-English questions, such as "lowest margin category in the last 30 days" |

It also has date and category filters, live sales, dark mode, a phone layout, and a table behind each time and basket chart.

| Stock | Forecast |
|---|---|
| ![Restocking advice](docs/stock.png) | ![Forecast in dark mode](docs/forecast.png) |

## How it works

```mermaid
flowchart LR
    S[Shop simulator] -->|orders and stock| DB[(PostgreSQL)]
    DB --> A[SQL analytics]
    A --> F[Forecasts and restocking]
    A --> API[FastAPI]
    F --> API
    S -->|each sale, WebSocket| UI[React dashboard]
    API --> UI
```

**Simulated shop.** All data is made up, with patterns worth finding: morning and evening rushes, busier weekends, Indian festivals, bestsellers, weekly promotions, products that sell together and occasional odd days. The simulated shopkeeper reorders at fixed levels and sometimes runs out.

**Fair comparisons.** Today is compared with yesterday *up to the same time*. No comparison is shown until there is enough history.

**Forecast.** Three methods (same day last week, weekday pattern, and a regression with trend and festivals) each forecast four past weeks they haven't seen. The one with the lowest error is used, and its error is shown on the page. Expect larger errors with real sales: simulated demand is more regular, and the festival dates given to the model are the ones the simulator uses.

**Restocking.** An order is suggested when stock won't cover the delivery time plus a safety margin for demand swings:

`reorder when stock ≤ daily demand × delivery days + 1.65 × demand variation × √delivery days`

**Bought together.** Pairs are ranked by *lift*: how much more often two product types share a basket than chance would give.

**Ask.** Words are matched to a fixed list of measures, groupings and periods. No AI service is involved, so it is free, and a visitor's text is never turned into SQL.

## Run it locally

You need Python 3.11+, Node 20.19+ and Docker (or your own PostgreSQL).

```bash
docker compose up -d
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/fmcg
# Windows PowerShell: $env:DATABASE_URL="postgresql://postgres:postgres@localhost:5432/fmcg"
python run_all.py               # http://localhost:8000/docs; the first start creates 120 days of history
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev                     # http://localhost:5173
```

Tests wipe their database, so give them a separate one:

```bash
docker compose exec db createdb -U postgres fmcg_test
cd backend && TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/fmcg_test pytest
```

## Deploying

Set `DATABASE_URL` on the server and start `main:app`. The first start creates everything in a schema called `pulse` and adds 120 days of simulated history, which takes a minute or so. Other tables in the database are not read or changed.

To keep sales recorded by version 1 of this project instead, back up the database, run `DB_SCHEMA=public python migrate.py --dry-run` from `backend/`, then the same without `--dry-run`, then `DB_SCHEMA=public python seed.py --days 120` to fill the hours when the server was asleep. Set `DB_SCHEMA=public` on the server before deploying.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | PostgreSQL address |
| `DB_SCHEMA` | `pulse` | Schema that holds the shop's tables |
| `HISTORY_DAYS` | `120` | Days of history created on the first start |
| `ORDERS_PER_DAY` | `1000` | Customers on an average day |
| `CATCHUP_DAYS` | `14` | Most days of missed sales to fill in after the server wakes |
| `RUN_SIMULATOR` | `1` | `0` stops new sales |
| `SHOP_TIMEZONE` | `Asia/Kolkata` | Run `migrate.py` again after changing it; the dashboard's clock labels assume the default |
| `ALLOWED_ORIGINS` | `*` | Sites that may call the API, separated by commas |
| `VITE_API_URL` | hosted backend | Backend address, set when building the frontend |

Festival dates are listed in `backend/catalog.py` up to the end of 2027.

## Code map

```
backend/
  simulation.py    who comes in, what they buy, what happens to stock
  store.py         saves the simulated shop to the database
  simulator.py     runs the shop live
  analytics.py     SQL behind the dashboard
  forecasting.py   forecasts and restocking advice
  ask.py           plain-English questions
  migrate.py       creates or upgrades the tables
  generate_history.ipynb   the notebook that made the first dataset
frontend/src/
  pages/           one file per page
  components/      charts, tables and cards
```
