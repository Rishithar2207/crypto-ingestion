# Real-Time Market Data Ingestion & Anomaly Detection Platform

A reliability-focused, real-time market-data ingestion and anomaly-detection service. It polls prices for 15 major cryptocurrencies every 30 seconds, stores them idempotently in PostgreSQL, detects price spikes and data gaps, and serves everything through a typed API and a live monitoring dashboard.

Designed around reliability concerns common in production market-data pipelines: it keeps ingesting through API failures, never writes a duplicate, and tells you when something looks wrong.

---

## What it does

- **Ingests** live USD prices for the top 15 crypto assets from the CoinGecko API on a 30-second schedule.
- **Stores** every reading idempotently in PostgreSQL — a retry can never create a duplicate row.
- **Recovers** from transient API failures with exponential-backoff retries, and survives a failed cycle without going down.
- **Detects anomalies** — price spikes (z-score combined with a minimum percentage-move floor) and data gaps (the source going silent).
- **Backfills** ~30 days of daily history per asset on demand, with rate-limit handling.
- **Serves** the data through a FastAPI service with auto-generated OpenAPI docs, plus a single-page live monitoring dashboard.

---

## Architecture

```mermaid
flowchart TD
    SCHED[Scheduler<br/>every 30s] --> FETCH[Fetcher]
    FETCH -->|HTTP| CG[(CoinGecko API)]
    FETCH --> REL[Reliability layer<br/>retries · backoff · idempotency]
    REL --> DB[(PostgreSQL<br/>asset · price_reading · anomaly)]
    DB --> ANOM[Anomaly detector<br/>z-score + %-floor · gap check]
    ANOM --> DB
    DB --> API[FastAPI service]
    API --> DASH[Live dashboard]
    API --> DOCS[OpenAPI docs]
    BACKFILL[Historical backfill<br/>~30 days daily] --> REL
```

The scheduler drives a fetch every 30 seconds. The fetcher calls CoinGecko and passes the response through a reliability layer that retries transient failures and enforces idempotency before writing to Postgres. After each successful ingest, the anomaly detector reads recent history and flags anything unusual. Everything is exposed through FastAPI — consumed by the dashboard and documented automatically.

---

## Design decisions

**Idempotency is enforced at the database, not in application code.** A unique constraint on `(asset_id, fetched_at)` means a retried or duplicated write is rejected by Postgres itself, and the insert uses `ON CONFLICT DO NOTHING` to handle that gracefully. The guarantee holds no matter how the ingest path is called.

**Retries use exponential backoff.** A failed fetch is retried up to four times with waits of 2s, 4s, then 8s. Hammering a struggling API with instant retries makes things worse; backing off gives it room to recover. Only after exhausting retries does the fetcher raise.

**Failures are isolated.** Ingestion and anomaly detection run in separate try/except blocks. A dead API skips a cycle and logs it — the scheduler keeps running. A broken detector doesn't take down ingestion. One subsystem failing never cascades.

**The anomaly detector combines a z-score with a percentage-move floor.** A z-score alone produces false positives on low-volatility assets: on a near-flat baseline the standard deviation is tiny, so a fraction-of-a-cent move on a stablecoin scores as a huge outlier. Requiring both a statistical outlier *and* a real percentage move (≥2%) removes that noise while still catching genuine spikes.

**The backfill respects rate limits.** Pulling 30 days of history for 15 assets can trip CoinGecko's free-tier limits, so calls are serialized with a delay and back off on `429` responses. It reuses the same idempotent write path, so it's safe to re-run and never duplicates existing data.

---

## Failure handling, at a glance

| Failure | Behaviour |
|---|---|
| CoinGecko returns an error | Retried with exponential backoff; raises only after all attempts fail |
| A single ingest cycle fails | Logged; scheduler continues on the next cycle |
| Anomaly detection throws | Isolated — ingestion still succeeds |
| Duplicate/retried write | Rejected by the unique constraint; no duplicate row |
| Source goes silent | Flagged as a `data_gap` anomaly |
| Rate limited during backfill | Backs off on `429` and retries |

---

## Tech stack

Python · FastAPI · SQLAlchemy · PostgreSQL · APScheduler · httpx · pytest

---

**Live demo (AWS EC2):** <http://51.21.161.158:8000>
## Running it locally


Requires Python 3.10+ and a local PostgreSQL instance.

