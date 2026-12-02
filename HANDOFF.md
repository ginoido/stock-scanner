# Handoff for the next session (written 2026-12-02)

Read this first, then CLAUDE.md (the full project memory). This page is the
short version: where we are, how to start, what is open, what comes next.

## 0. Rules with the user (do not break them)
- Write to the user in **Hebrew only**, every message, short and simple.
  Check every message before sending; in past sessions English slipped in
  many times and the user had to ask again.
- Use "הערה כנה" notes for limitations. Never present made-up data as real.
- Every problem found is either fixed or written into CLAUDE.md ("Still
  open"), never neither.
- Explain a plan and get the user's OK before starting new work of size.
- No automatic scheduled runs yet (stage 7).
- Work only on branch `stage-1-data-collection`; commit and push often;
  update CLAUDE.md (and this file) after every important change and tell
  the user in one line.
- Never write the user's email or API keys anywhere (code, logs, commits,
  chat). Never ask the user to paste a key into the chat.
- The user decided things already (see section 3). Do not ask again what
  was decided; read CLAUDE.md first.

## 1. How to start (step by step)
```bash
git fetch origin stage-1-data-collection
git checkout stage-1-data-collection
git status && git log --oneline -1 origin/stage-1-data-collection
```
- **Careful:** a fresh clone may hold an OLD local copy of the branch (the
  remote was force-updated once). If `git pull` says the branches diverged,
  check that the local commits are old (dates before 2026-12-01), keep them
  in a backup branch (`git branch backup-old-local`), then
  `git reset --hard origin/stage-1-data-collection` (working tree must be
  clean first).
```bash
pip install -r requirements.txt
python -m scanner pull            # all data from the private R2 bucket (~1 GB, < 1 min)
python -m scanner status          # lists valuation_latest, fundamentals_latest, prices_daily...
python -m pytest -q               # 45 tests, all pass
python -m scanner analyze         # expect about "Valued 2737 of 3099" (+ stage 3 probabilities)
```
- `pull` / `push` use the Cloudflare token saved as a network secret for
  api.cloudflare.com on the environment `stock-scanner` (the proxy adds it).
- Only if `pull` is impossible: full rebuild `setsid nohup python -m scanner
  all > rebuild.log 2>&1 &` (~3.5 h, free; never re-run the paid steps).
- Check the EODHD key is there WITHOUT printing it:
  `python -c "import os;print(bool(os.environ.get('SCANNER_EODHD_API_KEY')))"`
  If False: the user has not added it yet (section 4, step 1) — ask them.

## 2. Daily update (optional at session start; the data is from 2026-12-01 evening)
```bash
setsid nohup python -m scanner daily > daily.log 2>&1 &    # ~40 min, then pushes to R2
grep -- "--- daily\|FAILED\|Traceback\|Daily update done" daily.log
```
- Run long jobs detached (`setsid nohup`): a background command is killed
  after 2 hours.
- If the process disappears with no message, check `dmesg | tail` for an
  out-of-memory kill. On 2026-12-01 this happened (lease-rpages bug, now
  fixed); the steps already done are saved, so run the rest one by one:
  `python -m scanner fundamentals`, `python -m scanner analyze`,
  `python -m scanner push`.
- After any paid Claude step: `python -m scanner snapshot`, commit and push
  `snapshots/`.

## 3. Where we stand
- Stage 1 (data collection): done.
- Stage 2 (fundamental valuation by sector): done on 2026-12-01.
  2,737 of 3,099 companies valued; ~2,575 rankable; ~163 need review (each
  with a `review_reason`); median upside about -10%.
- Infrastructure: data home in Cloudflare R2 (`push` / `pull`, 7 days of
  snapshots, one valuation per day kept forever in `history/valuation/`),
  incremental `daily`, paid Claude steps only on new filings, text KPIs.
- Last session (2026-12-01 evening / 2026-12-02):
  - Daily run done. Bug found and fixed: `lease-rpages` erased its own
    earlier figures on a re-run and the empty table blew memory up to
    14 GB in `fundamentals`. Fixed + test; data pushed to R2.
  - **Stage 3 started (user decision 2026-12-02).**
  - **The user BOUGHT both EODHD plans on 2026-12-02:**
    "EOD Historical Data – All World" (~$20/month, ongoing) and
    "Fundamentals Data Feed" (~$60, one month only).
    **Cancel Fundamentals around 2027-01-02** — remind the user near then.
  - Checked: the Fundamentals plan has NO end-of-day prices (so both were
    needed); All-In-One (~$100) adds only intraday, real-time, technical
    indicators API, screener, SEC filings, congress trades, sanctions —
    none needed now. News + sentiment are in every plan.
- Claude API spend: ~$2.6 in November, ~$0.45 so far in December (user cap
  $10/month, alert at $5).

