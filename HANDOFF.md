# Handoff for the next session (written 2026-12-02, end of session)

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
python -m pytest -q                        # 68 tests pass
python -m scanner analyze                  # "Valued 2737 of 3099" + stage-3 probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## 2. What this session did (2026-12-02)
1. **EODHD key checked** (CLAUDE.md "EODHD key checked"): delisted prices yes;
   EODHD fundamentals restated in ~40% of restated quarters (so our SEC
   point-in-time data is used 2009+); delisted fundamentals only 2019+; macro
   actual-vs-consensus from 2019; foreign interim numbers 86/92 match.
2. **Backtest built and run** (`scanner/backtest.py`, `python -m scanner
   backtest prices|map|sec|fundamentals|splits|panel|run|calibrate`; CLAUDE.md
   "Backtest built"). 22,599 EODHD codes, 10,697 mapped to CIKs, 4,498 extra
   companies' SEC data, monthly valuations 2010-2026 (459k rows), forward
   returns, calibrated probabilities in valuation_latest (`p_call_right_*`).
   **Result: the CURRENT valuation signal is weak** (12m vs median stock:
   "expensive" right ~52%, "cheap" ~52-53%; out-of-sample AUC 0.52-0.54).
3. **The user stopped code work** to first fix the METHOD. Research +
   the user's uploads (Owner's Manual, Superinvestors 1984, Inflation 1977,
   2007 letter, Funder text, two video transcripts) + Berkshire letters 1979,
   1983, 1984, 1986, 1987, 1989, 1992, 1996, 2000, 2014 + Munger 1994 ->
   `docs/valuation_method.md` v1 -> v2 -> v2.1 -> **v3.0**. Research notes:
   `docs/research_notes.md`.
4. Network: article hosts added to the environment (list in CLAUDE.md).

## 2b. State at the end of the session (2026-12-03 morning) — START HERE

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

### Running when the session ended — CHECK FIRST
A detached backtest chain was running (`bt_chain3.log`): backtest sec ->
fundamentals -> panel -> run -> calibrate, with the 615 added codes.
- If the machine still has the data: `grep -E "Traceback|Calibration
  median 12m|As of 2026-11-30" bt_chain3.log`; when finished, compare with
  the previous run (saved as bt_valuations_v1 = old method; the new-method
  run before this one is not kept on disk), report "cheap" / "expensive"
  hit rates as in CLAUDE.md part 7.6, then `python -m scanner analyze` and
  `python -m scanner push`.
- If the machine was reset (no data): `python -m scanner pull` (last push
  2026-12-03 00:34, before the morning fixes), then redo the free steps:
  `python -m scanner fundamentals`, `python -m scanner contingent build`,
  `python -m scanner analyze`, `python -m scanner backtest eodhd-ciks`,
  then the chain detached:
  `setsid nohup sh -c "python -m scanner backtest sec && python -m scanner backtest fundamentals && python -m scanner backtest panel && rm -f data/clean/bt_valuations.parquet && python -m scanner backtest run && python -m scanner backtest calibrate" > bt_chain3.log 2>&1 &`
  (~1.5 h), then `analyze` and `push`.

### WAITING FOR THE USER'S DECISIONS (ask at the start, in Hebrew; the
### same list in Hebrew: docs/open_items_he.md section "החלטות")
Each has Claude's recommendation; method changes need a doc update to
v3.4 after approval.
1. "Expensive" as a short signal: no edge in the backtest -> show as
   information only (recommended).
2. Market level (median value ~30% below price): keep; "cheap" works
   with it (recommended).
3. Airlines / lease-heavy: add operating-lease liabilities to invested
   capital for ROIC (quality only, not the value) — fixes DAL "great".
4. Build the sector models the method already defines (part D):
   utilities on rate base / excess return on equity (today "gruesome"),
   REIT on AFFO (+ NAV when cap rates exist), banks with normalized credit
   losses and excess capital over CET1 10.5%, insurers with the combined
   ratio. Recommended: build.
