# Stock Scanner: project memory (current state only)

Read this first in every new session, then `docs/open_items_he.md` (THE one summary: what is
done, what is open, dates), then `docs/system_map_he.md` (vision, 5 pages, decisions, stages).
This file holds what is TRUE TODAY.
- Every page, command, table and document: `docs/reference_he.md`.
- Rules in plain Hebrew, one per score: `docs/rules_valuation_he.md`, `docs/rules_macro_he.md`,
  `docs/rules_news_he.md` — update them in the same commit as the code.
- Every judgment call to verify in the control step: `docs/control_checklist.md` — add to it.
- Data sources and timing: `docs/data_schedule_he.md`.
- **History** (every step, number and fix, word for word): `docs/archive/`, the last full copy of
  this file is `claude_md_full_2026-12-23.md`; older: 2026-12-07, -13, -16. Read them when you
  need the background of a module or a past decision.

**Structure:** 5 pages — 1 value / 2 technical / 3 macro / 4 news (recent, short-term effect) /
5 main (combined: price, name, sector, expected price per horizon; click = full analysis) — plus a
CONTROL page (prediction journal). Layered filters: quant screen -> Claude deep read -> timing ->
combined score -> live tracking. Claude leads the build, every stage on the user's OK.
DESIGN RULE (user 2026-12-17): at first sight everything is clear and MINIMAL; details open only
on a click; the final design of all pages is done together at the end.

| Page | State |
|---|---|
| 1 value | CLOSED 2026-12-16 (paid January items left) |
| 2 technical | waits for the user's definition (`docs/technical_research_he.md`) |
| 3 macro | CLOSED 2026-12-17 |
| 4 news | BUILT 2026-12-23, fixed 2027-01-01, waits for the user's OK to close |
| 5 main | not built (`docs/main_page_ideas_he.md`) |
| control | BUILT, not closed: first results 2027-12-16; extended with pages 2 / 5 |

## !!! Valuation method ("the Torah") — read before touching valuation code !!!
`docs/valuation_method.md` (v5.4, 2026-12-27) is the system's valuation
method: Buffett / Munger principles, 10 steps with exact formulas and
decision rules, sector models, data, gaps, build order, controls. **The
system's valuation must follow its rules.** Any change to the method:
update the document, get the user's approval, then change the code.
Source weights (user): Buffett's / Munger's own writings decide; other
material counts less. APPROVED by the user (v3.0 2026-12-02 ... v4.4
2026-12-13: capitalized software in capex, consensus growth from the TTM to next year; v4.5 2026-12-14: bad scenario keeps base maintenance, no double count; v5.0 2026-12-15: NEUTRAL value (margin of safety only in the cheap call), long growth up to min(rf, 4%) in all models, non-cyclical margin above normal -> halfway, blend DCF / EPV / peers by company type (`valuation.blend`, `BLEND_WEIGHTS`), listed investees at quoted market value after tax (`listed_investments.py`), value >= 2x price -> certainty -10, per-share values + Hebrew reasons / risks (`decision.explain`); v5.1 2026-12-15: declining business (life stage 5) cheap only with grade A at <= 65% of value, `DECLINE_CHEAP`; v5.2 2026-12-16 (user: "valuing on an outdated report is an error"): no call when the next report is overdue, `freshness.py`; the scope-change / spin-off guard approved as a rule the same day; v5.3 2026-12-27: country risk by place of operations (`country_risk.py`, Damodaran), foreign regulated utilities by hand list (`config/sector_overrides.csv`), concession investments in capex and finance income out of the EBIT fallback (`extra_facts.py`); v5.4 same day: value > 3x price resting on free cash flow > 15% of market cap = too_hard until checked (`valuation.cash_doubted`)).

## Dates to remind the user of (details: `docs/open_items_he.md`)
In every new conversation check the dates and remind the user.
| What | When |
|---|---|
| Claude Console key `stocks-scanner` expires -> a new key before any paid run | 2026-12-30 |
| After the paid EODHD period ends (~2027-01-02): check in the first `daily` that prices and NEWS still arrive on the ~$20 plan | first `daily` of January |
| January Claude budget (~$7.5-11), each item on the user's OK, not from cloud sessions | first conversation in January |
| Monthly full run `all`; FRED release dates of 2027 | January |
| 11 stale foreign filers (WSE, AZUL, EMBJ, HUBG, TJGC, CSHR, IVA, NFGC, SLGL, LKFT, ELPC) | 2027-01-15 |
| R2 size (free 10 GB): after every push. Passed 10 GB on 2026-12-23 -> 5 days kept; `pull usage` lags behind a push, sum the manifests for the true size | every push |

