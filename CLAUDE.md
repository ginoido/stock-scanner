# Stock Scanner: project memory (current state only)

Read this first in every new session, then `HANDOFF.md`, then
`docs/system_map_he.md` (the user's vision). This file holds what is TRUE
TODAY: rules, decisions, where the work stands, what comes next.
**Full history up to 2026-12-07** (every step, number and fix, with the
reasons) is kept word for word in `docs/archive/claude_md_full_2026-12-07.md`
— read it when you need the background of a module or a past decision.
**Control checklist** (every judgment call to verify in the control step):
`docs/control_checklist.md` — add to it whenever such a choice is made.

## !!! Valuation method ("the Torah") — read before touching valuation code !!!
`docs/valuation_method.md` (v4.3, 2026-12-07) is the system's valuation
method: Buffett / Munger principles, 10 steps with exact formulas and
decision rules, sector models, data, gaps, build order, controls. **The
system's valuation must follow its rules.** Any change to the method:
update the document, get the user's approval, then change the code.
Source weights (user): Buffett's / Munger's own writings decide; other
material counts less. APPROVED by the user (v3.0 2026-12-02 ... v4.3
2026-12-07).

## פתוח לעתיד הקרוב (עודכן 9 בדצמבר 2026). בכל שיחה חדשה: לבדוק את התאריכים ולהזכיר למשתמש
| # | מה | מתי לטפל | תזכורת |
|---|---|---|---|
| 1 | **לבטל את מנוי EODHD Fundamentals** (כ-60 דולר, הנתונים כבר הורדו) | עד 2 בינואר 2027 | להזכיר למשתמש מ-28 בדצמבר 2026, בכל שיחה, עד שהוא מאשר שביטל |
| 2 | **לעצור ולעשות סדר (בקשת המשתמש, 9 בדצמבר):** המשתמש מרגיש שהכל נהיה בלאגן. בשיחה הבאה לא בונים שום דבר חדש. קודם: (1) להסביר בפשטות את החוקיות של היום: שווי ומניה זולה, מאקרו, חדשות; (2) להציע סדר וייעול; (3) להציג את הסיכום והדברים הפתוחים. פירוט ב-HANDOFF.md סעיף 2a וב-docs/open_items_he.md. שלב 5 (מאקרו וחדשות) נבנה ב-7 וב-8 בדצמבר | עכשיו, בתחילת השיחה הבאה | בתחילת השיחה הבאה |
| 3 | **שלב 4: ניתוח טכני.** למשתמש יש רעיונות, והוא עוד חושב. התוכנית ב-`docs/stage4_plan_he.md` | אחרי שלב 5 | לשאול את המשתמש בסוף שלב 5 |
| 4 | **תקציב Claude של ינואר (כ-7.5 עד 11 דולר):** (א) החלטה 7: החזרי ביטוח מול תביעות (PG&E) והחלק לטווח ארוך בהסדר של Chemours, כ-4 דולר; (ב) היסטוריית מדדי פעילות (תפוסה, צבר, NRR) לתנאי 4 של החפיר ול-REIT, כ-3.5 עד 7 דולר, קודם בדיקה על 30 חברות; (ג) מחזור חוב בריבית של היום ל-REIT, ואז בדיקה היסטורית אם להחזיר להן "זולה"; (ד) Centerra (CGAU): הדוחות השנתיים 2024-2025 בלי XBRL, קריאה ב-Claude, כ-0.02 דולר; (ה) Copel (ELPC): ניסיון חוזר על דוח הרבעון (תשובה לא תקינה ב-7 בדצמבר) | מ-1 בינואר 2027 (התקציב מתחדש) | בשיחה הראשונה בינואר, לקבל אישור לכל הוצאה |
| 5 | **11 חברות זרות עם דוחות ישנים.** WSE, AZUL, EMBJ: אין דוח ביניים בדוחות 6-K מאז הדוח השנתי. HUBG: הגישה באיחור את הדוח הרבעוני (NT 10-Q), סימן אזהרה אמיתי. TJGC: צו עצירה של ה-SEC. CSHR, IVA, NFGC, SLGL, LKFT: נדחו בבדיקות, ובצדק. ELPC: ראו שורה 4 | הריצה היומית בודקת לבד כל 6-K חדש. לבדוק שוב באמצע ינואר 2027 | 15 בינואר 2027 |
| 6 | **איסוף מחדש של הנתונים ההיסטוריים מ-SEC** (בחינם, כ-25 דקות) כדי שגם בבדיקה ההיסטורית יהיו תגי ירידות הערך והכנסות ההשקעה החדשים | בריצת `all` החודשית הבאה | ריצת `all` הבאה (בערך 1 בינואר 2027) |
| 7 | **פחת חסר ב-12 חברות לא פיננסיות** (NWPX, INVA, AGI, FENC, OBE, LKFT, PMT, AUGO, SITE, MTA, IVA, MRP): אין שום תג, גם לא פרטי. אפשר לקרוא מהטקסט עם Claude (כ-0.05 דולר) | ינואר 2027, עם התקציב | עם שורה 4 |
| 8 | **שלבים 6-9:** 6 שקלול ועמוד "מניות חמות"; 7 אתר; 8 אוטומציה (GitHub Actions), טלגרם, הגנה על ענפי הקוד, בדיקה אם Yahoo חוסם שרתים של GitHub; 9 מסחר על הנייר. מפה: `docs/system_map_he.md` | אחרי שלבים 4-5, כל אחד רק באישור | לשאול בסוף כל שלב |
| 9 | **מגבלות ידועות (לא תקלות):** המודל קשוח בכוונה (שווי חציוני כ-30% מתחת למחיר); "יקרה" היא מידע בלבד; בבדיקה ההיסטורית אין קונצנזוס עבר ואין התחייבויות תלויות; Honda / Stellantis "קשה מדי"; First Republic חסרה; אין סוג נכס ל-REIT; ארבע חברות בלי סך התחייבויות (WPP, CLSK, RTO, CNK) | לבחון בשלב הבקרה (`docs/control_checklist.md`) | - |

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
- No automatic scheduled runs yet: `daily` is run by hand; scheduling is
  stage 8.
- **One summary only (2026-12-03):** every new "what was done / what is
  left" summary (HANDOFF.md, docs/open_items_he.md) REPLACES the old one.
- **Keep this file up to date:** every decision, change, finished task,
  new data source / paid service / setting, issue found or fixed, and the
  next step -> update this file in the same session, commit, push, and tell
  the user in one line. Keep it CURRENT: replace outdated text, move
  history to `docs/archive/` instead of piling it up here (user,
  2026-12-07: "keep only what is relevant today, but delete nothing
  relevant").
- Never write the user's email or API keys into code, config, commits or chat.
- Work on branch `stage-1-data-collection` of `ginoido/stock-scanner`;
  commit and push often; commit messages end with the session attribution.
- The user will ask for a precise handoff summary before a new
  conversation: write it then in HANDOFF.md + docs/open_items_he.md.

## Starting a new session — do this first
0. Read this file, `HANDOFF.md`, `docs/system_map_he.md`; check the dates in
   "פתוח לעתיד הקרוב" and remind the user.
1. `git fetch origin stage-1-data-collection && git checkout stage-1-data-collection && git pull`
2. `pip install -r requirements.txt`
3. `python -m scanner status`. No data -> `python -m scanner pull` (latest
   snapshot from R2, ~3.6 GB, ~1-2 min). Only if that fails, rebuild:
   `setsid nohup python -m scanner all > rebuild.log 2>&1 &` (~3.5 h, free;
   it restores the paid Claude results from `snapshots/claude/` first, so do
   NOT re-run `extract-debt`, `captive`, `oil`, `interim`, `kpi`,
   `contingent` — they cost money). If it stops in Yahoo:
   `setsid nohup python -m scanner yahoo > y.log 2>&1 &` (resumes), then
   `fundamentals` and `analyze`.
4. `python -m pytest -q` (105 pass), `python -m scanner analyze`.
5. After any data change: `python -m scanner push`. After any paid Claude
   run: `python -m scanner snapshot`, commit and push `snapshots/`.
- Long jobs must run detached (`setsid nohup ... &`): background commands
  are killed after 2 hours.

## Goal
A system that, for every US stock, gives an indication — as accurate as
possible — of the chance that an investment succeeds, and spots
opportunities (hot sectors). Not investment advice. It must run
continuously (new prices daily, new filings as they come, Claude only on
new filings).
Final output (user, 2026-12-07; map `docs/system_map_he.md`, visual
`docs/system_map_he.html`): FOUR scores per stock, each on its OWN page
showing only that score — (1) valuation: probability the price reaches our
fair value; (2) technical: probability of a rise; (3) news / hot sectors:
rank within the sector by the weight of the news (official US government /
Department of Defense directive = very strong, an unofficial remark by an
official = weak; a theme = unusual rise in coverage across sources); (4)
macro: expected effect of upcoming announcements — then ONE combined score
(weights learned from history where data exists) on a "hot stocks" page,
hottest first (hot sector + technicals up + price below fair value).
"נסחרת בחסר" = price BELOW our fair value (not short interest). Valuation
stays strict (Buffett) for now; maybe loosen a little in the control step.

## Agreed decisions
- Universe: US common stocks on Nasdaq / NYSE / CBOE, market cap > $300M,
  average daily dollar volume > $1M, no ETFs / SPACs / closed-end funds /
  preferreds (~3,100 companies). A micro-cap page may come later.
- Valuation per sector (banks, insurers, REITs, BDCs, utilities, oil,
  cyclicals, pre-revenue biotech each have their own model).
- Data: SEC (free), Yahoo (free, unofficial), FRED, FINRA, Damodaran, FDIC,
  ClinicalTrials.gov, EIA (optional key), EODHD (paid).
- Paid services:
  | Service | Status | Cost |
  |---|---|---|
  | EODHD EOD All World | bought 2026-12-02, keep (prices incl. delisted, news) | ~$20/month |
  | EODHD Fundamentals | bought 2026-12-02, everything downloaded; **cancel by 2027-01-02** | ~$60 once |
  | Claude API (Haiku 5.5, Batch) | cap $10/month, alert at $5; ~$2 left for December | small |
  | Cloudflare R2 | free plan | $0 expected |
- Claude extraction rule: test on ~50 filings and check accuracy before a
  full run; every paid run needs the user's OK.
- Alerts via Telegram (stage 8). TradingView (user has it) may send alerts.
- The backtest is CONTROL only: it never tunes the method (user).

## Environment and accounts
- Cloud environment `stock-scanner`; network allows the data hosts (SEC,
  Yahoo, FRED, EODHD, FDIC, Cloudflare API, Berkshire / article sites).
- Environment variables (set by the user; never print them):
  `SEC_USER_AGENT`, `SCANNER_ANTHROPIC_API_KEY` (the name
  `ANTHROPIC_API_KEY` is reserved by the session; pass it explicitly:
  `anthropic.Anthropic(api_key=os.environ["SCANNER_ANTHROPIC_API_KEY"])`),
  `SCANNER_EODHD_API_KEY` (EODHD accepts it ONLY as the `api_token` query
  parameter, so proxy secrets cannot be used; `scanner/sources/eodhd.py`
  masks it in every error — never log a URL with it; limiter 800 calls/min,
  100,000 calls/day).
- Data in `data/` (git-ignored, ~3.6 GB with backtest tables), lost when
  the machine is reclaimed -> permanent home in R2:
  - Private Cloudflare R2 bucket `stock-scanner-data` (user's free
    account). `scanner/cloud.py`: `push` uploads changed files
    (content-addressed `objects/<sha256>`, > 90 MB in parts, dirs with
    >= 200 files as one tar.gz because of the 1,200 requests / 5 min API
    limit), manifests per snapshot + `latest.json`, keeps 7 days (>= 3
    snapshots), and one `history/valuation/<date>.parquet` per day
    forever. `pull` / `pull list` / `pull <manifest>`.
  - Token `stock-scanner-admin` (Admin Read & Write, R2) is a network
    secret for api.cloudflare.com on the environment (proxy adds it; this
    is what cloud.py uses; for GitHub Actions set it as repository secret
    `CLOUDFLARE_API_TOKEN`). Token `stock-scanner` (S3 keys, bucket only)
    is kept by the user, not stored by us. Account ID is not secret
    (read from the API or `SCANNER_R2_ACCOUNT_ID`).
  - Known cost issue: daily rewrites big tables whole (~5 GB of 7-day
    snapshots); optimisation later (split by year / cik).
- GitHub repo `ginoido/stock-scanner` is PUBLIC (user agreed: unlimited
  free Actions minutes; keys only in encrypted secrets); 2FA on. Stage 8
  TODO: branch protection, "require approval for fork PR workflows", never
  use `pull_request_target`.

## How the system runs (main commands)
```
python -m scanner all            # full collection + fundamentals + analyze (~3.5 h)
python -m scanner daily [nopush] # incremental update (~40 min), then push
python -m scanner analyze        # re-run valuation, decisions, probabilities
python -m scanner status | pull | push | snapshot | restore
python -m scanner backtest <prices|map|sec|sec-missing|fundamentals|splits|panel|run|calibrate|eodhd-ciks|manual-ciks|selection-tables>
python -m scanner eodhd econ|fundamentals|parse|all
python -m scanner macro-study    # stage 5a study (control)
python -m scanner macro-board    # stage 5a board, page data/site/macro_he.html, macro score
python -m scanner threshold-check | overpriced-study | equity-income | custom-da
python -m scanner extract-debt|captive|oil|interim|kpi|contingent ...   # PAID (Claude)
python -m scanner claude-daily [dry]                                    # paid steps on new filings only
python -m pytest -q
```
- `daily` (`scanner/daily.py`): slow sources when due (`INTERVALS`:
  universe / insider / 13F / FDIC / trials / custom-da / lease-rpages
  weekly, short interest 3 days, macro daily; times in `data/state.json`);
  prices = last month merged (`merge_prices`: split -> full re-download,
  dividend -> rescale, new ticker -> full history); universe prices
  refreshed (`refresh_universe_prices`); SEC only for companies in the
  EDGAR daily index since the last run; XBRL instances only for new
  filings; Yahoo 1/5 of the list per weekday + earnings window + new
  names; paid Claude steps on new filings (`claude_daily.py`, guard: day
  $0.50 / month $4.00 estimated x2); then fundamentals, analyze, push. The
  full `all` should still run about monthly.
- Operational notes: `interim.build()` must get ALL run names
  (`["interim"] + state claude.interim_runs`) — a bare build() keeps only
  the first run. Re-run `equity-income` when annual reports change.

## Stages and status (renumbered 2026-12-07)
1. **Data collection — done.** SEC companyfacts + XBRL instances (latest
   filings, foreign filers), Yahoo, FRED, FINRA short interest, Damodaran,
   FDIC, trials, insider / 13F, FX (FRED + Yahoo for 25 more currencies).
2. **Fundamentals and valuation v4.3 — done.** Point-in-time statements
   (`fundamentals.py`), metrics (`metrics.py`), owner earnings / DCF /
   bridge (`owner.py`, `valuation.py`, `analysis.py`), quality
   (`quality.py`), decision + certainty grade (`decision.py`), checks
   (`checks.py`), selection rules v4.0 (`selection.py`), sector models v4.1
   (`sector_models.py`: regulated utilities, REITs, lenders with FDIC
   capital and bank moat, insurers, BDCs), Claude extractions (debt,
   captive finance arms, oil reserves, foreign interim 6-Ks, KPIs,
   contingent liabilities). Every rule and number is in the method doc and
   the archive.
   Today (2026-12-07): valued 2,508; cheap 82, fair 894, expensive 795,
   too_hard 737, no_value 592. "expensive" = information only
   (`decision.actionable` = cheap only). Equity REITs get no "cheap" call
   until occupancy / refinancing data exist.
3. **Backtest + probabilities — done** (`backtest.py`; monthly 2010-2026
   with the same code as `analyze`, point in time; EODHD prices incl.
   delisted; 5,073 companies). Latest control (v4.3, 2012-2024, beat the
   month's median stock 12 / 24 m): cheap 57.0% / 58.8%, cheap grade A
   59.8% / 62.5%, banks cheap 69%, insurers 73%, expensive 51.1% (no edge,
   so no short calls), too_hard 48.1%; issuance + asset-growth warning
   45.8% / 43.7%. Probabilities in valuation_latest (`p_beat_median_*`,
   `p_call_right_*`). Old runs kept as `bt_valuations_v*`.
   APPROVED, NOT BUILT: valuation score = probability the price reaches
   our fair value (within 12 / 24 m; maybe also "closed half the gap").
4. **Technical** — after stage 5; user still thinking
   (`docs/stage4_plan_he.md`): horizons today .. 2 years, direction, range,
   probability, if-then scenarios; macro / earnings days widen the range;
   also indices and sector ETFs.
5. **Macro + news — BUILT 2026-12-07/08 (5a and 5b; information only). NEXT: the user asked to STOP AND ORGANIZE (HANDOFF.md 2a) before building more.**
   BUILT: `scanner/macro_board.py` (`python -m scanner macro-board`, after
   `macro-study`; both run in `daily` after analyze, with a calendar
   refresh of the last 40 days + next 45, `eodhd_extra.econ(start,
   merge=True)`). Tables: `macro_effects` (per series x asset: window =
   day / 2 / 3 / 5 days with the largest |t| in 2019-22; "clear" = |t| >= 2
   over 2019-26 and the same sign in 2023-26), `macro_board` (US releases
   7 days back .. 14 ahead: consensus, previous, actual, surprise in
   "usual surprises", importance high / medium / low, Hebrew note: before =
   scenario above / below consensus per sector; after = surprise x
   sensitivity + the market's actual move), `macro_scores` (per stock by
   its sector ETF, INFORMATION ONLY: event risk of the next 14 days, key
   event and its move if above consensus, expected effect of the last 5
   days' releases). Page `data/site/macro_he.html` (Hebrew, RTL): state
   of the economy, next 2 weeks, last week with surprises, sector
   exposure, honest notes. Page code: `scanner/macro_page.py` (redesigned twice on
   2026-12-07 at the user's request): (1) the next 2 weeks list with a one-line
   "what it is"; (2) per release a sector heat table of 3 scenarios: as consensus
   (priced: calm day), WORSE (bad news for the economy: more inflation / weaker
   jobs or activity; `HIGH_IS_WORSE`), BETTER, with the thresholds = consensus
   +/- one usual surprise; (3) last week with a worse / better badge; (4) state
   of the economy with the numbers behind each word, 5-year sparkline, the rule,
   and the textbook effect (info only). Blue up / red down, always arrow + words. Importance: high = |t| >= 3, or |t| >= 2.5 and
   day moves >= 1.3x normal, or the Fed decision; medium = |t| >= 2 or
   >= 1.3x. "ISM Non-Manufacturing" = "ISM Services" (EODHD renamed it in
   2023; merged). The CPI index-level series is skipped (same release).
   Limits: the board shows only what EODHD lists (no December 2026 FOMC
   in the calendar yet); market moves need fresh prices (`daily`);
   sensitivity is per sector, not per stock.
   5a decisions (user, 2026-12-07): US only first. Show (1) a board of
   upcoming US announcements with consensus and previous value, (2) the
   surprise (actual vs consensus) once released, (3) a macro page: next 2
   weeks, consensus, a short note each — before a release the SCENARIOS per
   sector (above / below consensus, from history), after it the actual
   surprise x measured sensitivity, (4) a macro score per stock —
   INFORMATION ONLY unless the backtest finds a real edge; "state of the
   economy" approved (horizon 3 months main, 1 and 6 shown). Reaction
   window per announcement type, longer than the day where it matters.
   STUDY DONE (`scanner/macro_study.py`, tables macro_event_study /
   macro_event_summary / macro_regime_study, report `docs/macro_study_he.md`):
   consensus is priced BEFORE the week of the release (no pre-move; in-line
   CPI days are calmer than normal, 0.77-0.81x); surprises are priced ON the
   release day and do not drift / reverse. Strong: CPI (2-y yield +4 bp per
   unit surprise; SPY -0.44% on CPI yoy; tech / discretionary down,
   staples / health / energy up), ISM manufacturing / services (2-y
   +2.7-2.9 bp; utilities / REITs down), payrolls (2-y +2.1 bp). Stocks'
   CPI reaction strong 2019-22, weak 2023-26; bonds stable. Fed decisions:
   no measurable surprise, but days move 1.2x (SPY) / 1.6x (2-y). State of
   the economy: 2 of 588 cells pass = chance -> no edge (info only).
   Data: `eodhd_econ_events` (9 countries, 2019 -> today + 45 days;
   `python -m scanner eodhd econ`; de-dup key includes `comparison` since
   2026-12-07), FRED, sector ETFs (`bt_benchmarks`, `prices_benchmarks`).
   No consensus before 2019 (no source).
   **5b news / hot sectors: PLAN APPROVED 2026-12-07; free part BUILT 2026-12-08 (user to review).** Steps: (1)
   daily collection; (2) weight per item; (3) hot theme = coverage this week
   far above the previous 3 months, in several sources; (4) theme -> sector
   -> stocks (EODHD tags / symbols, industry; Claude maps official documents,
   test on 50 first, paid only with OK); (5) score per stock within its
   sector; (6) backtest = control (no edge -> info only); (7) page "hot
   sectors and why" in the macro page style. Free parts first.
   Weights (user): official directive (President / DoD) = very strong; a
   SENIOR PERSON QUOTED on something critical (e.g. NVIDIA's CEO) = very
   strong -> the article must be UNDERSTOOD (Claude on pre-filtered
   articles, cost to be estimated and approved); contract = by size vs
   revenue; regular article = medium; unofficial remark = weak (simple for
   now, can be developed later).
   Code `scanner/news.py` (`python -m scanner news history|daily|fedreg|contracts`):
   EODHD news per universe stock from 2021 (one news request = ~5 API
   calls; max 10,000 per query -> busy periods split), monthly files
   data/clean/news/eodhd/YYYY-MM.parquet (first 400 chars of text);
   `news_fedreg` (presidential documents + significant rules from 2015,
   7,323 docs); `news_gov_contracts` (USAspending DoD awards >= $7.5M from
   2015; amount = obligated today, ~90-day delay -> history only).
   Sources checked: EODHD news usable from ~2021 (daily sentiment from
   2019), mostly Yahoo / Seeking Alpha articles. war.gov contract pages
   block automated reading (403; not bypassed). GDELT API answers 429
   (rate limit; raw 15-min files reachable, heavy) -> not used yet.
   `scanner/news_claude.py` (`python -m scanner news-claude test`, PAID):
   free prefilter (senior role / known name + speech verb or quote; ~13% of
   articles pass) -> Claude Haiku 5.5 Batch reads title + 400 chars ->
   senior_statement, speaker, official, importance 0-3, timing, affected
   tickers / sectors with direction. Test 2026-12-08 (user OK): 50 articles,
   $0.006 per run (two runs; v2 prompt excludes analysts / research-firm
   CEOs). Daily use (~$0.05/day, ~$1.5/month) APPROVED by the user
   2026-12-08 for when the system runs; NOT running now (no need yet).
   Hook it into `claude_daily` (its cost guard) when the news score is
   built. History (millions of articles) is NOT read by Claude (would
   cost hundreds of $): the backtest uses the free prefilter only.
   Network hosts added 2026-12-07/08 (user OK): federalregister, defense,
   war.gov, whitehouse, gdeltproject (api + data), api.usaspending.gov.
   BUILT 2026-12-08: `scanner/news_themes.py` (`python -m scanner news-themes
   build|study`, build runs in `daily` after `news daily` + fedreg of the last
   ~2 months) and page `scanner/news_page.py` -> `data/site/news_he.html`.
   Article weight: regular 1, senior-quote prefilter 2, split over the stocks
   it names (1/sqrt(n)); Federal Register doc 5 to the sectors of its keywords
   (`FR_MAP`, word-boundary regexes; routine "continuation of national
   emergency" / observance days skipped), spread over 14 days. Sector heat =
   log(share of this week's news weight / share in the 13 weeks before) +
   official docs only when above usual (never a minus). Themes = title words /
   word pairs at >= 2x their usual share, >= 8 stocks, >= 2 sites (EODHD tags
   NOT used: vocabulary changed late Nov 2026, fake surge). News score per
   stock = percentile within its sector of log(7-day weight / 13-week avg).
   Tables news_sector_heat, news_themes, news_scores, news_official_recent,
   news_study_sectors, news_study_stocks; data/raw/news/study.json.
   History: 2.58M articles 2021-2026 (all 3,122 symbols, ~0.8 GB).
   CONTROL (2021-04 .. 2026-11, weekly): top-3 hot sectors vs the rest
   1 w -0.05% (t -0.5), 4 w -0.38% (t -1.2); high vs low news score in the
   sector 4 w -0.09% (t -0.6); positive vs negative tone +0.27% (t 1.4).
   NO EDGE -> news score = INFORMATION ONLY (same as macro).
   DoD contracts (2026-12-08): `news.contracts` = USAspending NEW awards
   only (`date_type new_awards_only`; without it every award with any change
   in the month comes back, ~24k/month), 52,637 awards 2015-2026; `daily`
   refreshes the last 6 months weekly. `scanner/news_contracts.py`
   (`python -m scanner news-contracts match|study`): recipient -> listed
   company by `ALIASES` (subsidiaries, e.g. Electric Boat -> GD, Sikorsky ->
   LMT) or by name (one-word names exact only; listed on the award date),
   59% of dollars matched to 174 companies; size = amount / TTM revenue known
   then (fundamentals_pit + _bt). Table news_contracts_matched. CONTROL
   (2015-2026): award > 5% of revenue -> next day +0.46% vs SPY (t 1.9),
   5 days +0.63% (t 1.3), n 275; small awards +0.05% (t 3.7 but overlapping
   events of the big primes). Weak -> information only; the page shows the
   large awards of the last 5 months (delayed ~90 days, "background").
   Claude daily reading of senior quotes: BUILT and OFF
   (`python -m scanner news-claude on|off|daily`; state `news_claude.enabled`;
   runs in `daily` after the news step, inside the Claude budget guard; table
   news_claude_daily; news_themes weights importance 3 = 4, 2 = 2.5, a
   prefiltered article Claude rejects = 1). Switch on when the system runs
   every day (stage 8; user approved ~$0.05/day).
   Federal Register map improved: agency names, `FR_NOISE` phrases removed
   (illicit drugs, ATF...), energy / aviation words; ~45% of documents map to
   a sector; spot check ~85% right.
   Contracts in the NEWS (live, 2026-12-08): `news_contracts.from_news`
   finds award headlines in the EODHD news (agency + action + contract +
   $ amount; company by name / alias / ticker in the title; first article per
   ticker + amount in 10 days), 864 awards 2021-2026, 112 companies, table
   news_contract_news; news weight 1 + 20 x size (max 5). Runs in `daily`.
   CONTROL: award > 5% of revenue: +1.26% vs SPY over the publication days
   (t 3.7), but bought at the first close AFTER the article: +0.09% next day,
   -1.33% in 20 days (no edge) -> priced at once, information only.
   GDELT (2026-12-08): the API is rate-limited for our shared address, so
   `scanner/news_gdelt.py` (`python -m scanner news-gdelt`, in `daily`) reads
   the raw 15-minute GKG files (data.gdeltproject.org; ~880 English articles
   each): date, site, page title; ~13 weeks kept (data/clean/news/gdelt,
   ~0.45 GB, 9.6M headlines). `news_themes.gdelt_confirm`: theme confirmed =
   >= 2x its usual share of GDELT headlines on >= 20 sites; confirmed themes
   are listed first.
   STILL OPEN in 5b: (a) the official daily DoD contract list (war.gov) is
   blocked for automated reading (not bypassed; the news covers the large
   awards); (b) contract name matching misses private firms / unknown
   subsidiaries (manual ALIASES list); (c) GDELT history before the last 3
   months not collected (not needed: news has no edge).
6. **Combined score + "hot stocks" page** (new 2026-12-07).
7. **Website**: pages per criterion + combined page; value page (filters,
   "show analysis" with reasoning and "why this could be wrong"), macro
   and earnings calendars, sector ETF / index page (SPY, QQQ, DIA, IWM,
   XLK..., SMH, XBI, KRE), fundamental / technical match flag, risk
   management.
8. **Automation** (GitHub Actions, several runs a day; site on GitHub
   Pages) + Telegram alerts.
   Data freshness idea (user, 2026-12-07, not built): avoid pulling all the
   time. Proposed: (a) a LIGHT refresh (~1 min: FRED, live VIX, econ
   calendar, macro page) on a schedule timed to releases (08:30 / 10:00 ET
   on release days + after the close), the full `daily` once a day;
   (b) a "refresh now" button on the site that starts the light refresh
   (GitHub Actions workflow_dispatch; the public static site must not hold
   a token: simplest = link to the Actions "Run workflow" button, which
   needs the user's GitHub login, or a small Cloudflare Worker holding the
   secret). Decide at stage 8.
9. **Results tracking and paper trading** before real money.

## Open issues / known limitations (each: what it is -> what would fix it)
- 11 stale foreign filers -> see table row 5.
- 12 non-financial companies without D&A -> table row 7 (paid read).
- Honda / Stellantis: finance arm not separated (no split printed) ->
  too_hard; option: estimate from segment data.
- BEPC: negative equity and losses -> no value (correct).
- REIT "cheap" had no edge in the backtest -> no cheap call until
  occupancy / refinancing data (January budget, row 4).
- Insurance receivables not netted against accrued claims (PCG) and
  Chemours' long-term settlement part -> method decision, row 4.
- Backtest lacks past consensus, contingent liabilities, KPIs, captive
  data; uses today's thresholds; FRED data in the macro study is revised
  (small look-ahead).
- Claude cost tracking is an estimate (x2); actual cost only in logs.
- Model views, not data errors: GM / Toyota look cheap (high real FCF),
  oil majors, TSLA / AXON far below price, WU, ZIM.
- First Republic missing (FDIC filer, no SEC XBRL); 1,313 unmatched
  backtest codes closed as "not a usable US common stock".
- Risk: Yahoo may block GitHub Actions servers (test at stage 8; fallback
  EODHD).
- Daily snapshots in R2 large (see Environment).
- **CPI yoy: EODHD calendar vs FRED disagree in 2026** (EODHD ~0.3 lower every
  2026 month, e.g. Sep 3.7 vs 4.0 from CPIAUCNS; 2019-2025 identical; mom
  identical). Unknown which is right -> check against the BLS release text
  (bls.gov) and, if EODHD is wrong, recompute 2026 yoy surprises. The page
  shows both numbers with a warning.
- **Macro page freshness:** values are as fresh as the last run (FRED was
  6 days old on 2026-12-07 because `daily` had not run). Fixed: `macro-board`
  refreshes FRED first and takes VIX live from Yahoo; every card shows its
  date. FRED monthly data still lag by their release (e.g. CPI ~2 weeks).