```bash
# clone and enter
git clone https://github.com/Rishithar2207/crypto-ingestion.git
cd crypto-ingestion

# set up the environment
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# create the database and point the app at it
createdb crypto_ingestion
echo 'DATABASE_URL=postgresql://<user>@localhost:5432/crypto_ingestion' > .env

# create the tables
python -m app.create_tables

# (optional) backfill ~30 days of history
python -m app.backfill
```

Then run the two processes in separate terminals:

```bash
# the ingestion service
python -m app.scheduler

# the API + dashboard
uvicorn app.main:app --reload
```

- Dashboard: <http://127.0.0.1:8000/>
- API docs: <http://127.0.0.1:8000/docs>

## Running with Docker

Requires Docker with Compose v2. No local Python or PostgreSQL needed.

```bash
# configure: if you don't have a .env yet, copy the template
# and set your own password
cp .env.example .env

# build and start everything
docker compose up --build
```

If you already have a `.env` (for example from the local setup above), don't overwrite it. Add the `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` and optional `API_PORT` lines from `.env.example` to it instead. Your existing `DATABASE_URL` can stay; Docker Compose builds its own from the `POSTGRES_*` values.

This starts four services from one image:

| Service | Role |
|---|---|
| `db` | PostgreSQL 16, data kept in the named volume `pgdata` |
| `init` | Creates the tables once Postgres is healthy, then exits |
| `api` | FastAPI + dashboard on <http://localhost:8000> |
| `scheduler` | Ingests prices every 30 seconds |

`api` and `scheduler` only start after Postgres passes its healthcheck and the tables exist. The containers run as a non-root user, and all configuration comes from `.env` (see `.env.example`).

```bash
# run the test suite inside the container
docker compose run --rm api pytest -v

# (optional) backfill ~30 days of history
docker compose run --rm api python -m app.backfill

# stop (data is kept in the volume)
docker compose down

# stop and delete the database volume
docker compose down -v
```

### API endpoints

| Endpoint | Description |
|---|---|
| `GET /prices/latest` | Latest price for each asset |
| `GET /prices/{symbol}` | Price history (`?interval=raw` or `daily`) |
| `GET /anomalies` | Recent detected anomalies |
| `GET /health` | Health check |

---

## Deploying to AWS (EC2)

The live demo runs this same Docker Compose stack on a single EC2 instance (Ubuntu 26.04, t3.micro):

1. Launch an Ubuntu instance. The security group allows SSH (22) and the API port (8000) only; Postgres is never exposed outside Docker.
2. Add 2 GB of swap (t3.micro has 1 GB RAM), then install Docker and Compose: `sudo apt install -y docker.io docker-compose-v2 git`.
3. Clone the repo and create `.env` with a generated database password:
   ```bash
   cp .env.example .env
   sed -i "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$(openssl rand -hex 16)/" .env
   chmod 600 .env
   ```
4. Start it in the background: `docker compose up -d --build`. The `restart: unless-stopped` policies bring `db`, `api` and `scheduler` back after a reboot.
5. Load history for the trend lines: `docker compose run --rm api python -m app.backfill`.

To deploy a change: `git pull && docker compose up -d --build`.

The database engine uses `pool_pre_ping`, so a connection dropped by the network or the database is detected and replaced before use instead of failing a query.

## Testing

```bash
pytest -v
```

12 tests cover the behaviour that actually matters, with no network calls or shared state (in-memory SQLite, mocked HTTP):

- **Idempotency** — duplicate writes rejected; distinct readings preserved
- **Retry logic** — recovers from transient failure; gives up cleanly after max retries
- **Anomaly detection** — catches genuine spikes; ignores stablecoin noise; stays silent on thin history
- **Data gaps** — flags source outages; no false alarms on healthy timing
- **Fault isolation** — scheduler survives both fetch and detector failures

---

## Performance

Measured on a full 15-asset ingest cycle:

| Stage | Time |
|---|---|
| Fetch (15 assets, one CoinGecko call) | ~560 ms |
| Idempotent store (15 readings) | ~85 ms |
| **Full cycle** | **~640 ms** |

The store step is ~85 ms for 15 upserts; the bulk of the cycle is the external API round-trip. Test suite: 12 tests in **<0.1 s**.

---

## Author

**Rishitha** · [GitHub](https://github.com/Rishithar2207)