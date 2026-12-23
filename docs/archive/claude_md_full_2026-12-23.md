# Stock Scanner: project memory (current state only)

Read this first in every new session, then `docs/open_items_he.md` (THE
one summary: where we stand, what was decided, what is open), then
`docs/system_map_he.md` (the vision and structure: 5 pages, layered
filters, decisions, stages). This file holds what is TRUE TODAY: rules, decisions,
where the work stands, what comes next.
**Map of every page, command, table and document:** `docs/reference_he.md`.
**The rules in plain Hebrew, one page per score:** `docs/rules_valuation_he.md`,
`docs/rules_macro_he.md`, `docs/rules_news_he.md` — update them in the same
commit whenever a rule changes in the code.
**Full history** (every step, number and fix, with the reasons) is kept
word for word in `docs/archive/claude_md_full_2026-12-07.md` (stages 1-3)
`docs/archive/claude_md_full_2026-12-13.md` (adds the stage 5 build
log) and `docs/archive/claude_md_full_2026-12-16.md` (the value-page build of
2026-12-14..16, before this cleanup) — read them when you need the background of a module or a past decision.
**Structure (user 2026-12-14..16; Claude leads the build, every stage on the
user's OK):** 5 pages — 1 value / 2 technical / 3 macro / 4 news (recent only,
short-term effect) / 5 main page (combined: price, name, sector, expected
price per horizon; click opens the full analysis) — plus a CONTROL page
(prediction journal, tracking of the cheap calls). Page numbers differ from
stage numbers (technical = page 2 = stage 4). Layered filters: quant screen
-> Claude deep read -> timing -> combined score per horizon -> live tracking.
DESIGN RULE for every page (user 2026-12-17): at first sight everything is clear and MINIMAL; details open only on a click; the final design of all pages is done together at the end. Rewrite page by page. Value page CLOSED 2026-12-16 (only paid January items
left); macro page (3) closed 2026-12-17. CONTROL page = BUILT, NOT closed (no results before 2026-12-16 + 1 year; will cover pages 2 / 5; defined with the user after the main page). Page 2 waits for the user; page 4 (news) STARTED 2026-12-17 with a survey of news sources (`docs/news_sources_he.md`). Ideas for the final weighting: `docs/main_page_ideas_he.md`. Old
plan / walkthrough / page logic / map: `docs/archive/` (2026-12-07..15).
**Control checklist** (every judgment call to verify in the control step):
`docs/control_checklist.md` — add to it whenever such a choice is made.

## !!! Valuation method ("the Torah") — read before touching valuation code !!!
`docs/valuation_method.md` (v5.2, 2026-12-16) is the system's valuation
method: Buffett / Munger principles, 10 steps with exact formulas and
decision rules, sector models, data, gaps, build order, controls. **The
system's valuation must follow its rules.** Any change to the method:
update the document, get the user's approval, then change the code.
Source weights (user): Buffett's / Munger's own writings decide; other
material counts less. APPROVED by the user (v3.0 2026-12-02 ... v4.4
2026-12-13: capitalized software in capex, consensus growth from the TTM to next year; v4.5 2026-12-14: bad scenario keeps base maintenance, no double count; v5.0 2026-12-15: NEUTRAL value (margin of safety only in the cheap call), long growth up to min(rf, 4%) in all models, non-cyclical margin above normal -> halfway, blend DCF / EPV / peers by company type (`valuation.blend`, `BLEND_WEIGHTS`), listed investees at quoted market value after tax (`listed_investments.py`), value >= 2x price -> certainty -10, per-share values + Hebrew reasons / risks (`decision.explain`); v5.1 2026-12-15: declining business (life stage 5) cheap only with grade A at <= 65% of value, `DECLINE_CHEAP`; v5.2 2026-12-16 (user: "valuing on an outdated report is an error"): no call when the next report is overdue, `freshness.py`; the scope-change / spin-off guard approved as a rule the same day).