## Working with the user (rules — do not break them)
- Reply in **Hebrew only** — every message, including short progress notes
  between steps. Short and simple, no long or complicated explanations.
  Code, commits and this file stay English. Check before sending.
- **End EVERY message with a short bullet summary** of what was said /
  done / decided (user, 2026-12-07), so the user can follow everything.
- The user wants maximum accuracy and honesty. Use "הערה כנה" notes for
  limitations. Never present made-up data as real.
- The user is not a valuation expert and asked Claude to BE the expert:
  propose the professionally correct choice, explain simply.
- **Every problem found gets one of two outcomes, never neither** (2026-12-01):
  fixed, or written down here ("Open issues") with what would fix it.
  Before ending a session, check every problem mentioned is in one state.
- Do not start a new stage before the user agrees. Explain the plan first.
- **Before building anything, restate in one sentence what the USER asked and
  how the build answers it** (2026-12-17: the user asked about market-moving
  statements by influential people / the government; Claude built and tested
  themes in SEC company filings instead, its own idea, without saying clearly
  that this was a different thing). Claude's own ideas are labelled as such and
  never presented as answering the user's request.
- No automatic scheduled runs yet: `daily` is run by hand; scheduling is
  stage 8.
- **One summary only:** "what was done / what is left" lives ONLY in `docs/open_items_he.md`
  (Hebrew); each new one REPLACES the old.
- **Keep this file up to date:** every decision, change, finished task,
  new data source / paid service / setting, issue found or fixed, and the
  next step -> update this file in the same session, commit, push, and tell
  the user in one line. Keep it CURRENT: replace outdated text, move
  history to `docs/archive/` instead of piling it up here (user,
  2026-12-07: "keep only what is relevant today, but delete nothing
  relevant").
- Never write the user's email or API keys into code, config, commits or chat.
- Work on branch `stage-1-data-collection` of `ginoido/stock-scanner`
  (the ONE main branch; user 2026-12-13). A session opened on another
  branch (`claude/...`) merges its work into it before ending (fast-forward)
  and pushes both; commit and push often; commit messages end with the
  session attribution.
- The user will ask for a precise handoff summary before a new
  conversation: write it then in docs/open_items_he.md.
- Do not ask about moving to the next page until everything before it is closed (user, 2026-12-16).
- Talk to the user in PAGE numbers (1 value, 2 technical, 3 macro, 4 news, 5 main, + control),
  not stage numbers.

## Starting a new session — do this first
0. Read the three files above; check the dates and remind the user.
1. `git fetch origin stage-1-data-collection && git checkout stage-1-data-collection && git pull`
2. `pip install -r requirements.txt`
3. `python -m scanner status`. No data -> `python -m scanner pull` (R2, ~4 GB, ~2.5 min). Only if that
   fails, rebuild: `setsid nohup python -m scanner all > rebuild.log 2>&1 &` (~3.5 h, free; it restores
   the paid Claude results from `snapshots/claude/` first, so do NOT re-run `extract-debt`, `captive`,
   `oil`, `interim`, `kpi`, `contingent` — they cost money). If it stops in Yahoo: `yahoo` (resumes),
   then `fundamentals` and `analyze`.
4. `python -m pytest -q` (188 pass).
5. After any data change: `python -m scanner push`. After any paid Claude run: `python -m scanner
   snapshot`, commit and push `snapshots/`.
- Long jobs run detached (`setsid nohup ... &`): background commands are killed after 2 hours.

## Goal
A system that, for every US stock, gives an indication — as accurate as
possible — of whether to invest and what price it is expected to reach,
and spots opportunities (hot sectors). Not investment advice. It must run
continuously (new prices daily, new filings as they come, Claude only on
new filings).
Final output (user 2026-12-15; `docs/system_map_he.md`): FIVE pages —
(1) value: true value of company and share from the valuation only, with
the chance (and, next, the time) to reach it; (2) technical: defined by the
user later; (3) macro: upcoming releases, consensus, strength of the
effect, per sector; (4) news: recent news / announcements only, short-term
effect (official US government / DoD directive = very strong, an
unofficial remark = weak; a theme = unusual rise in coverage); (5) main
page: everything combined — price, name, sector, expected price per
horizon (short: 1-2 weeks, 1 month; long: 1, 2, 5 years) with the chance
the analysis is right; a click opens the full analysis.
"נסחרת בחסר" = price BELOW our fair value (not short interest). Valuation
is NEUTRAL since v5.0 (best estimate); strictness only in the cheap call.

## Agreed decisions
- Universe: US common stocks on Nasdaq / NYSE / CBOE, market cap > $300M,
  average daily dollar volume > $1M, no ETFs / SPACs / closed-end funds /
  preferreds (~3,100 companies). A micro-cap page may come later.
- Valuation per sector (banks, insurers, REITs, BDCs, utilities, oil,
  cyclicals, pre-revenue biotech each have their own model).
- Data: SEC (free), Yahoo (free, unofficial; prices, estimates, earnings dates, statements), FRED, FINRA, Damodaran, FDIC,
  ClinicalTrials.gov, EIA (optional key), EODHD (paid).
- **Claude API from cloud sessions is BLOCKED (found 2026-12-20):** the API answers 403
  "Access restricted by network policy" because the Console key belongs to another
  organization than this claude.ai session (a security protection; the Console IP allowlist
  is OFF, not the cause). So NO paid Claude step runs from these sessions: `claude-daily`,
  `news-claude`, `statements claude-*`, the January budget items. They run on the user's
  own computer or in GitHub Actions (stage 8). User decision: postpone to stage 8. The
  Console key `stocks-scanner` EXPIRES 2026-12-30 -> a new key is needed before any paid run.
- Paid services:
  | Service | Status | Cost |
  |---|---|---|
  | EODHD EOD All World | bought 2026-12-02, keep (prices incl. delisted, news) | ~$20/month |
  | EODHD Fundamentals | CANCELLED by the user 2026-12-27; history kept in `eodhd_*` tables and `data/raw/eodhd`, no new data | $0 |
  | Claude API (Haiku 5.5, Batch) | cap $10/month, alert at $5; ~$2 left for December | small |
  | Cloudflare R2 | free plan | $0 expected |
- Claude extraction rule: test on ~50 filings and check accuracy before a
  full run; every paid run needs the user's OK.
- Alerts via Telegram (stage 8). TradingView (user has it) may send alerts.
- The backtest is CONTROL only: it never tunes the valuation formula (user). It DOES feed the probabilities / combined score (calibrated, tested out of sample; user 2026-12-15).

## Environment and accounts
- Cloud environment `stock-scanner`; new network hosts only with the user's OK (approved list in the
  archive copy of this file). Blocked for servers, not bypassed: cnbc.com, truthsocial.com, commerce.gov,
  fiercebiotech.com, bls.gov, YouTube video details, the war.gov contract list.