## 4. What comes next (in this order)
1. **EODHD key.** EODHD accepts the key ONLY as the `api_token` URL query
   parameter (no header), so the proxy's network secrets cannot carry it.
   The user adds it as environment variable `SCANNER_EODHD_API_KEY` in the
   environment settings (`stock-scanner` -> Edit -> Environment variables)
   and starts a new session. In code: read it from the environment, add it
   as a query parameter, and **mask `api_token=...` in every log line,
   exception and saved URL** (requests' errors print the full URL).
   eodhd.com is already in the allowed hosts.
   DONE 2026-12-02: key works (env var set), `scanner/sources/eodhd.py`.
2. DONE 2026-12-02 — results in CLAUDE.md ("EODHD key checked"). Short:
   delisted prices yes; fundamentals ~40% restated on restated quarters
   (use our SEC data 2009+); delisted fundamentals only 2019+; macro
   consensus only from 2019; foreign interim 86/92 match.
   Original task text: **Check what the key really gives** (small requests; fundamentals cost
   10 calls each, limit 100,000 calls/day), and report to the user in
   Hebrew:
   - prices incl. delisted tickers (`exchange-symbol-list/US?delisted=1`,
     then EOD for a few dead tickers, e.g. ones delisted 2010-2015);
   - fundamentals: how many years for a large and a small company; whether
     quarterly rows carry `filing_date` (point-in-time!) and whether the
     numbers are as first reported or restated (compare a few with our SEC
     `fundamentals_pit`);
   - fundamentals of delisted companies (EODHD says: only those delisted
     after 2018);
   - historical market cap; insider transactions;
   - economic data / macro: is there a history of actual vs consensus
     (forecast) for releases (CPI, jobs...) since 2019? The pricing page
     shows only "39 economic indicators"; if no consensus history, tell
     the user and record it (find another source later, stage 5);
   - cross-check the foreign filers' interim numbers Claude read from 6-Ks
     (`sec_facts_interim`) against EODHD fundamentals.
3. DONE 2026-12-02 — backtest built and run (`scanner/backtest.py`,
   CLAUDE.md "Backtest built"). Result: weak signal (12m: expensive call
   right ~52%, cheap ~52-53%; out-of-sample AUC 0.52-0.54). Probabilities
   per stock are in valuation_latest (p_call_right_6m/12m/24m...).
   UPDATE 2026-12-02: method document v1 written (`docs/valuation_method.md`),
   waiting for the user's approval; then build in the order of its part 7.
   UPDATE 2026-12-02: the user STOPPED code work. Next = a valuation
   method document (research + Buffett articles the user uploads), see
   CLAUDE.md stage 3 "DECIDED ... STOP code work". Then back to code.
   Earlier idea: tell the user, decide how to strengthen (momentum / technicals =
   stage 4, quality signals, re-centred upside, unmatched delisted codes).
   Original plan text: **Plan the backtest with the user's OK, then build it** (plan agreed
   2026-12-01, see CLAUDE.md stage 3):
   - new source module (e.g. `scanner/sources/eodhd.py`) + tables:
     `prices_eodhd` (incl. delisted), `universe_history` (who was listed,
     market cap, dollar volume at each past date), `eodhd_fundamentals`;
   - rebuild the valuation monthly as of past dates since 2009 from
     `fundamentals_pit` (only filings FILED before that date; history
     growth instead of analysts' consensus; past market caps and prices);
     SEC facts of delisted companies are free from SEC companyfacts
     (they are not collected today — only current universe);
   - measure the return 6 / 12 / 24 months later vs SPY and the sector ETF,
     by upside bucket, sector, warning flags / review_reason;
   - calibrate a probability that "cheap" / "expensive" is right
     (isotonic or logistic; train on older years, test on newer ones);
   - add the probability to the valuation table, per stock;
   - judge the model views: GM / Toyota cheap, oil majors, Tesla, the
     pessimistic median (-10%).
   - Pre-2009 (decided 2026-12-02): try EODHD fundamentals first, show
     those years apart as "less reliable" (survivorship bias: 2008 failures
     missing; possible restated numbers). Claude pre-2009 extraction
     ($100-150) only if EODHD is not enough AND the user agrees (needs a
     higher spend cap).
4. After stage 3: stages 4-8 (technical analysis, news and macro, website,
   automation + Telegram, results tracking / paper trading) — CLAUDE.md.

## 5. Still open (all recorded in CLAUDE.md, "Still open")
Data refinements (stage 2), none blocking stage 3:
1. 54 foreign filers still have ~11-month-old statements (no interim
   statements found; e.g. Novartis). Maybe EODHD fundamentals can fill them.
2. 48 IFRS filers have no lease-payment figure at all; FCF may be too high
   for those that do not carry leases in debt.
3. GSK: "non-current borrowings" tag larger than its total borrowings tag;
   needs a per-company check (a general rule broke US companies, reverted).
4. Honda / Stellantis: finance arm not separated.
5. ADT: subscriber-acquisition costs may sit outside capex.
6. KPIs cover ~40% of their groups; ~93% accurate in a hand check.
7. Claude cost tracking is an estimate (x2), not the real bill.
8. R2 holds ~5 GB of daily snapshots (big tables rewritten whole each day);
   split big tables by year / company later.
Model questions for stage 3 (not data errors): Tesla -94%, GM / Toyota look
cheap, Equinor -70% vs BP +65%, Western Union +343%, ZIM +325%, median -10%.
Stage 7 items: scheduled runs (GitHub Actions), branch protection and fork
PR approval, risk that Yahoo blocks GitHub servers (EODHD as fallback).

## 6. Paid services and what is still needed
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02** | ~$60 once |
| Claude API (Haiku 5.5, Batch) | running, cap $10/month | ~$0.5-3/month |
| Cloudflare R2 | free plan | $0 expected |
| Claude pre-2009 extraction | NOT approved; only if EODHD lacks it | ~$100-150 once |
- Needed from the user now: the EODHD key in `SCANNER_EODHD_API_KEY`.
- The user buys; we never handle payment details.