## פתוח לעתיד הקרוב (עודכן 16 בדצמבר 2026). בכל שיחה חדשה: לבדוק את התאריכים ולהזכיר למשתמש
| # | מה | מתי לטפל | תזכורת |
|---|---|---|---|
| 1 | **לבטל את מנוי EODHD Fundamentals** (כ-60 דולר, הנתונים כבר הורדו). שימו לב: לוח האירועים הכלכליים (קונצנזוס לעמוד המאקרו) נמצא רק בתוכנית הזאת (נבדק באתר EODHD ב-15 בדצמבר); אחרי הביטול הוא מפסיק להתעדכן. החלטת המשתמש (15 בדצמבר): לא מוותרים על הלוח. 16 בדצמבר: נבנה `econ_calendar.py` (Nasdaq עם צפי מ-2019 + Forex Factory + Yahoo; טבלה `econ_events`, שהמחקר והלוח קוראים ממנה; צפי זהה ל-EODHD ב-85%, בהודעות החשובות 77-100%). 17 בדצמבר: מפתח FRED עובד, התאריכים הרשמיים + לוח הפד + תאריכים משוערים מחוברים (`econ_schedule.py`), כך שיש חודשיים קדימה. אחרי הביטול: להסיר את שלב `macro-econ` (EODHD) מ-`daily`. הדוחות לחברות זרות והבקרה עברו ל-Yahoo (15 בדצמבר), כך שאחרי הביטול רק הלוח הכלכלי חסר | עד 2 בינואר 2027 | להזכיר למשתמש מ-28 בדצמבר 2026, בכל שיחה, עד שהוא מאשר שביטל |
| 2 | **גודל הגיבוי ב-R2: 9.50 GB ב-23 בדצמבר (היה 7.29 ב-20 בדצמבר), קרוב ל-10 GB החינמיים.** לבדוק אחרי כל גיבוי | 15 בינואר 2027 | `python -m scanner pull usage`; אם מעל 10 GB: לשמור 5 ימים |
| 3 | **עמוד 3 (מאקרו): נבנה 17 בדצמבר** לפי ההגדרה בראש `docs/rules_macro_he.md` (לוח חודשי + כל התוספות); המשתמש: "נראה טוב", העיצוב הסופי עם כל העמודים. **עמוד 2, טכני (שלב 4): ממתין.** המשתמש יגדיר אותו בדיוק. רעיונות ב-`docs/stage4_plan_he.md`; **מחקר והצעה ראשונית (16 בדצמבר): `docs/technical_research_he.md`** (טווחים מוצעים: שבוע, חודש, 3, 6 חודשים, שנה; טווח סביר + נטייה, הכול נבדק על העבר). טווחים אושרו; ניתוח מהמספרים בלבד (בלי תמונות). המשתמש עובר על גרפים בעצמו ואז חוזרים לעמוד. המשתמש (16 בדצמבר): לא לשאול על מעבר לעמוד הבא עד שהכול לפניו סגור | עמוד השווי נסגר ב-16 בדצמבר | לחכות להגדרה של המשתמש |
| 4 | **תקציב Claude של ינואר (כ-7.5 עד 11 דולר):** (א) החלטה 7: החזרי ביטוח מול תביעות (PG&E) והחלק לטווח ארוך בהסדר של Chemours, כ-4 דולר; (ב) היסטוריית מדדי פעילות (תפוסה, צבר, NRR) לתנאי 4 של החפיר ול-REIT, כ-3.5 עד 7 דולר, קודם בדיקה על 30 חברות; (ג) מחזור חוב בריבית של היום ל-REIT, ואז בדיקה היסטורית אם להחזיר להן "זולה" (תפוסה + מחזור חוב כתובים בדוחות כטקסט: הדרך היחידה היא קריאה ב-Claude); (ד) Centerra (CGAU): הדוחות השנתיים 2024-2025 בלי XBRL, קריאה ב-Claude, כ-0.02 דולר; (ה) Copel (ELPC): ניסיון חוזר על דוח הרבעון (תשובה לא תקינה ב-7 בדצמבר) | מ-1 בינואר 2027 (התקציב מתחדש) | בשיחה הראשונה בינואר, לקבל אישור לכל הוצאה |
| 5 | **11 חברות זרות עם דוחות ישנים.** WSE, AZUL, EMBJ: אין דוח ביניים בדוחות 6-K מאז הדוח השנתי. HUBG: הגישה באיחור את הדוח הרבעוני (NT 10-Q), סימן אזהרה אמיתי. TJGC: צו עצירה של ה-SEC. CSHR, IVA, NFGC, SLGL, LKFT: נדחו בבדיקות, ובצדק. ELPC: ראו שורה 4 | הריצה היומית בודקת לבד כל 6-K חדש. לבדוק שוב באמצע ינואר 2027 | 15 בינואר 2027 |
| 6 | **מודעות למה שקורה בעולם** (המשתמש, 16 בדצמבר). **17 בדצמבר: לפני שכתוב עמוד 4 לדבר יחד על סיווג החדשות והמשקל שלהן** (המשתמש: משקל כן, אבל קטן אם בכלל; סוג / תוכן / שמועות עוד לא נבדקו על העבר; `docs/open_items_he.md` "החלטות לזכור"). מקורות נוספים לעמוד החדשות, רשימה ב-`docs/system_map_he.md` סעיף "לדעת מה קורה בעולם", כולל "הערה לאחר כך: שמועות" (לתפוס שמועה לפני החדשות ולהעריך כמה היא מבוססת). כל מקור חדש = אישור רשת מהמשתמש | בשכתוב עמוד 4 | - |
| 6א | **Claude בתשלום לא רץ משיחות בענן** (נמצא 20 בדצמבר: המפתח שייך לחשבון ה-Console, ארגון אחר, והשיחה חוסמת אותו). כל ההרצות בתשלום (סיווג האמירות, קריאת חדשות, משימות ינואר) ירוצו מהמחשב של המשתמש או ב-GitHub Actions; החלטת המשתמש: לדחות לשלב 8. **המפתח `stocks-scanner` פג ב-30 בדצמבר 2026**: ליצור מפתח חדש לפני הרצה בתשלום | שלב 8; לגבי שורה 4: לפני ההרצות של ינואר | להזכיר בשורה 4 בינואר |
| 7 | **פחת חסר ב-12 חברות לא פיננסיות** (NWPX, INVA, AGI, FENC, OBE, LKFT, PMT, AUGO, SITE, MTA, IVA, MRP): אין שום תג, גם לא פרטי. אפשר לקרוא מהטקסט עם Claude (כ-0.05 דולר) | ינואר 2027, עם התקציב | עם שורה 4 |
| 8 | **שלבים 6-9:** 6 עמוד ראשי ושקלול; 7 אתר; 8 אוטומציה (GitHub Actions), טלגרם, הגנה על ענפי הקוד, בדיקה אם Yahoo חוסם שרתים של GitHub; 9 מסחר על הנייר. מפה: `docs/system_map_he.md` | אחרי שלבים 4-5, כל אחד רק באישור | לשאול בסוף כל שלב |
| 9 | **מגבלות ידועות (לא תקלות):** מאז גרסה 5.0 השווי ניטרלי (חציון שווי / מחיר 70%, השוק במדד באפט 255%); "יקרה" היא מידע בלבד; בבדיקה ההיסטורית אין קונצנזוס עבר ואין התחייבויות תלויות; Stellantis בלי שווי (הפסדים); First Republic חסרה; אין סוג נכס ל-REIT | לבחון בשלב הבקרה (`docs/control_checklist.md`) | - |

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
- **One summary only (2026-12-03; one file since 2026-12-13):** the summary
  of "what was done / what is left" lives ONLY in `docs/open_items_he.md`
  (Hebrew); each new one REPLACES the old. `HANDOFF.md` holds only how to
  start + pointers, no summary.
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
  conversation: write it then in docs/open_items_he.md (HANDOFF.md only if the start steps change).

