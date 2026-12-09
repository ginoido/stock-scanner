# Handoff for the next session (written 2026-12-09) — the ONLY current summary

Read this first, then **`docs/system_map_he.md` — THE SYSTEM MAP (the
user's vision of the final output, 2026-12-07)**, then CLAUDE.md (full
project memory), then **`docs/valuation_method.md` — THE VALUATION METHOD
("the Torah")**.

## !!! The valuation method document governs all valuation code !!!
`docs/valuation_method.md` (v4.3, Hebrew, APPROVED by the user 2026-12-02 / 03 / 04) defines
exactly how the system values a company and a stock: principles from
Buffett / Munger primary texts, 10 steps with formulas and decision rules,
sector models, data needs, gaps vs today's code, build order (part 7),
control plan (part 8). **Every valuation number must follow it. Changing the
method = update the document + user's approval first, then code.**
Source-weight rule (user, 2026-12-02): Buffett's / Munger's own writings
decide; everything else (articles, videos, other authors) counts less and
only where it does not contradict them.

## 0. Rules with the user (do not break them)
- **Hebrew only**, every message, short and simple. Check before sending.
- "הערה כנה" notes for limitations. Never present made-up data as real.
- Every problem found: fixed, or written into CLAUDE.md ("Open issues").
- Explain a plan and get the user's OK before work of size.
- No automatic scheduled runs yet (stage 8, automation; renumbered 2026-12-07).
- Branch `stage-1-data-collection` only; commit + push often; update
  CLAUDE.md / this file after every important change, tell the user in one line.
- **One summary only (user, 2026-12-03):** every new "what was done / what
  is left" summary REPLACES the previous one in this file (and in
  docs/open_items_he.md) — never add a second summary next to an old one;
  delete or rewrite the old text so there is no confusion.
- Never write the user's email or API keys anywhere; never print
  `SCANNER_EODHD_API_KEY` / `SCANNER_ANTHROPIC_API_KEY`.
- The user is not a valuation expert and asked Claude to BE the expert:
  propose the professionally correct choice, explain simply, be honest.

