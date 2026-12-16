# Sports & Internet Jobs

A self-hosted job tracker for a senior candidate in **sports brands and internet
e-commerce** in **mainland China** (Shanghai first, then Jiangsu/Zhejiang, then
the rest of the mainland). Forked from JobsRSS (`../backend`, `../frontend`):
same collectors framework, pipeline, scheduler and portal, with a new candidate
profile, source list and location rules.

Current priority is **coverage**: collect every relevant job. Ranking is a
simple rule score; LLM fit scoring is wired in but off (see
[LLM fit scoring](#llm-fit-scoring-later)).

## Services

| Service    | What it does                                              | Default host port |
|------------|-----------------------------------------------------------|-------------------|
| `postgres` | PostgreSQL 16, data in the `postgres_data` volume         | 5433 (localhost only) |
| `api`      | FastAPI: `/jobs`, `/sources/official`, `/rss/*`, `/healthz` | 8100            |
| `worker`   | APScheduler: runs every collector every 6 hours           | –                 |
| `frontend` | Next.js portal                                            | 3100              |

Ports default away from JobsRSS (3000/8000), so both can run on one machine.

## Quick start

```bash
cd sports-internet-jobs
cp .env.example .env          # set POSTGRES_PASSWORD at least
docker compose up -d --build
```

- Portal: http://localhost:3100
- API: http://localhost:8100/jobs, http://localhost:8100/docs
- Source coverage: http://localhost:8100/sources/official

The worker starts every collector at boot, staggered 20 s apart. The first full
pass takes roughly 30–60 minutes (large portals are searched keyword by keyword);
jobs appear in the portal as each source finishes. `scripts/smoke_test.sh`
checks a running stack.

To collect everything once, now, in parallel (e.g. after a fresh install):

```bash
docker compose run --rm worker python scripts/refresh_all.py --skip-rescore --workers 6
docker compose run --rm worker python scripts/refresh_all.py --skip-rescore --sources anta,nike
```

To try one collector without a database:

```bash
docker compose run --rm --no-deps worker python scripts/probe_source.py anta
```

## What is collected

SOURCES_TABLE_PLACEHOLDER

Rules applied to every source:

- **Mainland China only.** Hong Kong, Macau, Taiwan and overseas postings are
  dropped (`backend/app/official/location.py`). Multi-city postings count if any
  city is on the mainland and are filed under their best city.
- **Brands** (`scope: all`) keep every mainland posting.
- **Platforms and job boards** (`scope: keyword`) are searched with each
  keyword in `search_keywords` (job boards: `job_board_keywords` ×
  `job_board_cities`) and keep only titles matching the profile's role words.
- Postings not seen for `OFFICIAL_SOURCE_STALE_AFTER_DAYS` (21) or older than
  `JOB_MAX_AGE_DAYS` (60) are closed.

## Ranking and the portal

`backend/config/profile.yaml` holds the candidate profile: search keywords,
role words (招商, 商家运营, 品类, 采销, 买手, 品牌合作, BD, 电商运营, 渠道/经销商,
商品企划, 供应链, 商业计划, 数据分析, 策略, 客户拓展, 商户 ...), seniority words,
sports/outdoor industry words, and negatives (实习/校招) and off-profile roles
(engineering, store staff, finance, HR). Edit it and
`docker compose restart api worker`; stored jobs are re-scored at startup.

The **rule score** (0–100): profile role in the title +40 (adjacent role +20),
director/head +25 (senior/manager +15), sports industry or sports company +10,
Shanghai +15 / Jiangsu-Zhejiang +10 / other mainland +3. Early-career postings
score 0; off-profile roles are capped at 15.

The portal (same layout as JobsRSS):

- **Sort: Relevance** (default) lists Shanghai first, then Jiangsu/Zhejiang,
  then other cities, each by rule score. Newest and AI score sorts are also there.
- Chips: **Region** (上海 / 江浙沪 / 江浙 / 其他城市 / 未注明), **Industry**
  (sports & outdoor, internet & e-commerce, fintech, job boards), **Relevance**
  (Any, ≥30 default, ≥50, ≥70), **AI** (off until LLM scoring is enabled), **Mine**
  (favorites, applied, not viewed).
- **Source coverage** lists every company in the registry with its live job
  count; click one to see its jobs.
- Favorites, Applied and view history, job detail pane (J/K to step), RSS feeds.

API filters: `GET /jobs?sort=relevance&location_category=confirmed_shanghai,confirmed_yangtze_delta&category=sports_brand,outdoor_brand&min_score=50&q=招商`.

## LLM fit scoring (later)

The JobsRSS LLM reranker is kept as is. To turn it on, set in `.env`:

```env
LLM_RERANK_ENABLED=true
LLM_PROVIDER=openai          # or qwen (DashScope), any OpenAI-compatible endpoint
LLM_API_KEY=...
LLM_MODEL=gpt-4o-mini        # qwen-plus with LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MIN_RULE_SCORE=40        # only jobs at or above this rule score are sent
```

`LLM_TARGET_PROFILE` defaults to a summary of this candidate
(`backend/app/core/config.py`). Scores appear on cards and the AI chips and
sort start working; `scripts/refresh_all.py --skip-collect` scores the backlog.

## Configuration

Everything host-specific is in `.env` (see `.env.example`, every key is listed
with a working default): ports and bind addresses, database credentials or an
external `DATABASE_URL`, base images and package mirrors, collection intervals
and caps, `ENABLED_SOURCES` / `DISABLED_SOURCES`, optional job-board cookies,
LLM and digest email settings. Nothing is tied to a path or host name.

For builds inside mainland China, point the mirrors at local registries:

```env
PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
NPM_REGISTRY=https://registry.npmmirror.com/
PYTHON_IMAGE=<mirror>/library/python:3.12-slim
NODE_IMAGE=<mirror>/library/node:22-alpine
POSTGRES_IMAGE=<mirror>/library/postgres:16
```

## Deploy and migrate

The app is four containers and one volume. To move it to another machine:

1. **Back up** on the old host:
   ```bash
   docker compose exec -T postgres pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > backups/sijobs.dump
   ```
   (or skip this: a fresh install re-collects everything within an hour; only
   favorites/applied marks would be lost).
2. **Copy** the `sports-internet-jobs/` directory, your `.env` and the dump
   (or `git clone` the repository and copy `.env`).
3. **Start** on the new host: `docker compose up -d --build` (adjust ports,
   `RSS_BASE_URL`, `ALLOWED_ORIGINS` and mirrors in `.env` first).
4. **Restore** (stop the worker first so it does not collect into the empty DB):
   ```bash
   docker compose stop worker
   docker compose exec -T postgres pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists < backups/sijobs.dump
   docker compose start worker
   ```
5. Run `scripts/smoke_test.sh`.

Notes:

- Images contain the code; `backend/config/profile.yaml` is mounted so the
  profile can be edited in place. For development, add the override that mounts
  all source code: `docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d`.
- To use a managed PostgreSQL, set `DATABASE_URL` and remove/ignore the
  `postgres` service (`docker compose up -d api worker frontend`). The schema is
  created and migrated automatically at startup.
- Behind a reverse proxy, expose only the frontend (it proxies the API under
  `/api/backend`); set `API_BIND=127.0.0.1` and `POSTGRES_BIND=127.0.0.1`.
- Collectors call public career sites and job boards directly; the host needs
  outbound HTTPS to them. Some boards rate-limit datacenter IPs (see notes in the
  sources table) and work better from a residential or office network.

## Adding a source

See [docs/COLLECTOR_CONTRACT.md](docs/COLLECTOR_CONTRACT.md): add the company to
`backend/app/official/registry.py`, write a collector in
`backend/app/official/collectors/`, register it in `catalog.py`, test it with
`scripts/probe_source.py`, and add a fixture-based parser test.

## Development

```bash
cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
python scripts/probe_source.py --all --json-out /tmp/coverage.json
```