## Starting a new session — do this first
0. Read this file, `docs/open_items_he.md`, `docs/system_map_he.md`; check the dates in
   "פתוח לעתיד הקרוב" and remind the user.
1. `git fetch origin stage-1-data-collection && git checkout stage-1-data-collection && git pull`
2. `pip install -r requirements.txt`
3. `python -m scanner status`. No data -> `python -m scanner pull` (latest
   snapshot from R2, ~5 GB, ~1.5 min). Only if that fails, rebuild:
   `setsid nohup python -m scanner all > rebuild.log 2>&1 &` (~3.5 h, free;
   it restores the paid Claude results from `snapshots/claude/` first, so do
   NOT re-run `extract-debt`, `captive`, `oil`, `interim`, `kpi`,
   `contingent` — they cost money). If it stops in Yahoo:
   `setsid nohup python -m scanner yahoo > y.log 2>&1 &` (resumes), then
   `fundamentals` and `analyze`.
4. `python -m pytest -q` (166 pass), `python -m scanner analyze`.
5. After any data change: `python -m scanner push`. After any paid Claude
   run: `python -m scanner snapshot`, commit and push `snapshots/`.
- Long jobs must run detached (`setsid nohup ... &`): background commands
  are killed after 2 hours.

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
  | EODHD Fundamentals | bought 2026-12-02, everything downloaded; **cancel by 2027-01-02** | ~$60 once |
  | Claude API (Haiku 5.5, Batch) | cap $10/month, alert at $5; ~$2 left for December | small |
  | Cloudflare R2 | free plan | $0 expected |
- Claude extraction rule: test on ~50 filings and check accuracy before a
  full run; every paid run needs the user's OK.
- Alerts via Telegram (stage 8). TradingView (user has it) may send alerts.
- The backtest is CONTROL only: it never tunes the valuation formula (user). It DOES feed the probabilities / combined score (calibrated, tested out of sample; user 2026-12-15).

## Environment and accounts
- Cloud environment `stock-scanner`; network allows the data hosts (SEC,
  Yahoo, FRED, EODHD, FDIC, Cloudflare API, Berkshire / article sites).
- Environment variables (set by the user; never print them):
  `SEC_USER_AGENT`, `SCANNER_ANTHROPIC_API_KEY` (the name
  `ANTHROPIC_API_KEY` is reserved by the session; pass it explicitly:
  `anthropic.Anthropic(api_key=os.environ["SCANNER_ANTHROPIC_API_KEY"])`),
  `SCANNER_FRED_API_KEY` (added by the user 2026-12-17, free FRED API key,
  query parameter `api_key`, masked in logs by `econ_schedule._mask`;
  official release dates for the macro calendar; WORKS, checked 2026-12-17),
  `SCANNER_EODHD_API_KEY` (EODHD accepts it ONLY as the `api_token` query
  parameter, so proxy secrets cannot be used; `scanner/sources/eodhd.py`
  masks it in every error — never log a URL with it; limiter 800 calls/min,
  100,000 calls/day).
- Data in `data/` (git-ignored, ~6 GB on disk, ~4.3 GB in a snapshot),
  lost when the machine is reclaimed -> permanent home in R2:
  - Private Cloudflare R2 bucket `stock-scanner-data` (user's account,
    free tier = 10 GB-month storage, 1M write / 10M read requests a month,
    no egress fee; above: ~$0.015 per GB-month). `scanner/cloud.py`: `push`
    uploads changed files (content-addressed `objects/<sha256>`, > 90 MB in
    parts), manifests per snapshot + `latest.json`; dirs with >= 200 files
    as "generation" tar.gz archives (since 2026-12-13: only new / changed
    files go into a new archive, members listed in the manifest; an archive
    < 70% current is repacked; pull extracts oldest first; the old single
    `_packed.tar.gz` is still read); keeps the LAST snapshot of each of the
    last 7 days (>= 3 snapshots; was every push until 2026-12-13); one
    `history/valuation/<date>.parquet` per day forever; `archive/<path>` =
    files taken out of data/ for good, never pruned (`python -m scanner
    archive put|list|get`; holds the old backtest runs `bt_valuations_v1,
    prev, v34d, v40a/b, v41a/b, v42a/b, v44`). `pull` / `pull list` / `pull usage` / `pull <manifest>`.
  - Token `stock-scanner-admin` (Admin Read & Write, R2) is a network
    secret for api.cloudflare.com on the environment (proxy adds it; this
    is what cloud.py uses; for GitHub Actions set it as repository secret
    `CLOUDFLARE_API_TOKEN`). Token `stock-scanner` (S3 keys, bucket only)
    is kept by the user, not stored by us. Account ID is not secret
    (read from the API or `SCANNER_R2_ACCOUNT_ID`).
  - Storage (2026-12-13): 15.7 GB stored before the fix (39 snapshots of
    7 days, every push kept) -> above the free 10 GB (~$0.09/month). Still
    rewritten whole every day: `prices_daily` (~370 MB), `sec_filings` /
    `sec_facts` (~240 MB), fundamentals (~90 MB), the GDELT / news file of
    the current month. `prices_daily` is stored one file per year since
    2026-12-13 (`store.SPLIT_BY_YEAR`; `data/clean/prices_daily/<year>.parquet`,
    reads back identical). After all fixes: 8.2 GB (2026-12-13).
