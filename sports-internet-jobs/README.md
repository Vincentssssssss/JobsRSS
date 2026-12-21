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

The worker starts every collector at boot, staggered 20 s apart, and repeats
every 6 hours. Company portals finish within about 20 minutes; the job boards
search every keyword in every city and take 15–40 minutes each. Jobs appear in
the portal as each source finishes. `scripts/smoke_test.sh` checks a running
stack.

To collect everything once, now, in parallel (e.g. after a fresh install):

```bash
docker compose run --rm worker python scripts/refresh_all.py --skip-rescore --workers 6
docker compose run --rm worker python scripts/refresh_all.py --skip-rescore --sources anta,nike
```

To export the collected jobs as CSV (UTF-8 with BOM, opens in Excel; sorted
Shanghai → Jiangsu/Zhejiang → other, then by relevance):

```bash
docker compose run --rm --no-deps -T worker python scripts/export_csv.py > sports-internet-jobs.csv
docker compose run --rm --no-deps -T worker python scripts/export_csv.py --min-score 50 > strong.csv
```

Columns: region, city, relevance, company, title, industry, industry_basis,
source, posted_at, first_seen_at, last_seen_at, status, url. Job-board rows get
the industry of the tracked company named in the employer field
(`industry_basis = employer name`), otherwise "Job board".

To try one collector without a database:

```bash
docker compose run --rm --no-deps worker python scripts/probe_source.py anta
```

## What is collected

Active jobs after the full run on 2026-12-21. Shanghai and Jiangsu/Zhejiang are subsets of Jobs; "Strong" is rule score ≥ 60.

