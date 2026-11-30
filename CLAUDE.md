# Stock Scanner: project memory

Read this first in every new session. It holds what was agreed with the user,
where the work stands, and what comes next.

## Keep this file up to date (user's standing instruction)
**Every time something important is decided, changed or finished, update this
file in the same session, then commit and push it.** This includes: a decision
the user makes, a change to the plan or to a stage, a stage or sub-task that is
finished, a new data source or paid service, a new setting or environment
variable, a known issue found or fixed, and what the next step is. Keep the
"Stages and status" section accurate, so a new session can continue exactly
where the last one stopped. Tell the user in one short line that the file was
updated.

## Working with the user
- Reply in **Hebrew**, short and simple. No long or complicated explanations.
- The user wants maximum accuracy and honesty. Keep using "הערה כנה" notes for
  limitations; the user likes them. Never present made-up data as real.
- Do not start a new stage before the user agrees. Explain the plan first.
- Never write the user's email or API keys into code, config, commits or chat.
- Commit and push work on branch `stage-1-data-collection` (the user's repo
  `ginoido/stock-scanner`). Commit messages end with the session attribution.

## Goal
A system that scans US stocks, finds stocks trading below or above fair value
(long / short), and gives the **probability that the conclusion is right**
(calibrated on history, stage 3). Not investment advice.

## Agreed decisions
- Universe: US common stocks on Nasdaq/NYSE/CBOE, market cap > $300M, average
  daily dollar volume > $1M, no ETFs/SPACs/closed-end funds/preferreds
  (~3,100 companies). A separate micro-cap page may come later.
- Valuation per sector (banks, insurers, REITs, BDCs, oil sub-sectors,
  cyclicals, pre-revenue biotech each have their own model).
- Data: SEC (free), Yahoo (free, unofficial), FRED, FINRA, Damodaran, FDIC,
  ClinicalTrials.gov, EIA (needs free key, optional).