- Environment variables (set by the user; never print them): `SEC_USER_AGENT`;
  `SCANNER_ANTHROPIC_API_KEY` (pass it explicitly to `anthropic.Anthropic(api_key=...)`);
  `SCANNER_FRED_API_KEY` (masked by `econ_schedule._mask`); `SCANNER_EODHD_API_KEY` (only as the
  `api_token` query parameter; `scanner/sources/eodhd.py` masks it, never log a URL with it; limiter
  800 calls/min, 100,000/day).
- Data in `data/` (git-ignored, ~6 GB), lost when the machine is reclaimed. Permanent home: private
  Cloudflare R2 bucket `stock-scanner-data` (`scanner/cloud.py`): `push` uploads changed files
  (content-addressed), keeps the last snapshot of each of the last 5 days (>= 3; 7 until it passed 10 GB, 2026-12-23),
  `history/valuation/<date>.parquet` forever, `archive/<path>` never pruned (`archive put|list|get`; old
  backtest runs). `pull` / `pull list` / `pull usage` / `pull <manifest>`. Beyond the free 10 GB: ~$0.015
  per GB-month.
- R2 token `stock-scanner-admin` is a network secret for api.cloudflare.com (the proxy adds it); in GitHub
  Actions set it as secret `CLOUDFLARE_API_TOKEN`. The S3 token `stock-scanner` is kept by the user.
- GitHub repo is PUBLIC (user agreed); keys only in encrypted secrets; 2FA on. Stage 8 TODO: branch
  protection, approval for fork PR workflows, never `pull_request_target`.