| Group | Company / board | Jobs | Shanghai | Jiangsu/Zhejiang | Strong | Notes |
|---|---|---:|---:|---:|---:|---|
| Sports brand / 运动品牌 | Nike / 耐克 | 59 | 41 | 2 | 17 |  |
| Sports brand / 运动品牌 | adidas / 阿迪达斯 | 105 | 80 | 2 | 54 |  |
| Sports brand / 运动品牌 | ANTA Group / 安踏集团 (ANTA, FILA, Descente, Kolon) | 1567 | 217 | 227 | 150 |  |
| Sports brand / 运动品牌 | Li-Ning / 李宁 | 164 | 6 | 12 | 6 |  |
| Sports brand / 运动品牌 | Xtep / 特步集团 (Xtep, Saucony, Merrell) | 68 | 9 | 1 | 18 |  |
| Sports brand / 运动品牌 | 361° / 三六一度 | 17 | 0 | 0 | 4 |  |
| Sports brand / 运动品牌 | PEAK / 匹克 | 7 | 0 | 0 | 0 |  |
| Sports brand / 运动品牌 | ERKE / 鸿星尔克 | 148 | 0 | 0 | 4 |  |
| Sports brand / 运动品牌 | QIAODAN / 中国乔丹 (中乔体育) | 39 | 2 | 0 | 9 |  |
| Sports brand / 运动品牌 | PUMA / 彪马 | 17 | 10 | 2 | 2 |  |
| Sports brand / 运动品牌 | Under Armour / 安德玛 | 9 | 9 | 0 | 6 |  |
| Sports brand / 运动品牌 | ASICS / 亚瑟士 | 0 | 0 | 0 | 0 | The SuccessFactors feed is ASICS America only; ASICS China recruits through job boards. |
| Sports brand / 运动品牌 | New Balance / 新百伦 | 0 | 0 | 0 | 0 | Workday currently has no mainland postings; NB China recruits by email (Career_China@newbalance.com). |
| Sports brand / 运动品牌 | Skechers / 斯凯奇 | 38 | 9 | 4 | 4 |  |
| Sports brand / 运动品牌 | lululemon / 露露乐蒙 | 613 | 101 | 115 | 23 |  |
| Sports brand / 运动品牌 | On / 昂跑 | 8 | 6 | 0 | 2 |  |
| Sports brand / 运动品牌 | Decathlon / 迪卡侬 | 534 | 116 | 91 | 44 |  |
| Sports brand / 运动品牌 | Deckers / 德克斯 (HOKA, UGG) | 5 | 4 | 0 | 3 |  |
| Sports brand / 运动品牌 | Mizuno / 美津浓 | 0 | 0 | 0 | 0 | No careers page or ATS; covered through job boards. |
| Sports brand / 运动品牌 | YONEX / 尤尼克斯 | 0 | 0 | 0 | 0 | No live postings on yonex.cn; covered through job boards. |
| Sports brand / 运动品牌 | Converse / 匡威 | 16 | 13 | 1 | 5 |  |
| Sports brand / 运动品牌 | ANTA Group stores / 安踏集团门店 (ANTA, Descente) | 0 | 0 | 0 | 0 | Store-floor hiring; disabled by default |
| Sports brand / 运动品牌 | FILA China stores / 斐乐门店 | 0 | 0 | 0 | 0 | Store-floor hiring; disabled by default |
| Outdoor brand / 户外品牌 | VF Corp / 威富 (The North Face, Vans, Timberland) | 23 | 22 | 0 | 9 |  |
| Outdoor brand / 户外品牌 | Columbia Sportswear / 哥伦比亚 | 0 | 0 | 0 | 0 | Workday currently has no mainland postings; China roles appear on Liepin. |
| Outdoor brand / 户外品牌 | Amer Sports / 亚玛芬 (Arc'teryx, Salomon, Wilson) | 0 | 0 | 0 | 0 | Global careers site; China roles are in amer_sports_cn. |
| Outdoor brand / 户外品牌 | Amer Sports China / 亚玛芬体育 (Arc'teryx, Salomon, Wilson) | 215 | 112 | 29 | 24 |  |
| Outdoor brand / 户外品牌 | KAILAS / 凯乐石 | 128 | 1 | 0 | 4 |  |
| Outdoor brand / 户外品牌 | TOREAD / 探路者 | 0 | 0 | 0 | 0 | No collectable official portal; covered through job boards. |
| Outdoor brand / 户外品牌 | MOBI GARDEN / 牧高笛 | 0 | 0 | 0 | 0 | No collectable official portal; covered through job boards. |
| Outdoor brand / 户外品牌 | CAMEL / 骆驼 | 0 | 0 | 0 | 0 | No collectable official portal; covered through job boards. |
| Outdoor brand / 户外品牌 | Pelliot / 伯希和 | 47 | 0 | 0 | 2 |  |
| Outdoor brand / 户外品牌 | Beneunder / 蕉下 | 85 | 5 | 0 | 9 |  |
| Outdoor brand / 户外品牌 | Bosideng / 波司登 | 0 | 0 | 0 | 0 | No collectable official portal; covered through job boards. |
| Sports retail / 运动零售 | Topsports / 滔搏运动 | 533 | 9 | 23 | 1 |  |
| Sports retail / 运动零售 | Pou Sheng / 宝胜国际 | 10 | 3 | 1 | 1 |  |
| Sports internet / 体育互联网 | Keep | 34 | 1 | 1 | 2 |  |
| Sports internet / 体育互联网 | Hupu / 虎扑 (识货) | 5 | 5 | 0 | 2 |  |
| Sports internet / 体育互联网 | Dongqiudi / 懂球帝 | 6 | 0 | 0 | 0 |  |
| Sports internet / 体育互联网 | LeFit / 乐刻运动 | 144 | 2 | 61 | 28 |  |
| Sports internet / 体育互联网 | Super Monkey / 超级猩猩 | 8 | 2 | 0 | 0 |  |
| Sports internet / 体育互联网 | MIGU / 咪咕 (体育) | 7 | 3 | 4 | 1 |  |
| Internet & e-commerce / 互联网电商 | Alibaba Group / 阿里巴巴 (淘宝天猫, 阿里国际, 饿了么...) | 1960 | 329 | 1177 | 391 |  |
| Internet & e-commerce / 互联网电商 | JD.com / 京东 | 676 | 41 | 27 | 27 |  |
| Internet & e-commerce / 互联网电商 | PDD / 拼多多 (Temu) | 259 | 243 | 0 | 30 |  |
| Internet & e-commerce / 互联网电商 | ByteDance / 字节跳动 (抖音电商) | 5735 | 2805 | 222 | 775 |  |
| Internet & e-commerce / 互联网电商 | Dewu / 得物 | 265 | 253 | 1 | 57 |  |
| Internet & e-commerce / 互联网电商 | Vipshop / 唯品会 | 66 | 11 | 1 | 14 |  |
| Internet & e-commerce / 互联网电商 | Kuaishou / 快手 | 285 | 12 | 39 | 17 |  |
| Internet & e-commerce / 互联网电商 | Xiaohongshu / 小红书 | 397 | 377 | 0 | 88 |  |
| Internet & e-commerce / 互联网电商 | Meituan / 美团 | 1552 | 332 | 54 | 155 |  |
| Internet & e-commerce / 互联网电商 | Tencent / 腾讯 | 691 | 159 | 7 | 13 |  |
| Internet & e-commerce / 互联网电商 | NetEase / 网易 (严选) | 636 | 62 | 339 | 59 |  |
| Internet & e-commerce / 互联网电商 | Bilibili / 哔哩哔哩 | 276 | 270 | 1 | 67 |  |
| Internet & e-commerce / 互联网电商 | SHEIN / 希音 | 204 | 93 | 10 | 50 |  |
| Internet & e-commerce / 互联网电商 | Xiaomi / 小米 (有品) | 482 | 68 | 36 | 24 |  |
| Internet & e-commerce / 互联网电商 | Dingdong / 叮咚买菜 | 35 | 23 | 9 | 17 |  |
| Internet & e-commerce / 互联网电商 | Trip.com / 携程 | 192 | 158 | 2 | 29 |  |
| Fintech & payments / 金融科技支付 | Ant Group / 蚂蚁集团 (支付宝) | 462 | 153 | 241 | 102 |  |
| Fintech & payments / 金融科技支付 | LianLian / 连连数字 | 36 | 0 | 30 | 12 |  |
| Fintech & payments / 金融科技支付 | Shouqianba / 收钱吧 | 11 | 7 | 1 | 1 |  |
| Fintech & payments / 金融科技支付 | Huifu / 汇付天下 | 18 | 5 | 0 | 0 |  |
| Fintech & payments / 金融科技支付 | Lakala / 拉卡拉 | 0 | 0 | 0 | 0 | No official careers portal; hires through BOSS直聘. |
| Fintech & payments / 金融科技支付 | China UMS / 银联商务 | 0 | 0 | 0 | 0 |  |
| Job board / 招聘平台 | Liepin / 猎聘 (job board) | 13175 | 2298 | 5467 | 6302 | Includes headhunter postings with disguised employers (marked 猎头职位) |
| Job board / 招聘平台 | Zhaopin / 智联招聘 (job board) | 4039 | 671 | 1822 | 988 |  |
| Job board / 招聘平台 | 51job / 前程无忧 (job board) | 2655 | 867 | 1756 | 1060 | Headless browser; its firewall blocks after a few hundred searches, run resumes next cycle |
| Job board / 招聘平台 | BOSS Zhipin / BOSS直聘 (job board) | 0 | 0 | 0 | 0 | Needs `BOSS_COOKIE` (logged-in browser cookie) |
| Job board / 招聘平台 | LinkedIn (guest search) | 12 | 12 | 0 | 11 | Rate-limited (HTTP 429) from datacenter IPs; works better from a home/office network |
| **Total** | | **38778** | **10037** | **11818** | **10723** | |

Rules applied to every source:

- **Mainland China only.** Hong Kong, Macau, Taiwan and overseas postings are
  dropped (`backend/app/official/location.py`). Multi-city postings count if any
  city is on the mainland and are filed under their best city.
- **Brands** (`scope: all`) keep every mainland posting.
- **Platforms and job boards** (`scope: keyword`) keep only titles matching
  the profile's role words. Job boards search every `job_board_keywords` entry
  in every `job_board_cities` city (上海, 杭州, 苏州, 南京, 宁波, 北京, 深圳, 广州),
  Shanghai first, up to `JOB_BOARD_MAX_JOBS_PER_SOURCE` (20,000) rows or
  `JOB_BOARD_RUN_BUDGET_SECONDS` (40 min) per run. Throttled searches are
  retried after 15 s and 45 s; three failed searches in a row stop that board
  until its next run, keeping what it already collected.
- Postings missing from their source for `OFFICIAL_SOURCE_STALE_AFTER_DAYS`
  (21) are closed. Age-based closing (`JOB_MAX_AGE_DAYS`) is off by default,
  because large platforms keep roles open for months.
- Job-board postings come from many employers, including headhunter listings
  with a disguised company name (marked 猎头职位); BOSS needs `BOSS_COOKIE`.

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
  (Any, ≥30 default, ≥50, ≥70, ≥80), **AI** (off until LLM scoring is enabled), **Mine**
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
PLAYWRIGHT_DOWNLOAD_HOST=https://registry.npmmirror.com/-/binary/playwright
PYTHON_IMAGE=<mirror>/library/python:3.12-slim
NODE_IMAGE=<mirror>/library/node:22-alpine
POSTGRES_IMAGE=<mirror>/library/postgres:16
```

The backend image includes headless Chromium (about 400 MB) because PDD and
51job only answer real browsers. `INSTALL_PLAYWRIGHT=0` builds without it;
those two sources then log a warning and return nothing.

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
