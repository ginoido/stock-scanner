# Handoff for the next session (written 2026-12-01)

Read this first, then CLAUDE.md (the full project memory). This page is the
short version: where we are, how to start, what is open, what comes next.

## 0. Rules with the user (do not break them)
- Write to the user in **Hebrew only**, every message, short and simple.
  Check every message before sending; in past sessions English slipped in
  many times and the user had to ask again.
- Use "הערה כנה" notes for limitations. Never present made-up data as real.
- Every problem found is either fixed or written into CLAUDE.md ("Still
  open"), never neither.
- Do not start stage 3 (or any new stage) before the user approves a plan.
- No automatic scheduled runs yet (stage 7).
- Work only on branch `stage-1-data-collection`; commit and push often;
  update CLAUDE.md after every important change and say so in one line.
- Never write the user's email or API keys anywhere.

## 1. How to start (step by step)
```bash
git fetch origin stage-1-data-collection && git checkout stage-1-data-collection && git pull
pip install -r requirements.txt
python -m scanner pull            # downloads ALL data from the private R2 bucket (~1 GB, < 1 min)
python -m scanner status          # should list valuation_latest, fundamentals_latest, prices_daily...
python -m pytest -q               # 45 tests, all pass
python -m scanner analyze         # expect "Valued 2737 of 3099"
```
- `pull` uses the Cloudflare token saved as a network secret for
  api.cloudflare.com on the cloud environment `stock-scanner`; the proxy adds
  it. If `pull` fails with an authentication error, ask the user for the R2
  "Admin Read & Write" token again with the secure form (request_credential,
  host api.cloudflare.com) — never in chat.
- Only if `pull` is impossible: full rebuild `setsid nohup python -m scanner
  all > rebuild.log 2>&1 &` (~3.5 h, free; restores paid Claude results from
  `snapshots/claude/`; never re-run the paid steps by hand).

## 2. Bring the data up to date (the snapshot is from 2026-12-01)
```bash
setsid nohup python -m scanner daily > daily.log 2>&1 &    # ~40 min, then pushes to R2
grep -- "--- daily\|FAILED\|Daily update done" daily.log
```
`daily` = new prices, only companies that filed since the last run, new XBRL,
paid Claude steps on new filings only (budget $0.50/day, $4/month estimate),
Yahoo details for a fifth of the list, statements, valuation, push.
It is run by hand (no schedule). Long runs must be detached (`setsid nohup`):
a background command is killed after 2 hours.

## 3. Where we stand
- Stage 1 (data collection): done.
- Stage 2 (fundamental valuation by sector): **done** on 2026-12-01.
  2,736 of 3,099 companies valued, 2,575 rankable, 163 need review (each
  with a `review_reason`), median upside -10.1%.
- Infrastructure: permanent data home in Cloudflare R2 (`push` / `pull`, 7
  days of snapshots, one valuation per day kept forever in
  `history/valuation/`), incremental `daily`, paid Claude steps only on new
  filings, text KPIs (same-store sales, occupancy, backlog, NRR).
- Claude API spend: ~$2.6 in November, ~$0.45 so far in December (user cap
  $10/month, alert at $5).
- Accounts (done by the user): GitHub 2FA, Cloudflare account with 2FA, R2
  bucket `stock-scanner-data`, two R2 tokens (see CLAUDE.md "Accounts and
  security"). Repo stays public.

## 4. Still open (all recorded in CLAUDE.md, "Still open")
Data refinements (stage 2):
1. 54 foreign filers still have ~11-month-old statements (no interim
   statements found even with the wider search; e.g. Novartis). Needs a
   company-by-company look.
2. 48 IFRS filers have no lease-payment figure at all; FCF may be too high
   for those that do not carry leases in debt.
3. GSK: "non-current borrowings" tag larger than its total borrowings tag;
   needs a per-company check (a general rule was tried and reverted — it
   broke US companies).
4. Honda / Stellantis: finance arm not separated (only a rough estimate from
   segments is possible).
5. ADT: subscriber-acquisition costs may sit outside capex.
6. KPIs cover ~40% of their groups (the KPI is often not in the 10-Q); ~93%
   accurate in a hand check (one doubtful: ARCO).
7. Claude cost tracking is an estimate (x2), not the real bill.
Model questions for stage 3 (not data errors): Tesla -94%, GM / Toyota look
cheap, oil majors on mid-cycle margins (Equinor -70%, BP +65%), Western
Union +343%, ZIM +325%; the model is pessimistic overall (median -10%).
Only calibration on history can judge.
Stage 7 items: scheduled runs (GitHub Actions), branch protection and fork
PR approval, risk that Yahoo blocks GitHub servers, R2 space (~5 GB of daily
snapshots; split big tables later).

## 5. What still needs to be pulled / bought
- **EODHD "EOD All World" (~$20/month)** — stage 3: prices including
  delisted companies (needed for a backtest without survivorship bias) and
  news with sentiment.
- **EODHD "Fundamentals" for one month (~$60)** — stage 3: historical macro
  consensus (actual vs forecast since 2019) and a cross-check of the foreign
  interim numbers Claude read from 6-Ks. Cancel after a month.
- Pre-2009 statements via Claude extraction (~$100-150 one-time) — needs a
  higher Claude spend cap; only if the user agrees.
- The user buys; we never handle payment details. API keys go in through the
  secure form (request_credential) or the environment settings, never chat.

## 5b. Session 2026-12-01 evening
- Daily run done; it crashed for memory in fundamentals (lease-rpages bug,
  see CLAUDE.md "Daily run 2026-12-01 evening"); fixed, re-run, pushed.
- The local branch of a fresh clone may be OLD (remote was force-updated):
  compare with origin and move to origin's version (old one kept in branch
  `backup-old-local` locally, not pushed).
- Stage 3 plan given to the user; waiting for the decision.

## 6. What comes next
1. Start of the next session: steps 1-2 above, then tell the user in Hebrew
   what you found.
2. Write the user a **short plan for stage 3** (backtest and probabilities)
   and wait for approval. Points the plan should cover:
   - data: EODHD prices incl. delisted, point-in-time statements we already
     keep (`fundamentals_pit`, filing dates kept), no look-ahead;
   - method: rebuild the valuation as of past dates (monthly since ~2010),
     measure what happened to the price 6 / 12 / 24 months later, by
     sector, upside bucket and warning flags;
   - output: a calibrated probability that "cheap" / "expensive" is right
     (e.g. isotonic / logistic calibration), plus which model views (GM,
     oil, Tesla) the history supports;
   - costs: $20/month + one month $60, optional $100-150 for pre-2009;
   - risks: survivorship bias, look-ahead, few years for some sectors,
     consensus growth has no history (history growth used in backtests).
3. After stage 3: stages 4-8 (technical analysis, news and macro, website,
   automation + Telegram, results tracking / paper trading) — see CLAUDE.md.
