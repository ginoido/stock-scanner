# Handoff for the next session (written 2026-12-03 morning) — the ONLY current summary

Read this first, then CLAUDE.md (full project memory), then
**`docs/valuation_method.md` — THE VALUATION METHOD ("the Torah")**.

## !!! The valuation method document governs all valuation code !!!
`docs/valuation_method.md` (v3.3, Hebrew, APPROVED by the user 2026-12-02) defines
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
- Every problem found: fixed, or written into CLAUDE.md ("Still open").
- Explain a plan and get the user's OK before work of size.
- No automatic scheduled runs yet (stage 7).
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
python -m pytest -q                        # 71 tests pass
python -m scanner analyze                  # "Valued 2522 of 3099" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## 2. Current state (2026-12-03 morning) — START HERE

### Done in this session (2026-12-02 / 03)
- EODHD: macro calendar + full fundamentals of 10,712 codes downloaded
  (Fundamentals plan can be cancelled now; latest ~2027-01-02).
- Valuation method v3.0 approved, then v3.1 / v3.2 / v3.3 changes approved
  (`docs/valuation_method.md`); build order 7.1-7.6 DONE: owner-earnings
  DCF (`owner.py`), full bridge incl. contingent liabilities from the
  notes (`contingent.py`, paid ~$4) and tax at the paid share, quality
  (`quality.py`), scenarios / certainty / decision (`decision.py`), checks
  (`checks.py`), control (unit tests, consistency, 20 companies vs EODHD,
  backtest rerun: NEW "cheap" beats the median stock 56% / 58% at 12 / 24
  months vs 52 / 53% for the old method; "expensive" has NO edge).
- Morning of 2026-12-03 (user: "close all open ends"): current-debt
  double count fixed (116 companies), Etsy combined debt tag, PG&E dedup
  bug, moat condition 1 with each year's rate, EODHD CIKs merged into the
  backtest map (615 added, 12 fixed). Details: CLAUDE.md checklist 6, 18,
  28. Tests: 71 pass.

### Backtest with the added codes — DONE 2026-12-03 07:57
Rerun with the 615 added codes (5,073 companies in 2012-2024): NEW "cheap"
beats the month's median stock 56.0% at 12 months / 57.8% at 24 (grade A
58.1% / 60.1%; 2019+ 58.1%); fair 52.8%; "expensive" 50.4% (no edge);
too_hard 48.2% — the same picture as before. analyze rerun; data pushed
to R2 after it (check `python -m scanner pull list` shows a 2026-12-03
~08:00 manifest; if not, run `push`).

### Decisions 2026-12-03 — ALL ANSWERED (method v3.4, see the doc's header)
Approved: 1 (expensive = information only; a deeper study of over-priced
stocks later), 2 (no change, Buffett's method), 3, 5, 6, 7 (January), 8
(1.5x), 9, 10 (Honda / Stellantis stay too hard), 11, 12 (threshold
check as CONTROL only, never tuning). Item 4 (sector models: utilities,
REIT, banks, insurers) comes LAST.
Built 2026-12-03: all of them except 4 and 7 (CLAUDE.md checklist 29-30).

### v3.4 results (chain2 DONE 2026-12-03 10:18 UTC, pushed to R2)
Backtest 2012-2024, beat the month's median stock (12m / 24m):
cheap 56.1% / 58.4% (same as v3.3), cheap grade A 58.0% / 60.3%, cheap
2019+ 58.2% / 62.1%, fair 52.8%, expensive 51.2% (no edge), too_hard
48.5% (23,982 vs 23,144: the interest-cover stress test). v3.4 changes
move the backtest very little. Threshold control (`threshold_check`,
every 3rd month): every variant gives cheap 56.5-56.7% -> no threshold
is clearly wrong; nothing changed (control only).
Known gap: in `backtest sec` 72 of 4,838 companies failed with SEC HTTP
429 (rate limit) and are missing from this run (~1.5%); fix = rerun
`python -m scanner backtest sec` later (then fundamentals / run).

### NEXT (user, 2026-12-03)
1. DONE: v3.4 backtest and threshold control reported.
2. STOP and do a new research round on Buffett's strategies: check that
   the method document matches them EXACTLY (user's request).
3. Then item 4 (sector models), then stage 4 planned together.

## 3. Still open (user, 2026-12-03) — this list replaces earlier ones
Waiting for the January Claude budget (or earlier if the user adds money):
- Decision 7: insurance receivables vs contingent accruals (PG&E) and the
  long-term part of settlements (Chemours): paid re-read, ~$4.
- Operating KPIs history (moat condition 4 + forecast): see 3b, ~$3-7.
Later stages: macro consensus before 2019 (stage 5); decision 4 sector
models (utilities, REITs, banks, insurers) last before stage 4; the
widened Buffett research round (user: only when nothing non-January is
open); stage 7 (scheduling, branch protection, Yahoo-from-GitHub risk).
Known limits, recorded: 1,313 unmatched codes are not usable US common
stocks (checked 2026-12-03, CLAUDE.md item 32); 2010-11 thin;
no past consensus / contingent data in the backtest; Honda / Stellantis
too_hard (decided); R2 snapshot size.
Done 2026-12-03 afternoon: the 72 backtest companies (`backtest
sec-missing`), GSK debt checked (no error), free RPO backlog (moat 4:
249 companies have the point), 32 more past companies matched by hand
(`backtest manual-ciks`). Backtest after all of it: cheap 56.2% / 58.5%
(12 / 24 m), grade A 58.1% / 60.5%, expensive 51.1%, too_hard 48.5%.
Everything pushed to R2 (12:33 UTC).

## 3b. January plan: operating KPIs for maximum accuracy
Today: one KPI per company from the LATEST 10-Q / 10-K only (~40% of the
763 group companies; same-store sales, occupancy, backlog, NRR). Free and
done 2026-12-03: RPO (us-gaap RevenueRemainingPerformanceObligation, since
2018) gives backlog history for every company that tags it.
Do both steps below; the annual report alone is NOT enough for NRR:
1. Annual reports (10-K / 20-F / 40-F), last ~10 years: each 10-K prints
   the current AND prior year, so every 2nd year's 10-K covers 10 years
   (~5 filings per company). Same-store sales, occupancy and backlog are
   almost always there. Code: extend `scanner/kpi.py` with a `history`
   action (filings list from sec_filings, same passages / checks as
   `kpi run`, one row per company + fiscal year -> table `kpi_history`).
   Cost: kpi_all was ~$0.0004 per filing (476 filings $0.194) ->
   ~763 x 5 x $0.0004 = ~$1.5, x2 safety ~$3.
2. Earnings press releases (8-K exhibit 99.1), only for companies / years
   still missing after step 1 (mostly software NRR, which many 10-Ks do
   not print): ~200-300 companies x up to 40 quarters, smaller passages
   (~$0.0003 each) -> ~$2-4.
Total for maximum accuracy: ~$3.5-7 (estimate; test on ~30 companies
first, check by hand, then run). Then: `owner.moat` condition 4 uses the
history (same-store sales > 0 three years running, NRR > 100%, backlog > 1
year) per year as of each date; also usable in the backtest (as-of the
filing date). `python -m scanner snapshot` + commit after the paid runs.

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.2 left for December (contingent full run ~$4) | small |
| Cloudflare R2 | free plan | $0 expected |