- GitHub repo `ginoido/stock-scanner` is PUBLIC (user agreed: unlimited
  free Actions minutes; keys only in encrypted secrets); 2FA on. Stage 8
  TODO: branch protection, "require approval for fork PR workflows", never
  use `pull_request_target`.

## How the system runs (main commands)
Every command, page and table: `docs/reference_he.md`. The core:
```
python -m scanner all            # full collection + fundamentals + analyze (~3.5 h, monthly)
python -m scanner daily [nopush] # incremental update (~40 min; ~2 h when the weekly sources are due), then push; run detached
python -m scanner analyze        # re-run valuation, decisions, probabilities
python -m scanner status | pull | push | snapshot | restore
python -m scanner extract-debt|captive|oil|interim|kpi|contingent|claude-daily|news-claude ...   # PAID (Claude)
python -m pytest -q
```
- `daily` (`scanner/daily.py`): slow sources when due (`INTERVALS`:
  universe / insider / 13F / FDIC / trials / custom-da / lease-rpages / listed-investments
  weekly, short interest 3 days, macro daily; times in `data/state.json`);
  prices = last month merged (`merge_prices`: split -> full re-download,
  dividend -> rescale, new ticker -> full history); universe prices
  refreshed (`refresh_universe_prices`); SEC only for companies in the
  EDGAR daily index since the last run; XBRL instances only for new
  filings; Yahoo 1/5 of the list per weekday + earnings window + new
  names; paid Claude steps on new filings (`claude_daily.py`, guard: day
  $0.50 / month $4.00 estimated x2); then fundamentals, analyze,
  check-eodhd (standing control), macro
  (econ calendar, macro-study, macro-board), news (news, news-claude if on,
  fedreg, contracts weekly, gdelt, contract news, news-themes), push. The
  full `all` should still run about monthly.
- Operational notes: `interim.build()` must get ALL run names
  (`["interim"] + state claude.interim_runs`); the CLI `interim build`
  does this since 2026-12-13. `mark_done` keeps a step's stored keys (it
  used to wipe the Claude state: budget spend, runs). Re-run `equity-income` when annual reports change.
- Do not ask about moving to the next page until everything before it is
  closed (user, 2026-12-16).
- Talk to the user in PAGE numbers (1 value, 2 technical, 3 macro, 4 news,
  5 main, + control), not stage numbers (user found them confusing).

## Stages and status (renumbered 2026-12-07)
1. **Data collection — done.** SEC companyfacts + XBRL instances (latest
   filings, foreign filers), Yahoo, FRED, FINRA short interest, Damodaran,
   FDIC, trials, insider / 13F, FX (FRED + Yahoo for 25 more currencies).
2. **Fundamentals and valuation v5.0 — done** (deep read by Claude, principle 5, not built: paid, January). Point-in-time statements
   (`fundamentals.py`), metrics (`metrics.py`), owner earnings / DCF /
   bridge (`owner.py`, `valuation.py`, `analysis.py`), quality
   (`quality.py`), decision + certainty grade (`decision.py`), checks
   (`checks.py`), selection rules v4.0 (`selection.py`), sector models v4.1
   (`sector_models.py`: regulated utilities, REITs, lenders with FDIC
   capital and bank moat, insurers, BDCs), Claude extractions (debt,
   captive finance arms, oil reserves, foreign interim 6-Ks, KPIs,
   contingent liabilities). Every rule and number is in the method doc and
   the archive.
   CONTROL PASS 2026-12-13 (`docs/control_checklist.md` item 39): inputs
   vs EODHD for 2,692 companies; fixed SEC tagging errors (10-Q copies,
   quarter = full year: FIX, HRB, NI...), BXP instance member, interim
   signs / leases (Shell), Claude state wipe, Honda split. Backtest after
   the fixes + v4.4 (run 2026-12-13): cheap 57.8% / 60.1%, A 60.4% /
   63.2%, banks 70.5%. v4.4 consensus growth = TTM (rebuilt from Yahoo's
   own numbers) -> next year's estimate, over 2 - f years
   (`analysis.add_consensus`; measuring from the last completed year
   counted this year twice: fixed the same day).
   YAHOO STATEMENTS 2026-12-15 (`yahoo_statements.py`; replaces EODHD
   Fundamentals after the cancel): `yahoo-statements` (table
   `yahoo_statements`, ~5 quarters + 4 years, in `daily` for the Yahoo-due
   tickers + every stale foreign filer), `yahoo-interim` (newest periods of
   stale foreign filers -> `sec_facts_yahoo`, warning
   `statements_from_yahoo`), `check-yahoo` (the standing check vs Yahoo).
   STANDING EODHD CHECK 2026-12-14 (`eodhd_check.py`, `check-eodhd`, in
   `daily` and `all`; item 40): same CIK / period / currency since 2019;
   alerts when an item's share within 5% falls > 1 point or a "cheap"
   stock is off; reviewed gaps in `config/eodhd_check_accepted.csv`. Its
   first run fixed: redeemable-minority profit (HG), lessors' revenue
   (CPT; `fundamentals.SECONDARY_ONLY`), facts for periods ending after
   their filing (CLSK, LEGH, BCML).
   Today (2026-12-16, v5.2 + full control): valued 2,500 of 3,078; cheap 122,
   fair 1,153, expensive 545, too_hard 680, no_value 578 (v4.5: 116 / 964 / 704;
   median value / price 0.60 -> 0.70). "expensive" = information only
   (`decision.actionable` = cheap only). Equity REITs get no "cheap" call
   until occupancy / refinancing data exist.
