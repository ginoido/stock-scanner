# Handoff for the next session (written 2026-12-04) — the ONLY current summary

Read this first, then CLAUDE.md (full project memory), then
**`docs/valuation_method.md` — THE VALUATION METHOD ("the Torah")**.

## !!! The valuation method document governs all valuation code !!!
`docs/valuation_method.md` (v4.0, Hebrew, APPROVED by the user 2026-12-02 / 03) defines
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
python -m pytest -q                        # 80 tests pass
python -m scanner analyze                  # "Valued ~2550 of 3100" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## 2. Where we stand (2026-12-04) — the ONE summary, START HERE

### 2a. Done in the 2026-12-02 / 03 sessions (short)
- Valuation method ("the Torah") written from Buffett / Munger's own
  writings and approved; v3.1-v3.4 changes approved; whole method built
  (owner-earnings DCF, full equity bridge incl. contingent liabilities,
  quality, scenarios / certainty / decision, checks, control).
- The 12 decisions of 2026-12-03 built (v3.4): operating leases in quality
  ROIC, newly profitable = stage 3, acquired IPR&D added back, interest
  cover < 1.5x fails the stress test, stale foreign filers from EODHD,
  "expensive" = information only, threshold check = control only.
- Free fixes: 72 backtest companies (SEC 429) fetched; GSK debt checked
  (correct); RPO backlog from SEC for moat condition 4 (249 companies);
  32 past companies matched by hand (`config/bt_cik_manual.csv`); the
  remaining 1,313 unmatched codes are not usable US common stocks.
- Research round "how Buffett selects" (`docs/research_notes.md` s. 10)
  -> method v4.0, approved and built (`scanner/selection.py`): pricing
  power in moat condition 2; red flags for buybacks that lost value
  (judged by the price 3 years later, prices only), failed acquisitions,
  heavy stock pay; certainty -10 for fast-changing industry, inconsistent
  earnings, growth above base rates; info only: Buffett market indicator
  (equities / GDP 251%), Graham checks, order of the cheap list.
- Backtest (control only, 2012-2024, beat the month's median stock 12 /
  24 m): cheap 56.6% / 58.6%, cheap grade A 59.6% / 61.5% (best so far),
  expensive 51.5% (no edge, info only), too_hard 48.5%. Every new flag
  points the right way. Data pushed to R2 (2026-12-03 18:16 UTC).

### 2b. NEXT: decision 4, sector models (plan given 2026-12-03, WAITING
for the user's OK on the plan and on two decisions)
Today: utilities on the plain DCF (39 of 91 too_hard: the formula calls a
regulated return "gruesome"); REITs / real estate / BDCs / asset
managers / brokers / consumer finance on peer multiples only
(`valuation.RELATIVE_ONLY`, against the method: multiples are checks);
banks / insurers on a basic excess-return model.
Plan (in this order): (1) utilities: rate-base model (earnings = regulated
assets x equity share x allowed ROE), quality judged vs the allowed
return; (2) REITs: DCF on AFFO (FFO - maintenance capex); (3) BDCs:
reported NAV adjusted for credit quality; (4) banks: through-the-cycle
ROE with average credit losses, capital above the target (FDIC data for
US banks) added; (5) insurers: 5-year combined ratio, underwriting
profit raises certainty, losses lower it; (6) asset managers / brokers:
owner-earnings DCF; (7) consumer finance: like banks; (8) control:
backtest + hand check of a few companies per sector.
DECISIONS for the user:
  A. REIT cap rates (no free reliable source): NAV only as a CHECK at the
     10-y Treasury + a fixed spread per property type; AFFO DCF is the
     main value (recommended).
  B. Utilities' allowed ROE (only in regulatory decisions, not in
     filings): estimate from the company's own 5-y ROE, clipped 8-11%
     (recommended), or read filings in January (~$0.3).

### 2c. Everything else still open
**January Claude budget (~$7.5-11):** decision 7 (~$4: insurance
receivables vs contingent accruals at PG&E, long-term part of
settlements at Chemours; re-read the notes with `contingent.py`); KPI
history for moat condition 4 (~$3.5-7): annual reports 10 years (~5
filings per company, ~$1.5-3) + earnings press releases (8-K ex. 99.1)
only for gaps, mostly software NRR (~$2-4); test 30 companies first;
code: `kpi.py` action `history` -> table `kpi_history`; then
`python -m scanner snapshot` + commit.
**Options from the user's links (2026-12-04, need OK):** a simple "Buffett
10-year check" (research_notes s. 11) and the expected annual return at
today's price vs the 10-y Treasury (s. 12), both shown next to the DCF
as information only.
**Later:** study of over-priced stocks ("expensive" has no edge; academic
leads: issuance, accruals, asset growth, low gross profitability); stage
4 technical (plan together); stage 5 macro (consensus before 2019 has no
source); stage 6 website; stage 7 automation, branch protection, Yahoo
from GitHub risk; stage 8 paper trading.
**Known limits:** Honda / Stellantis too_hard (decided); First Republic
not in the backtest (FDIC filer); ~54 foreign filers with stale
statements; no past consensus / contingent data in the backtest; control
checklist items 1-33 in CLAUDE.md.
**Reminders:** cancel EODHD Fundamentals by 2027-01-02; Claude budget
~$2.2 left for December.

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.2 left for December (contingent full run ~$4) | small |
| Cloudflare R2 | free plan | $0 expected |
