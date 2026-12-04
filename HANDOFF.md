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

## 2. Where we stand (2026-12-04 night) — the ONE summary, START HERE

### 2a. Done (short)
- 2026-12-02 / 03: valuation method ("the Torah") from Buffett / Munger's
  own writings, approved and built (owner-earnings DCF, full equity
  bridge incl. contingent liabilities, quality, scenarios / certainty /
  decision, checks, control); v3.1-v3.4 and v4.0 ("how Buffett
  selects") approved and built.
- 2026-12-04: **method v4.1 = a model per sector** (user approved the
  plan, decisions A and B as recommended, and both extras):
  `scanner/sector_models.py`. Regulated utilities: rate-base residual
  income at the allowed ROE (own 5-y ROE ex goodwill, 8-11%); merchant
  power = cyclical DCF (`utility_merchant`). Equity REITs: DCF on AFFO,
  NAV only a check (10-y + 2 pts); mortgage REITs = lenders. Banks,
  consumer finance, balance-sheet brokers: residual income on a
  through-the-cycle ROE (average credit losses since 2009) + capital
  above 10.5% CET1 (FDIC), excess ROE fading by moat. Insurers: ROE
  without the year's underwriting luck; combined ratio > 100% and
  adverse reserve development lower certainty. BDCs: NAV less expected
  extra credit losses. Asset managers / insurance brokers / real-estate
  operators: general DCF. Peer multiples no longer give any value.
  Extras (information): expected yearly return at today's price vs the
  10-y Treasury, Buffett 10-year check. Also fixed: parent equity for
  117 companies, stress test by sector. Details: CLAUDE.md item 34.
- Backtest v4.1 (control): on the sector companies cheap 63% / 65%
  (12 / 24 m; was 60.5 / 62.2); banks cheap 69%, insurers 73% / 82%;
  other companies unchanged; all cheap 56.1% / 57.6%, cheap A 58.2 /
  60.2. **REIT "cheap" has no edge (44%)** -> open decision below.
- Data pushed to R2 (2026-12-04).

### 2b. NEXT — decisions for the user
1. **REITs:** "cheap" REITs lost to the market in the backtest (malls /
   offices in decline). Options: (a) no "cheap" call for REITs until
   occupancy / refinancing data exist (certainty), (b) add occupancy
   trend from the KPI history (January budget) and refinancing at
   today's rates, (c) leave as is. Recommendation: (a) now, (b) in
   January.
2. Free work that can start now (user picks the order):
   - REIT option (a), if approved (a few minutes + backtest control);
   - study of over-priced stocks: why "expensive" does not predict
     losses; test known signals (share issuance, asset growth, accruals,
     low gross profitability) in the backtest only — no method change
     without the user's OK;
   - stage 4 (technical): write the plan, agree it with the user;
   - small sector fixes: more banks matched to FDIC, combined-ratio
     coverage (14 insurers), a moat measure for banks;
   - re-search interim reports for the 54 stale foreign filers.
   The Hebrew list for the user: docs/open_items_he.md (same content).

### 2c. Everything else still open
**January Claude budget (~$7.5-11):** decision 7 (~$4: insurance
receivables vs contingent accruals at PG&E, long-term part of
settlements at Chemours; re-read the notes with `contingent.py`); KPI
history for moat condition 4 and REIT occupancy (~$3.5-7): annual
reports 10 years + earnings press releases only for gaps; test 30
companies first; code: `kpi.py` action `history` -> table
`kpi_history`; then `python -m scanner snapshot` + commit.
**Known limits of v4.1:** combined ratio known for only 14 P&C insurers
(tags missing); no property type for REITs (one NAV spread); FDIC
capital only for US banks matched by name; BDC model leans on reported
NAV; moat score (ROIC based) means little for banks.
**Later:** stage 4 technical; stage 5 macro (consensus before 2019 has
no source); stage 6 website; stage 7 automation, branch protection,
Yahoo from GitHub risk; stage 8 paper trading.
**Known limits:** Honda / Stellantis too_hard (decided); First Republic
not in the backtest (FDIC filer); ~54 foreign filers with stale
statements; no past consensus / contingent data in the backtest; control
checklist items 1-34 in CLAUDE.md.
**Reminders:** cancel EODHD Fundamentals by 2027-01-02; Claude budget
~$2.2 left for December (nothing paid was used on 2026-12-04).

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.2 left for December (contingent full run ~$4) | small |
| Cloudflare R2 | free plan | $0 expected |