## 1. How to start
```bash
git fetch origin stage-1-data-collection && git checkout stage-1-data-collection && git pull
pip install -r requirements.txt            # now includes scikit-learn
python -m scanner pull                     # data from R2 (~2.2 GB incl. backtest tables)
python -m scanner status
python -m pytest -q                        # 105 tests pass
python -m scanner analyze                  # "Valued ~2550 of 3100" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## 2. Where we stand (2026-12-08/09, end of session) — the ONE summary, START HERE

Hebrew version for the user: `docs/open_items_he.md`. Dated open items and
reminders: CLAUDE.md "פתוח לעתיד הקרוב" (check the dates, remind the user).
Vision / map: `docs/system_map_he.md` (four scores per stock + combined
"hot stocks" page). Full detail of every module: CLAUDE.md stage 5.

### 2a. !!! FIRST THING IN THE NEXT SESSION: the user wants to STOP AND ORGANIZE !!!
The user (2026-12-09): "it is all starting to feel like a mess; I want to
stop for a second and put things in order". Do NOT build anything new.
In this order, in Hebrew, short and simple, end with a bullet summary:
1. **The rules as they are TODAY** (read the code + docs, do not guess):
   (a) valuation of companies and what makes a stock "cheap"
   (`docs/valuation_method.md` v4.3, `decision.py`, `selection.py`,
   `sector_models.py`; categories cheap / fair / expensive / too_hard /
   no_value, certainty grade, warnings, what is "actionable");
   (b) the macro rules: what is published on the macro page and when
   (`macro_board.py`, `macro_page.py`: which releases, importance,
   scenarios, "worse / better", economy cards, info only);
   (c) the news rules: what is collected, weights, hot sector / theme /
   news score, contracts, official documents, GDELT confirmation, Claude
   reading (off), info only (`news_themes.py`, `news_page.py`,
   `news_contracts.py`, `news_gdelt.py`, `news_claude.py`).
2. **Proposals to organize and simplify**, e.g.: shorten CLAUDE.md stage 5
   (it became a long log) into a clear per-module reference + move history
   to docs/archive; one Hebrew "rules" document per score (valuation /
   macro / news) the user can read; one place listing every page and
   command; check the many tables in data/clean (old test / run tables that
   could be archived); test the full `daily` chain once; R2 size.
3. **This summary + the open items** (2b / 2c below).
Get the user's OK on the organizing plan before changing files.

### 2b. Done in the session of 2026-12-07/08 (stage 5: macro + news)
- **5a macro (built 2026-12-07, user liked the design):** board of US
  releases, macro page `data/site/macro_he.html` (next 2 weeks; per release
  a sector table of 3 scenarios: as consensus / worse / better; last week;
  state of the economy with numbers, 5-year chart, rule), macro score per
  stock = information only. Data fixes after the user's remarks: FRED
  refreshed on every build, VIX live from Yahoo, a date on every card,
  official Fed range / CPI from the EODHD calendar.
- **5b news / hot sectors (built 2026-12-08):**
  - Collection: EODHD news 2021 -> today for all 3,122 stocks (2.58M
    articles), Federal Register presidential documents + significant
    rules from 2015, DoD contracts from USAspending (new awards only,
    52,637 from 2015, ~90 days late), contracts reported in the news
    (live, 864 since 2021), GDELT raw headlines (thousands of sites, last
    ~3 months, 9.6M headlines).
  - Logic: article weights (regular 1, senior-quote prefilter 2, contract
    by size vs revenue up to 5, official document 5), hot sector = share
    of the week's news vs the 13 weeks before, themes from headline words
    (EODHD tags dropped: their vocabulary changed in Nov 2026), theme
    "confirmed" when GDELT also shows >= 2x on >= 20 sites, news score per
    stock within its sector.
  - Page `data/site/news_he.html` "hot sectors and why".
  - Claude reading of senior quotes: tested on 50 articles ($0.006),
    daily use approved for when the system runs; BUILT and OFF
    (`python -m scanner news-claude on`).
  - All in `daily` (news, Claude reading if on, Federal Register, GDELT,
    contracts weekly, contracts from news, themes + page).
- **Controls (backtest, information only — no edge anywhere):** hot sectors
  did not beat the rest (1 w / 4 w); news score within the sector no edge;
  tone weak (t 1.4); big contracts jump ON the publication day (+1.26%) but
  bought after the news: nothing (+0.09% next day, -1.3% in 20 days);
  macro surprises are priced on the release day.
- Tests 105 pass. Code on `stage-1-data-collection`; data pushed to R2.
- Claude spend this session ~ $0.012 (two news tests).

### 2c. Open items
**Can be done now (free, no new stage):**
1. Organizing (2a) — first.
2. Run the full `daily` once end to end: the new steps (news, GDELT,
   contracts, themes) were tested one by one, never inside `daily`.
3. CPI yoy: EODHD calendar vs FRED disagree in 2026 (~0.3) -> check the BLS
   release text; if EODHD is wrong, recompute 2026 surprises.
4. Valuation score "probability the price reaches our fair value"
   (approved 2026-12-07, not built).
5. The user to review the news page (`data/site/news_he.html`).
6. R2 snapshot size grew (+~1.2 GB news / GDELT) -> check the free-plan
   limits; maybe keep news history outside the 7-day snapshots.
7. Theme words: a few generic words still pass (e.g. names like "alice");
   small stop-word list to extend.
**Later / future:**
- Stage 4 technical (user still thinking; `docs/stage4_plan_he.md`) — ask.
- Stages 6 combined score + hot stocks page, 7 website, 8 automation +
  Telegram (switch the Claude news reading ON then), 9 paper trading.
- January 2027 Claude budget items (CLAUDE.md table row 4), stale foreign
  filers re-check 2027-01-15, monthly `all` run (~2027-01-01).
- **Cancel EODHD Fundamentals by 2027-01-02** (remind from 2026-12-28).
- Known limits: war.gov daily contract list blocked (not bypassed; news
  covers big awards); contract name matching misses private firms /
  unknown subsidiaries; Federal Register -> sector by keywords (~85% right).

### 2d. What the user will paste to start the next session
See `docs/open_items_he.md`, last section ("מה לכתוב בשיחה הבאה").

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.1 left for December (2026-12-07 run ~$0.015) | small |
| Cloudflare R2 | free plan | $0 expected |