## How the system runs
Every command: `docs/reference_he.md`. The core:
```
python -m scanner all            # full collection + fundamentals + analyze (~3.5 h, monthly)
python -m scanner daily [nopush] # incremental update (~40 min; ~2 h when weekly sources are due) + push; detached
python -m scanner analyze        # valuation, decisions, probabilities
python -m scanner status | pull | push | snapshot | restore
python -m pytest -q
```
- `daily` (`scanner/daily.py`; run by hand until stage 8): slow sources when due (`INTERVALS`), prices, SEC
  filings since the last run, Yahoo 1/5 of the list + earnings window, paid Claude steps on new filings
  (`claude_daily.py`, guard day $0.50 / month $4.00), fundamentals, analyze, controls (check-eodhd,
  check-yahoo, freshness), value page, journal, macro, news, push. A failed step does not stop the others;
  the last log line lists failures.
- `interim.build()` must get ALL run names (`["interim"] + state claude.interim_runs`). Re-run
  `equity-income` when annual reports change; `analogs build` after every backtest; `news-feed weights`
  after every `statement-impact`.

## Stages and status
1. **Data collection — done.** SEC companyfacts + XBRL instances, Yahoo, FRED, FINRA, Damodaran, FDIC, trials,
   insider / 13F, FX, EODHD (prices incl. delisted, news).
2. **Valuation v5.4 — done** (page 1, `data/site/value_he.html`). Code: `fundamentals.py`, `metrics.py`,
   `owner.py`, `valuation.py`, `analysis.py`, `quality.py`, `selection.py`, `sector_models.py`, `decision.py`,
   `checks.py`, `value_page.py`. Not built: the deep read by Claude (principle 5: the latest report of each
   company, cheap first, then every new one; paid, January).
   - "expensive" = information only; equity REITs get no "cheap" call until occupancy / refinancing data exist.
   - ONE TARGET: decision, gap, chance, time and analogs all use the WEIGHTED value (`backtest.value_gap`).
   - Standing controls: `check-eodhd` (reviewed gaps in `config/eodhd_check_accepted.csv`), `check-yahoo`,
     `freshness` (report missing at ours / late company -> `report_overdue`, too_hard; predecessor / successor
     quarter -> `new_entity`, too_hard until a year of own statements).
   - Foreign filers without a 6-K interim: `yahoo-interim` (warning `statements_from_yahoo`).
   - Counts of today (value / cheap / fair ...): `docs/open_items_he.md`.
3. **Backtest + probabilities — done** (`backtest.py`, monthly 2010-2026, point in time, incl. delisted). v5.2:
   cheap beat the median stock 56.3 / 57.3% (12 / 24 m), grade A 59.1 / 61.7%; expensive no edge.
   Lacks past consensus, contingent liabilities, KPIs, captive data.
   - Chance to reach the value: `p_reach_final_12m / 24m` = average of the reach model and 150 similar past cases
     (`analogs.py`), out-of-sample AUC 0.82 / 0.79, mostly from the gap size. A FIRST estimate (user); the exact
     chance comes on the main page.
   - Company events (`events.py`: 8-K + FDA): a reason only when the jump covers >= 1/3 of the needed rise.
     Catalysts, insider buys, earnings beats: no consistent gain for the chance -> information only.
   - CONTROL page + journal (`journal.py`, `data/site/control_he.html`): every valued stock every day, never
     rewritten; starts 2026-12-16; side signals in `journal_signals`.
4. **Technical (page 2)** — the user is going over charts and will define it. Approved: horizons week / month /
   3 / 6 months / year, from numbers only (no images), range + tendency, everything tested on the past.
5. **Macro + news (pages 3, 4) — built. INFORMATION ONLY, weight zero: no edge found on the past.**
   - **Macro** (`macro_study.py` -> `macro_board.py` -> `macro_page.py`; calendar `econ_calendar.py`,
     `econ_schedule.py`, `econ_others.py`, results `econ_actuals.py`; table `econ_events`): surprises are priced on the day, no drift.
     Consensus exists only in the week before a release -> stage 8 needs a Sunday / Monday refresh.
   - **News** (`news_feed.py` collect / classify, `news_impact.py` power, outcomes, cards, suppliers,
     `news_page.py`; older parts `news.py`, `news_themes.py`, `news_contracts.py`, `news_gdelt.py`). Rules decided
     by the user 2026-12-21, impact built 2026-12-23. Tested without an edge: hot sectors, news score, tone,
     contracts, SEC filing themes (`sec_themes.py`, not in `daily`), statements in titles (`news_speakers.py`) and
     from the source (`statements_history.py`). Size of the day-0 move (`statement_impact.py`): repeats only for
     cannabis, nuclear, telehealth, Trump on steel, FDA on gene / cell, Zuckerberg on big tech, Cramer on crypto.
   - Built and waiting for stage 8 (paid, both approved): `news-claude` (~$0.05 a day), `statements claude-*` (~$0.15).