- Paid, agreed:
  - EODHD "EOD All World" ~$20/month (prices incl. delisted companies, news
    with sentiment) — buy at stage 3.
  - EODHD "Fundamentals" one month only (~$60) at stage 3, to download
    historical macro consensus (actual vs forecast since 2019), then cancel.
  - Claude API (user's key, spend cap $10/month, alert at $5): text
    extraction with claude-haiku-5-5 via the Batch API. Test on ~50 filings
    first and check accuracy before running on everything.
- Alerts via Telegram (stage 7). TradingView (user has paid) may send
  real-time alerts to Telegram.

## Environment
- Cloud environment `stock-scanner`: network allows the data hosts.
- Environment variables set by the user: `SEC_USER_AGENT`, `SCANNER_ANTHROPIC_API_KEY`.
  The Claude API key is read from `SCANNER_ANTHROPIC_API_KEY` (the name
  `ANTHROPIC_API_KEY` is reserved by the session and hidden from commands).
  Pass it to the SDK explicitly: `anthropic.Anthropic(api_key=os.environ["SCANNER_ANTHROPIC_API_KEY"])`.
  Never print it.
- Data lives in `data/` (git-ignored, ~1.5 GB) and is lost when the session's
  machine is reclaimed. Rebuild it with `python -m scanner all` (about 3 hours, see below).
  Stage 7 will give data a permanent home.
- Full rebuild takes more than 2 hours (Yahoo step alone ~2h10m). A
  background command is killed at 2 hours, so run long steps detached:
  `setsid nohup python -m scanner yahoo > log 2>&1 &`. Since 2026-11-30 the
  Yahoo step saves every 250 tickers and a re-run within 24h resumes. Last full
  rebuild: 2026-11-30, all steps OK.

## Stages and status
1. Data collection — **done**.
2. Fundamental analysis by sector — **almost done**:
   - done: clean point-in-time statements (`fundamentals.py`), metrics and
     Piotroski / Altman / Beneish (`metrics.py`), cost of capital, DCF,
     excess-return, fair-multiple regression, cycle normalization, biotech
     pipeline model, FX, predecessor CIKs, FDIC-only banks, data guards
     (`valuation.py`, `analysis.py`). Accuracy vs Yahoo on 300 companies:
     market cap 96%, revenue 87%, net income 84%, cash 81%, debt 72%.
   - **next**: Claude API extraction (`SCANNER_ANTHROPIC_API_KEY` in env):
     a) debt / net income for ~125 companies with company-specific XBRL tags
        (Ford, GM, Textron, Hertz...), flagged `debt_missing`;
     b) oil & gas PV-10 and proved reserves;
     c) text KPIs: same-store sales, REIT occupancy, backlog, net revenue
        retention;
     d) also re-collect SEC facts once (new IFRS revenue tag was added) —
        done 2026-11-30 (full rebuild).
   - Extraction test (2026-11-30, same 50 latest 10-Qs: 40 with known XBRL
     values, 10 `not_valued_debt_unknown`; Haiku 5.5 batch, ~$0.16 a run):
     | run | period | cash | debt | revenue | net income |
     | v1 | 40/40 | 39/40 | 32/40 | 30/40 | 32/40 |
     | v3 | 40/40 | 39/40 | 33/40 | 38/40 | 40/40 |
     v1 errors: took the nine-month column. Fixed in v2/v3: separate
     three-month and year-to-date fields; Claude lists every debt line
     (`debt_lines` with kind debt / finance_lease / other_obligation) and the
     code sums them. Of the 7 v3 debt "misses", 4 (Camden, Keurig Dr Pepper,
     Tanger, Core Scientific) match the balance sheet and the XBRL truth
     differs; real model errors: Lionsgate film obligations counted as debt,
     American Superconductor lease called finance lease, Cadiz related-party
     debt (debatable). Debt found for 8/10 debt-unknown companies (other 2,
     UTHR and Pandora, truly have no debt).
   - a) DONE 2026-11-30: `python -m scanner extract-debt prepare|submit|collect`
     ran on all 129 `not_valued_debt_unknown` companies (121 with a recent
     10-Q/10-K/20-F; 8 Canadian 40-F filers skipped: DNN, BTE, WPM, SVM, FSM,
     BLDP, SKE, HSLV). Cost $0.41. Saved as table `debt_extracted`; used by
     `analyze` only where XBRL debt is missing, same period end and currency
     (`debt_from_text` flag). Result: debt-unknown 129 -> 37, valued
     2,592 -> 2,652. Rules: empty debt list = zero debt only if Claude saw the
     balance sheet (`balance_sheet_found`; 6 foreign filers had no balance
     sheet in the text and stay unknown: EC, CHKP, ENIC, EDN, BVN + stale
     filings). 15 foreign filers not joined: our XBRL fundamentals end a year
     earlier than their latest 20-F (separate issue, not fixed).
   - Open question for the user: captive-finance companies (Ford, PACCAR,
     Textron; GM already via XBRL) now carry their finance-arm debt in the
     DCF, which pushes fair value down; a finance-arm adjustment may be needed.
   - **next**: b) oil & gas PV-10 and proved reserves; c) text KPIs.
   - `prices_benchmarks` (SPY, QQQ, sector ETFs) is now built by the
     `prices` step (was missing from code; analyze failed on rebuild).
   - known issues kept out of rankings via `needs_review`: Tanger (REIT FFO),
     Molson Coors (+200%), a few foreign filers.
3. Backtest and probabilities (needs EODHD purchase; pre-2009 statements via
   Claude API extraction, ~$100-150 one-time, needs a higher spend cap).
4. Technical analysis: today, this week, 2 weeks, 1 month, 6 months, 2 years;
   direction, target / price range, probability, if-then scenarios; macro and
   earnings days widen the range. Also for indices and sector ETFs.
5. News (sentiment, scheduled events from news such as hearings) and macro
   (calendar, consensus, beat/miss scenarios, sector reactions).
6. Website: value page (filters by sector, probability, cheap/expensive, a
   "show analysis" button with full reasoning and "why this could be wrong"),
   technical page, macro calendar, earnings calendar, sector ETF and index
   page (SPY, QQQ, DIA, IWM, XLK..., SMH, XBI, KRE), match flag when
   fundamental and technical agree, risk management (position size, exit).
7. Automation (GitHub Actions, several runs a day; site on GitHub Pages) and
   Telegram alerts.
8. Results tracking and paper trading before real money.

## How to run
```
pip install -r requirements.txt
python -m scanner all        # collect everything + fundamentals + analyze
python -m scanner analyze    # just re-run valuation
python -m scanner status
python -m pytest -q
```