5. BILL-type companies (profitable now, margin rising, 10-y median a
   loss, buying back shares): value on the margin reached (stage-3 rule
   regardless of payout). Recommended.
6. Merck-type acquired in-process R&D written off: treat as investment,
   not expense (needs tag ResearchAndDevelopmentInProcess, SEC
   re-collect). Recommended.
7. Insurance receivables against contingent claims (PG&E) and long-term
   parts of settlements (Chemours): needs a paid re-read (~$4) ->
   January budget (December has ~$2.2 left). Recommended: defer.
8. Stress test: interest cover after refinancing < 1.5x = fail.
   Recommended.
9. 54 stale foreign filers: update from the downloaded EODHD quarterly
   statements (free, flagged; 86/92 matched in the earlier check).
   Recommended.
10. Honda / Stellantis finance arms: leave "too hard" (no split printed).
11. Reporting lag (10-Q weeks after the press release, NVIDIA): leave for
    now.
12. Check 3-4 key thresholds one by one in the backtest (build-ahead
    1.5x / 10%, structural margin 3 years, RONIC shares 50/25/0, recession
    drop): free, ~20 min each. Recommended.

### After the decisions
User wants (2026-12-03): FIRST the method improvements above, THEN stage
4 technical analysis — to be planned TOGETHER and in order (the user has
many long-term and short-term ideas; ask for them, do not start alone).

## 3. NEXT (in this order)
0. **Finish the EODHD download before cancelling Fundamentals (~2027-01-02)**:
   `setsid nohup python -m scanner eodhd fundamentals > f.log 2>&1 &`
   (4,313 of 10,713 left on 2026-12-03; stops at the daily limit, resumes),
   then `python -m scanner eodhd parse` and `python -m scanner push`.
   Macro calendar already done (CLAUDE.md "EODHD data kept").
1. DONE 2026-12-02: the user APPROVED `docs/valuation_method.md` v3.0.
2. Then build in the order of the doc's part 7 (7.1 core: first version
   built 2026-12-02 and method v3.1 approved + applied, see CLAUDE.md
   "Valuation method build"; next is 7.2 the full equity bridge):
   a. core: NOPAT, invested capital, ROIC / RONIC, maintenance capex (3
      methods), owner earnings, new DCF with reinvestment = growth / RONIC and
      terminal value NOPAT x (1 - g/RONIC) / (WACC - g), RONIC by moat score;
      DROP the 50/50 average with multiples (multiples = check only);
   b. full equity bridge (pensions, preferred, dilution, operating cash,
      maturities, stress test);
   c. quality: business type (great / good / gruesome), moat score 0-5,
      red flags, "$1 test", life-cycle stage;
   d. scenarios with probabilities, certainty score 0-100 -> A-D, decision table;
   e. checks: asset value, EPV, multiples vs peers and own history, reverse DCF;
   f. control: unit tests (See's / FlightSafety numbers), 20 companies
      hand-checked, rerun the backtest as a control — and go through
      EVERY item of CLAUDE.md "CONTROL CHECKLIST" (user's rule: every
      threshold / judgment call is listed there to be checked).
   Show results to the user after each part.
3. Later: segments / sum of parts, contingent liabilities (paid Claude, ask),
   Damodaran bottom-up betas, stages 4-8.

## 4. Still open (details in CLAUDE.md "Still open")
- Backtest: 1,568 delisted codes not matched to a CIK (survivorship bias);
  2010-11 thin (XBRL new); market cap from shares x price ~87% within 20%.
- Data: 54 stale foreign filers; 48 IFRS filers without lease payments; GSK
  borrowings tags; Honda / Stellantis finance arms; ADT capex; KPIs ~40%
  coverage; R2 snapshot size (~5 GB + backtest tables).
- Macro consensus before 2019: no source yet (stage 5).
- Stage 7: scheduling, branch protection, Yahoo-from-GitHub risk.

## 5. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; Dec so far ~$0.45 | small |
| Cloudflare R2 | free plan | $0 expected |
