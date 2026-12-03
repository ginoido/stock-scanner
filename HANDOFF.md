# Handoff for the next session (written 2026-12-03 afternoon) — the ONLY current summary

Read this first, then CLAUDE.md (full project memory), then
**`docs/valuation_method.md` — THE VALUATION METHOD ("the Torah")**.

## !!! The valuation method document governs all valuation code !!!
`docs/valuation_method.md` (v3.4, Hebrew, APPROVED by the user 2026-12-02 / 03) defines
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
python -m pytest -q                        # 76 tests pass
python -m scanner analyze                  # "Valued ~2550 of 3100" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## 2. Where we stand (2026-12-03 afternoon) — the ONE summary, START HERE

### 2a. What was done in the 2026-12-02 / 03 sessions (short)
- Valuation method ("the Torah", `docs/valuation_method.md`) written from
  Buffett / Munger's own writings, approved, then v3.1-v3.4 changes approved.
- Whole method built (build order 7.1-7.6): owner-earnings DCF (`owner.py`),
  full equity bridge incl. contingent liabilities read from the notes
  (`contingent.py`, paid ~$4) and tax at the paid share, quality
  (`quality.py`), scenarios / certainty / decision (`decision.py`), checks
  (`checks.py`), control (unit tests, 20 companies vs EODHD, backtest).
- EODHD: prices incl. delisted, splits, macro calendar 2019+, full
  fundamentals JSON of 10,712 codes downloaded (Fundamentals plan can be
  cancelled).
- Morning fixes 2026-12-03: debt counted twice (116 companies), Etsy debt,
  PG&E duplicate rule, moat condition 1 by each year's rate, 615 EODHD CIKs.
- The 12 decisions (2026-12-03) -> method v3.4, all built except 4 (sector
  models, last) and 7 (January): operating leases in quality ROIC (DAL
  great -> good), newly profitable companies = stage 3 (BILL, WK, YEXT
  valued), acquired IPR&D added back above the usual level (MRK -65% ->
  -10%), interest cover < 1.5x after refinancing fails the stress test
  (287), stale foreign filers updated from EODHD (34 of 51), "expensive" =
  information only (not a short signal), threshold check = control only.
- Afternoon 2026-12-03: 72 backtest companies that failed on SEC 429
  fetched (`backtest sec-missing`); GSK debt checked by hand (correct);
  free RPO backlog from SEC for moat condition 4 (831 companies, 155 with
  backlog > 1 year of revenue 3 years running, 249 with the point in
  all); unmatched past codes searched again: 32 companies added
  (`config/bt_cik_manual.csv`), the remaining 1,313 are not usable US
  common stocks (closed).
- Backtest now (2012-2024, beat the month's median stock, 12 / 24 months):
  cheap 56.2% / 58.5%, cheap grade A 58.1% / 60.5%, fair 52.8%, expensive
  51.1% (no edge), too_hard 48.5%. Threshold variants all 56.5-56.7%.
- All data pushed to R2 (2026-12-03 12:33 UTC). 76 tests pass.

### 2b. Everything still open — ONE list
**For the January Claude budget (or earlier if the user adds money; total
~$7.5-11):**
1. Decision 7 (~$4): insurance receivables recognised against contingent
   accruals (PG&E $521M Dixie, $363M Mosquito) are not netted; the
   long-term part of settlements is missing (Chemours: only $99M current of
   a $270M-NPV settlement read). How: re-read those notes with
   `contingent.py` (passages incl. "insurance receivable" / "long-term
   portion"), add fields insurance_recovery and settlement_long_term, net
   recoveries only when recognised on the balance sheet (method rule to
   approve first). Test on ~20 companies, then all with accruals.
2. Operating KPIs history (~$3.5-7, user: take ALL three sources for moat
   condition 4 and the forecast): RPO from SEC is done (free). Still:
   a) Annual reports (10-K / 20-F / 40-F), last ~10 years: each 10-K prints
      the current AND prior year, so every 2nd year's report covers 10
      years (~5 filings per company). Same-store sales, occupancy, backlog
      are almost always there. Code: `scanner/kpi.py` new action
      `history` (filings from sec_filings, same passages / checks as `kpi
      run`, one row per company + fiscal year -> table `kpi_history`).
      Cost: kpi_all ~$0.0004 per filing -> ~763 x 5 x $0.0004 = ~$1.5,
      x2 safety ~$3.
   b) Earnings press releases (8-K exhibit 99.1), only for companies /
      years still missing after (a) — mostly software NRR, which many
      10-Ks do not print: ~200-300 companies x up to 40 quarters, ~$0.0003
      each -> ~$2-4.
   The annual report alone is NOT enough (NRR). Test ~30 companies first,
   check by hand, then run. Then `owner.moat` condition 4 per year as of
   each date (same-store sales > 0 three years running, NRR > 100%,
   backlog > 1 year) and in the backtest by filing date. After paid runs:
   `python -m scanner snapshot` + commit.
**Next steps (in this order, user 2026-12-03):**
3. Widened research round on Buffett's strategies — DONE 2026-12-03
   (`docs/research_notes.md` section 10). Proposal for method v4.0 in
   `docs/method_v4_proposal.md` (Hebrew): certainty for fast-changing
   industries and inconsistent earnings, pricing power in moat condition
   2, three management red flags (buybacks above value, failed
   acquisitions, heavy stock pay), growth vs base rates, info-only market
   level / Graham checks / order of the cheap list. APPROVED and BUILT
   2026-12-03 as method v4.0 (`scanner/selection.py`; CLAUDE.md items
   33). Buyback flag now judged by outcome (user's choice). Backtest
   control: cheap 56.6% / 58.6%, grade A 59.6% / 61.5%; all new flags
   point the right way (buyback flag 48.1% vs 52.1%). Data pushed to R2.
4. Decision 4: sector models (utilities, REITs, banks, insurers).
5. Stage 4 (technical analysis), planned together with the user.
6. Later stages: macro consensus before 2019 has no source (stage 5);
   website (6); automation, branch protection, Yahoo-from-GitHub risk (7);
   paper trading (8).
**Known limits, recorded (no fix planned now):** Honda / Stellantis finance
arms not separable (too_hard, decided); First Republic not in the backtest
(FDIC filer); 2010-11 backtest thin; no past consensus / contingent data in
the backtest; ~54 foreign filers with stale statements (no interim found /
rejected); R2 snapshot size; control checklist items in CLAUDE.md (1-32).
**Reminders:** cancel EODHD Fundamentals by 2027-01-02; Claude budget ~$2.2
left for December.

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.2 left for December (contingent full run ~$4) | small |
| Cloudflare R2 | free plan | $0 expected |