6. **Main page + combined score** (page 5): expected price per horizon and the chance it is right; weights from
   history under the five caution rules.
7. **Website**: the pages + an analysis window per stock, sector ETF / index page, fundamental / technical match.
8. **Automation** (GitHub Actions, GitHub Pages) + Telegram. Test first if Yahoo blocks GitHub servers (fallback
   EODHD). Idea, not decided: a light refresh (~1 min) timed to releases + a "refresh now" link.
9. **Results tracking and paper trading** before real money.

## Open issues / known limitations (what it is -> what would fix it)
- 11 stale foreign filers -> checked daily; again 2027-01-15. New on 2026-12-23: 7 with a report missing at ours, 4 late (list in
  `docs/open_items_he.md`), no "cheap" call meanwhile.
- v5.3 leftovers: multi-country weights in `config/country_exposure.csv` are approximate -> SEC segment data; growth in local currency vs a
  USD rate (value too high where inflation is high) -> convert growth, user's OK; finance income in the EBIT fallback was a draw against EODHD (38 / 38).
- **Nasdaq calendar does not answer this server since 2026-12-17.** Actual results now come from FRED as published on the day,
  then from Yahoo's calendar for what FRED lacks (`econ_actuals.py`, both on the user's OK 2026-12-30; FRED 75 of 79 series, Yahoo
  38 of 40 names agree with ours; `config/econ_fred_check.csv`, `econ_yahoo_check.csv`; results kept in `econ_fred_actuals`).
  Yahoo deletes past days after ~2 weeks -> run `daily` at least every 2 weeks or those results are lost.
  Still without a result: weekly oil / gas stocks (-> free EIA key), S&P Global PMI, vehicle sales, advance inventories.
  Consensus: only Forex Factory's current week, plus what was collected before 2026-12-17.
- CIG operating cash flow 2.3B BRL vs 3.9B at EODHD (not an input of its model) -> check the definition.
- WTM revenue 40% above EODHD (not an input of its model) -> check the definition. HPK capex 6M vs 395M at EODHD -> check.
- 5 foreign interim 6-Ks (GIB, IPX, ICLR, MFG, BMA) wait for a paid Claude run; they leave the 30-day window from 2027-01-15
  (`INTERIM_LOOKBACK_DAYS`). A refused send no longer marks filings as checked (fixed 2026-12-23).
- 12 non-financial companies without D&A (NWPX, INVA, AGI, FENC, OBE, LKFT, PMT, AUGO, SITE, MTA, IVA, MRP), listed
  investees of companies without the tag, insurance receivables (PCG), Chemours' long-term settlement, REIT
  occupancy / refinancing, KPI history, Centerra, Copel -> paid Claude reads, January.
- Sum of the parts (method step 1 / 8: holding companies, a segment > 25% of profit) is NOT built, only finance arms
  (`captive`); found 2026-12-23 -> SEC XBRL segment data (free), on the user's OK.
- Stellantis (losses), BEPC (negative equity): no value, correct. First Republic missing (no SEC XBRL).
- Model views, not data errors: GM / Toyota, oil majors, WU, ZIM, health insurers (CI, HUM, CVS) look cheap;
  TSLA / AXON far below price -> look at them in the deep read.
- FRED data in the macro study is revised (small look-ahead). FRED monthly data lag by their release.
- Insider buys: SEC's quarterly bulk set (up to ~3 months late). DoD awards ~90 days late.
- Page 4 fixed 2027-01-01 (user's OK): one line per story, commentary = press opinion, ticker / one FDA approval = company, 20 medium
  stories at first sight. Left: a story told in very different words still shows several times (chip export bill 6 lines, copper tariff 4), a few off-topic titles
  -> Claude, stage 8. Items journaled before that day keep the old classification.
- News classification by words makes mistakes -> Claude, stage 8. `config/supply_chains.csv` is hand-made -> check yearly.
- Claude cost tracking is an estimate (x2).
- Host `nexus-finance-prod.media.yahoo.com` not allowed -> no action unless a Yahoo table comes back empty.
