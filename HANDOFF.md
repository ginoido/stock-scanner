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

## 3. Still open besides the decisions (details in CLAUDE.md)
- Backtest: ~1,345 delisted codes still without a CIK; 2010-11 thin (XBRL
  new); no past consensus / contingent / KPI data in the backtest.
- Data: Honda / Stellantis finance arms; KPIs ~40% coverage; KPI history
  for moat condition 4 (paid); R2 snapshot size.
- Macro consensus before 2019: no source yet (stage 5).
- Stage 7: scheduling, branch protection, Yahoo-from-GitHub risk.

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.2 left for December (contingent full run ~$4) | small |
| Cloudflare R2 | free plan | $0 expected |
