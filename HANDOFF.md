# Handoff for the next session (written 2026-12-04, evening) — the ONLY current summary

Read this first, then CLAUDE.md (full project memory), then
**`docs/valuation_method.md` — THE VALUATION METHOD ("the Torah")**.

## !!! The valuation method document governs all valuation code !!!
`docs/valuation_method.md` (v4.1, Hebrew, APPROVED by the user 2026-12-02 / 03 / 04) defines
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
python -m pytest -q                        # 84 tests pass
python -m scanner analyze                  # "Valued ~2550 of 3100" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## 2. Where we stand (2026-12-06) — the ONE summary, START HERE

### 2a. Done (short)
- 2026-12-02 / 03: valuation method ("the Torah") from Buffett / Munger's
  own writings, approved and built; v3.1-v3.4, v4.0 ("how Buffett
  selects"), v4.1 (a model per sector, 2026-12-04) approved and built.
- 2026-12-06: **v4.2 approved and built** (user: "approve the proposals,
  do all that is free"), CLAUDE.md item 35: equity REITs get no "cheap"
  call; bank moat 0-5; better FDIC matching (153 -> 212 of 241 US
  deposit-takers); P&C combined ratio fallback (14 -> 45 of 60);
  classification fixes (AMT / OUT / WY / VICI equity REITs, bitcoin
  miners not lenders, CME / ICE general DCF); over-priced study (control
  only); stage 4 plan written (`docs/stage4_plan_he.md`).
- Backtest v4.2 (control, 2012-2024; v4.1 kept as bt_valuations_v41b):
  all cheap 57.0% / 59.0% (12 / 24 m; v4.1 56.1 / 57.6), cheap A 59.9 /
  62.7 (58.2 / 60.2); sector companies cheap 68.5% / 72.5% (63.2 /
  64.7); banks cheap 69% / 70% (n 1.7k), insurers 74% / 82%, utilities
  53% / 63%; other companies unchanged (53.8 / 55.2); expensive 51.2%,
  too_hard 48.1%. Today: cheap 92, fair 891, expensive 791, too_hard
  733, no_value 593. Data pushed to R2 (2026-12-06).

### 2b. NEXT — decisions for the user
1. Stage 4 (technical) plan: `docs/stage4_plan_he.md`, 4 decisions
   (horizons, "today" = next close, which ETFs, flag only vs re-rank).
2. Over-priced study: "share issuance + asset growth both in the worst
   fifth" beat the median only 47.6% / 44.9% (stable) -> could become a
   warning (information) — needs the user's OK. No short signal.
3. Stale foreign filers: 25 left; interim 6-Ks found for 23 (set
   `interim_check_d20261206`); extraction ~$0.10 Claude -> needs OK
   (`python -m scanner interim run/build` on that set).

### 2c. Everything else still open
**January Claude budget (~$7.5-11):** decision 7 (~$4: insurance
receivables vs contingent accruals at PG&E, long-term part of
settlements at Chemours; re-read with `contingent.py`); KPI history for
moat condition 4 and REIT occupancy (~$3.5-7): 10 years of annual
reports, test 30 companies first; code: `kpi.py` action `history` ->
table `kpi_history`; then `python -m scanner snapshot` + commit. With
occupancy + refinancing at today's rates, REITs may get "cheap" again
(backtest first).
**Known limits:** RYN (no tags) and SAFE still mortgage REITs; no
property type for REITs; FDIC capital only for US banks matched by
name (29 of 241 not matched); combined ratio slightly high (corporate
costs inside), 15 P&C still unknown; BDC model leans on reported NAV;
Honda / Stellantis too_hard (decided); First Republic not in the
backtest; no past consensus / contingent data in the backtest; control
checklist items 1-35 in CLAUDE.md.
**Later (each only with the user's OK):** stage 4 technical; stage 5
macro (consensus before 2019 has no source); stage 6 website; stage 7
automation, branch protection, Yahoo from GitHub risk; stage 8 paper
trading.
**Reminders:** cancel EODHD Fundamentals by 2027-01-02; Claude budget
~$2.2 left for December (nothing paid used on 2026-12-06).

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.2 left for December (contingent full run ~$4) | small |
| Cloudflare R2 | free plan | $0 expected |