3. **Backtest + probabilities — done** (`backtest.py`; monthly 2010-2026
   with the same code as `analyze`, point in time; EODHD prices incl.
   delisted; 5,073 companies). Control v5.0 (2026-12-15): cheap 56.6% / 58.1%, A 59.0% / 61.6%, value more accurate (see method doc v5.0). Previous control (v4.4, 2026-12-13, 2012-2024,
   beat the month's median stock 12 / 24 m): cheap 57.8% / 60.1%, cheap
   grade A 60.4% / 63.2%, banks cheap 70.5%, insurers 73.2%, expensive
   51.7% (no edge, so no short calls), too_hard 48.5%; (v4.3:) issuance + asset-growth warning
   45.8% / 43.7%. Probabilities in valuation_latest (`p_beat_median_*`,
   `p_call_right_*`). Old runs `bt_valuations_v*` in the R2 archive.
   **ANALOGS BUILT 2026-12-15** (`analogs.py`, user: similar past
   situations, what happened and why; checklist item 43): 150 nearest past
   cases (gap x2, certainty, valuation, financial state, growth, moat,
   size, beta; same sector; <= 2 per company) -> `analog_p_reach_6/12/24m`,
   `analog_months_median`, `analog_why_*` (market, earnings, raise,
   buyback, contract, acquired, deal, fda, company_news, rerating), `analog_main_reason`,
   `analog_examples`; final chance `p_reach_final_12m / 24m` = average of
   the reach model and the analogs (best out of sample 2019-2024, most for
   big gaps). Cases table `bt_analog_cases` (rebuild after every backtest:
   `analogs build`). Reasons among all cases that reached the value:
   market / sector 47%, re-rating only 29% (39% before the events),
   earnings 21%, important 8-K news 20%, buyback 8%, deal 7%.
   COMPANY EVENTS 2026-12-16 (`events.py`, `python -m scanner events
   [all|bt|fda|build|update]`, weekly in `daily`; user: the missing news is
   missing data, fill it): SEC 8-K items 2009-06+ (`sec_filings` + the
   backtest's delisted companies in `sec_8k_bt`, 590k filings / 4,220
   companies, free; SEC returns 429 above ~6 parallel requests: 2 workers)
   + FDA approvals (api.fda.gov, host added with the user's OK; NDA / BLA
   original + efficacy supplements, matched by sponsor name + `FDA_ALIASES`;
   2,761 of 6,088 matched to 136 companies). Table `company_events`
   (774k events): kind, `abn_2d` (2-day move vs SPY), `usual_2d`, `strong`
   (+5% and >= 3x usual). An event is a REASON in the analogs only when its
   jump covers >= 1/3 of the needed rise (`EVENT_SHARE`; any strong jump was
   close to noise: 32% of reached vs 25% of not reached). Text never read.
   CATALYST TEST 2026-12-16: a strong event in the 90 days before did NOT
   improve the out-of-sample chance (2019-21 +13 points, mostly 2020;
   2022-24 0; big gaps +2-4 points) -> not in the chance, information only;
   re-test in the main page with recent news.
   VALUE PAGE BUILT 2026-12-16 (`value_page.py`, `python -m scanner
   value-page`, in `daily` after the checks): `data/site/value_he.html`
   (~3 MB, data embedded as JSON): counts, filters, sortable table, a click
   opens the full analysis; Hebrew labels for decisions, review reasons,
   warnings, sector models (`decision.MODEL_HE`). The design of all pages is redone together at the end (user).
   ONE TARGET 2026-12-16: the chance, time, analogs and the page gap now use
   the WEIGHTED value (`backtest.value_gap`, the value of the cheap call);
   they had used the base value (814 stocks > 5% apart). Today's cheap:
   median 17% (12 m) / 30% (24 m), ~10 months.
   FULL CONTROL 2026-12-16 (checklist item 46): cheap inputs vs Yahoo +
   the new rules. Fixed: charge scale errors (> 10x a longer same-start
   period or its own total -> both dropped: NSIT, FINV), always-positive
   flows (capex, charges) as absolute values + negative derived quarter /
   TTM dropped (SAH, MIDD, 13 negative capex), insurers under SIC 6411
   (`INS_CARRIER_SHARE`: EQH, ACT), freshness via Yahoo's newer period
   (> 60 days -> missing_ours: WSE). Cheap 126 -> 122. Backtest rebuilt
   with the fixes (same day): cheap 56.3 / 57.3, A 59.1 / 61.7 (before
   56.4 / 57.2, 59.0 / 61.5), 77 picks a month (83); reach AUC 0.821 /
   0.789; today's cheap 16% / 30%, ~10 months.
   CONTROL PAGE + PREDICTION JOURNAL 2026-12-16 (user; `journal.py`,
   `python -m scanner journal`, in `daily` / `all`, checklist item 47):
   page `data/site/control_he.html`; table `journal` = every valued stock
   every day (decision, grade, price, value per share, chance, months,
   method version), never rewritten; `journal_followed` = return, SPY,
   beat median, reached the value and when. Starts 2026-12-16 (older R2
   daily valuations used older methods). Chance check from 2027-12-16.
   The page is a plain list of the cheap calls, highest 12-month chance first;
   a click opens the details (user: simple at first sight).
   IDEAS TESTED ON THE PAST 2026-12-16 (checklist item 48): insider buys
   (>= $50k / 90 d) +4..6 points beat-median for ALL stocks in both periods,
   inconsistent among cheap; earnings beats +2..5 for all, reverse among cheap
   in 2019-24; neither improves reaching the value; analyst revisions have no
   history. -> not in the chance; recorded daily in `journal_signals` and shown
   as information on the control page; candidates for the main page.
   DEEP READ (explained to the user 2026-12-16): Claude reads the TEXT of
   filings: once the latest report of each company (cheap first), then
   every new report the day it comes out; not past reports (cost).
   USER 2026-12-16: this chance is only a FIRST estimate from the value
   page; the more exact chance comes in the main page, weighted with the
   technical analysis and the recent news.
   **Valuation score BUILT 2026-12-13** (`python -m scanner backtest reach`;
   `backtest.reach_targets` + `calibrate_reach`): for stocks below our value,
   `p_reach_value_12m / 24m` = chance the price reaches the fair value,
   `p_half_gap_12m / 24m` = closes half the gap (highest weekly close,
   split-adjusted, 3-week median vs glitches; same model + isotonic as the
   other probabilities; reports `data/raw/backtest/report_reach|half_*.json`).
   Out of sample (2019+): calibrated (quintiles match), AUC 0.84 / 0.81, but
   mostly from the gap size (small gaps are easy). Base rates: reached 33% in
   12 m, 45% in 24 m; "cheap" (big gap) A 15% / 29%, half the gap 35% / 52%.
   Control: below-value stocks reach the target more often than above-value
   stocks rise by the same % (gap 30-50%: 27% vs 21% in 12 m; 45% vs 38% in
   24 m) -> the value pulls a little. NaN when price >= value. (Today's numbers: see FULL CONTROL above.)
4. **Technical** (page 2) — the user will define the page exactly
   (`docs/stage4_plan_he.md`): horizons today .. 2 years, direction, range,
   probability, if-then scenarios; macro / earnings days widen the range;
   also indices and sector ETFs.
5. **Macro + news — BUILT 2026-12-07/08 (5a, 5b). INFORMATION ONLY: the
   controls found no edge anywhere.** Rules in plain Hebrew:
   `docs/rules_macro_he.md`, `docs/rules_news_he.md` (keep them in step
   with the code). Full build log: `docs/archive/claude_md_full_2026-12-13.md`.
   - **5a macro** (`macro_study.py` -> `macro_board.py` -> `macro_page.py`,
     page `data/site/macro_he.html`; both run in `daily` after analyze, with
     an econ-calendar refresh of the last 40 days + next 45). Study
     (`docs/macro_study_he.md`): consensus is priced before the release
     week; surprises are priced on the day (no drift). Strong: CPI, ISM,
     payrolls; Fed days move more but have no measurable surprise; "state
     of the economy" has no edge. Tables `macro_effects` (per series x asset,
     best window day..5 days, "clear" = |t| >= 2 and same sign 2023-26),
     `macro_board` (US releases -7..+14 days), `macro_scores` (per stock by
     sector ETF). Importance: high = |t| >= 3, or |t| >= 2.5 with day moves
     >= 1.3x, or the Fed; medium = |t| >= 2 or >= 1.3x. Scenarios = consensus
     +/- one usual surprise; "worse" = more inflation / weaker jobs or
     activity (`HIGH_IS_WORSE`). FRED refreshed and VIX live on every build;
     every card shows its date. US only; consensus only from 2019 (EODHD);
     the board shows the combined calendar (see PAGE 3 REBUILT). User decisions 2026-12-07: US
     first, scenarios per sector, state of the economy (3 m main, 1 / 6 shown).
   - **5b news** (`news.py` collect, `news_themes.py` weights / heat /
     themes / score, `news_contracts.py`, `news_gdelt.py`, `news_claude.py`,
     page `news_page.py` -> `data/site/news_he.html`; all in `daily`, DoD
     contracts weekly). Sources: EODHD news 2021+ (2.58M articles, monthly
     files `data/clean/news/eodhd/`), Federal Register 2015+ (`news_fedreg`),
     USAspending DoD new awards 2015+ (`news_gov_contracts`, ~90 days late,
     `news_contracts_matched` by name / `ALIASES`), contract headlines in
     the news (`news_contract_news`, live), GDELT raw 15-min GKG files (~13
     weeks, `data/clean/news/gdelt`; the API is rate-limited for us).
     Weights (user): regular 1 split 1/sqrt(n stocks); senior-quote
     prefilter 2 (Claude importance 3 = 4, 2 = 2.5, rejected = 1); contract
     in the news 1 + 20 x amount/revenue (max 5); Federal Register doc 5 to
     the sectors of `FR_MAP` keywords over 14 days (`FR_NOISE` / `FR_SKIP`
     filtered; ~85% right). Hot sector = log(share of 7-day weight / share
     in the 13 weeks before) + official docs only when above usual. Theme =
     title word / pair >= 2x usual share, >= 8 stocks, >= 2 sites (EODHD tags
     not used: vocabulary changed Nov 2026); "confirmed" = GDELT >= 2x on >= 20
     sites. Theme filters (2026-12-13): a longer stop-word list, and a theme
     that is just one company's name with that company as its top stock is
     dropped (company story, `_company_names`). News score = percentile within the sector of log(7-day weight /
     13-week avg). Controls 2021-2026: hot sectors, news score, tone, big
     contracts after publication: no edge.
   - **Claude news reading: BUILT and OFF** (`news-claude on|off`; state
     `news_claude.enabled`; inside the `claude_daily` budget guard). Test
     2026-12-08: 50 articles $0.006. Daily ~$0.05 APPROVED for when the
     system runs every day (stage 8). History is never read by Claude.
   - Network hosts added (user OK): federalregister, defense, war.gov,
     whitehouse, gdeltproject (api + data), api.usaspending.gov,
     www.federalreserve.gov (2026-12-17, FOMC meeting dates); news.google.com,
     feeds.content.dowjones.io (MarketWatch), www.cnbc.com, truthsocial.com,
     www.commerce.gov (2026-12-17, statements of influential people; the last
     three block servers with 403, use Google News instead);
     2026-12-18: www.govinfo.gov, home.treasury.gov, www.energy.gov, ustr.gov,
     trumpstruth.org + www.trumpstruth.org (Truth Social archive RSS), www.utilitydive.com,
     www.datacenterdynamics.com, breakingdefense.com, www.defensenews.com,
     www.fiercebiotech.com (blocks servers), www.google.com (YouTube captions work since).
     Sources for the 3 gaps: `docs/news_sources_he.md` section "השלמה".
   - **PAGE 3 REBUILT 2026-12-17** (user definition at the top of
     `docs/rules_macro_he.md`; checklist item 50): `econ_schedule.py` adds
     to `econ_events` the FRED official dates (only to the end of the
     current year in FRED; series -> release learned, `config/econ_fred_map.csv`),
     FOMC dates (`config/fomc_dates.csv`, `econ fomc`), and PROJECTED dates
     (per series the best of 4 rules over its last 18 releases; hit rate in
     `date_hit`: ISM 92%, payrolls 74%, CPI ~55%, PCE ~30%). `macro_board`
     now covers this month + next, also rows without consensus
     (`date_source`). `macro_page.render_page`: week strip, monthly
     calendar (Israel time, Sunday-first), NYSE holidays / early closes /
     opex (`econ_schedule.market_holidays|early_closes|opex_days`, standing
     rules), earnings of the 20 largest (Yahoo), pop-up per release, sector
     sensitivity of the month, last week, economy cards.
     + (same day, checklist item 51) `econ_others.py`: Fed speeches /
     testimony / minutes / Beige Book (Fed calendar JSON, table
     `econ_fed_calendar`, `econ fed`) and Nasdaq regional speeches +
     coupon auctions (projected beyond ~2 weeks); importance measured:
     chair speech / testimony = medium (2y x1.5-1.7), the rest low.
     Consensus exists only in the week before a release (Forex Factory's
     week file from Sunday + Nasdaq a few days before); `cons_share` marks
     series that almost never have one in the free sources; claims 4-week
     average consensus computed. Weekly consensus needs a Sunday / Monday
     refresh (stage 8 schedule).
   - **SEC FILING THEMES 2026-12-17** (page 4 rewrite, first step; `sec_themes.py`,
     `sec-themes fetch|build|test`, checklist item 52): SEC full-text search,
     117 themes (`config/sec_themes.csv`), monthly companies per theme 2015+,
     rising = 3-month writers >= 2x a year before and >= 10. Detection works
     (liquid cooling 2022-01, generative AI 2023-02, GLP-1 2023-11); writers of a
     rising theme do NOT beat the median (51 / 52% vs 49 / 50%, per theme 47-48%;
     same without hindsight themes, press releases only, first-time writers)
     -> information only. The theme's INDUSTRY (top-lift SIC codes of the
     writers, point in time; `test-industry`) does not beat it either (episode
     starts 51.8 / 51.3%, not rising 51.0 / 52.3%). Not yet in `daily` / the page.
   - **STATEMENTS BY INFLUENTIAL PEOPLE 2026-12-17** (the user's actual request for
     page 4; `news_speakers.py`, `news-speakers extract|test`, checklist item 53):
     22 speakers in EODHD titles 2021-2026 -> no continuation after day 0 (49-50%
     same direction), Pentagon a weak hint (+0.8% days 1-5, t < 2); cheap / fair
     peers of the discussed industry beat the median LESS than all cheap / fair
     (51-54% vs 56-57%). Daily sources checked (`docs/news_sources_he.md`).
   - **STATEMENTS FROM THE SOURCE 2026-12-20** (user: speeches / posts of influential
     people, does the sector keep moving; `statements_history.py`, `statements ...`,
     checklist item 54): Trump Truth Social 2022+ (37,629 posts) + presidential
     documents 2009+ (17,931), sector by keywords -> sector ETF: NO continuation
     (posts 50 / 45 / 53% same direction, documents 51 / 52 / 48%), day 0 no bigger
     than usual -> information only. YouTube interviews blocked (bot check, not
     bypassed); Trump's 2017-2021 tweets not done. Claude sorting of the 1,235 new-talk
     statements (about the sector? positive / negative? kind) BUILT and APPROVED by the user
     (2026-12-20, ~$0.15; `statements claude-sample|claude-all|claude-test`), NOT RUN:
     POSTPONED TO STAGE 8 (user 2026-12-20; see "Claude API from cloud sessions").
   - **NEWS CLASSIFICATION DECIDED 2026-12-21** (user agreed to all of Claude's proposals;
     `docs/rules_news_he.md`): purpose = filter, point to the value of cheap / fair stocks of
     the discussed sector and its suppliers, warn of wider moves (NOT to predict direction).
     5 questions: who (official gov > company > influential person > trade site > general
     press > social / rumor), kind (action > plan / threat > opinion > rumor), breadth
     (market / sector / company), new or repeat, direction -> importance high / medium / low.
     Rules until stage 8, Claude after. Page: high + medium at first sight, the rest on click.
     WEIGHT ZERO for now; every classified item logged in the journal and tested live.
   - **PAGE 4 BUILT 2026-12-21** (`news_feed.py`, `news-feed collect|classify|page|all`, in `daily`
     after news-themes; checklist item 55): direct sources (Truth archive, White House, war.gov,
     Treasury, Energy, USTR, Federal Register, company wire releases, trade sites, MarketWatch,
     YouTube titles, Google News) -> rule classification -> page `news_he.html` (feed first,
     old sections collapsed), linked cheap / fair stocks, journal `news_feed_journal`.
     First run 2026-12-21: 1,364 items, high 29 / medium 313. Rule noise accepted until stage 8.
   - **STATEMENT IMPACT TEST 2026-12-22** (user: ANY statement, official or a passing remark, by
     any influential person / body, on any subject; which really moved the stocks it was about,
     which sectors more / less; `statement_impact.py`, `statement-impact`, checklist item 56):
     size of the day-0 move vs usual (|z| >= 2 vs 5 placebo days), no direction. 48 speakers.
     Speakers on companies ~ ordinary news (lift ~2); sectors / niches mostly ~1; consistent
     exceptions: cannabis x6, nuclear x2.4, steel x1.7, quantum x2-3.5, gene / cell (FDA) x3.8,
     crypto x1.7 (corrected the next day, see below).
   - **PAGE 4 IMPACT BUILT 2026-12-23** (user OK; `news_impact.py`, `news-feed weights|outcomes`,
     checklist item 57): `statement_weights` (one case per target and day, both periods, p < 0.01,
     shrunk) -> +2 / +1 / -1 importance points; what passes: cannabis, nuclear, telehealth, Trump on
     steel, FDA on gene / cell, Zuckerberg on big tech, Cramer on crypto (7 vs ~1.4 on random days);
     quantum and crypto as subjects FAIL. Word-count direction removed. Key-figure cards (threat ->
     official act 40% vs 38% from any date: no information), suppliers `config/supply_chains.csv`
     (hand-made), `news_feed_outcomes` (what the stocks did, after the close, once; in `daily`),
     live check `news_live.json`. Weight in the score still zero. Waiting for the user's look.
   - Still open in 5b (accepted limits): war.gov daily contract list blocked
     (not bypassed); name matching misses private firms / unknown
     subsidiaries; GDELT history only ~3 months (not needed).
6. **Main page + combined score** (page 5): expected price per horizon
   and the chance it is right, from all pages; weights from history under
   the five caution rules.
7. **Website**: the 5 pages + an analysis window per stock; value page (filters,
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
- Listed investees at market value: only 15 companies report the quoted
  value tag (KO the big one) -> the rest needs a Claude read (principle 5).
- 12 non-financial companies without D&A -> table row 7 (paid read).
- Data sources and timing: `docs/data_schedule_he.md` (user 2026-12-15:
  the system must know when and where every important data item comes
  out). FRESHNESS CONTROL BUILT 2026-12-16 (`freshness.py`, `python -m
  scanner freshness [retry]`, in `daily`: `freshness-retry` after `sec`
  re-reads companies whose newer SEC report is missing in our numbers,
  `freshness` after the checks; tables `freshness_companies` /
  `freshness_sources`, `data/raw/checks/freshness.json`): per company last
  report, next period, expected date (Yahoo), legal due date; statuses ok /
  results_out (info) / missing_ours / late_company (NT flagged) -> the last
  two get warning `report_overdue` and too_hard (method v5.2, live only).
  Per source: last refresh vs interval. Checklist item 44. NEW ENTITY
  (QVCG, Chapter 11 exit 2026-08-07): a quarter split into predecessor /
  successor stubs (`fundamentals.successor_starts` -> `successor_periods`)
  -> `new_entity` -> corporate action / too_hard until a full year of own
  statements (`analysis.NEW_ENTITY_DAYS`); freshness shows `new_entity`.
- Stellantis: no value (2025 losses); Honda valued since the 20-F split
  (`config/captive_manual.csv`).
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
- Host `nexus-finance-prod.media.yahoo.com` is not allowed in the
  environment (yfinance calls it during Yahoo details; 2026-12-13 daily:
  all steps passed without it) -> no action unless a Yahoo table comes back
  empty.
- Risk: Yahoo may block GitHub Actions servers (test at stage 8; fallback
  EODHD).
- R2 storage: 9.50 GB on 2026-12-23 (7.29 on 2026-12-20; free tier 10 GB) -> check after every push; above 10 GB keep 5 days (table row 2).
- Insider buys come from SEC's quarterly bulk set (lag up to ~3 months).
- CPI yoy comes from the NOT seasonally adjusted index (CPIAUCNS), as BLS
  does; bls.gov itself is blocked (FRED mirrors it).
- **Macro page freshness:** values are as fresh as the last run (FRED was
  6 days old on 2026-12-07 because `daily` had not run). Fixed: `macro-board`
  refreshes FRED first and takes VIX live from Yahoo; every card shows its
  date. FRED monthly data still lag by their release (e.g. CPI ~2 weeks).
