# Handoff for the next session (written 2026-12-07) — the ONLY current summary

Read this first, then CLAUDE.md (full project memory), then
**`docs/valuation_method.md` — THE VALUATION METHOD ("the Torah")**.

## !!! The valuation method document governs all valuation code !!!
`docs/valuation_method.md` (v4.3, Hebrew, APPROVED by the user 2026-12-02 / 03 / 04) defines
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
python -m pytest -q                        # 96 tests pass
python -m scanner analyze                  # "Valued ~2550 of 3100" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## 2. Where we stand (2026-12-07) — the ONE summary, START HERE

Hebrew version for the user: `docs/open_items_he.md`. The open items with
dates and reminders are in CLAUDE.md, section "פתוח לעתיד הקרוב" — show
them to the user when asked "what is open", and remind them of anything
whose date has come.

### 2a. Done (short)
- Method v3.0-v4.3 approved and built (owner-earnings DCF, bridge,
  quality, scenarios / certainty / decision, checks, sector models).
- 2026-12-07 (CLAUDE.md item 37, method v4.3, user approved items 2-6):
  warning "issuance + asset growth" (information only); P&C combined-
  ratio fallback only for pure P&C insurers, loss above 103% (web research
  on how combined ratios are defined); D&A completed from parts /
  impairment-inclusive tags / companies' own XBRL tags (`custom-da`,
  Rayonier fixed; 205 -> 34 missing); IFRS minority deducted (was never);
  total liabilities from assets (48 -> 4); revenue "partial tag" rule
  (Autohome, BlackRock, AmEx...); foreign filers: annualized year-to-date
  fallback, carve-out documents skipped, 6-K D&A sign; stale foreign
  filers 20 -> 11. Paid: one interim run ~$0.015. Tests 96.
- Backtest control rerun after these changes (old run kept as
  `bt_valuations_v42b`): cheap 57.0% / 58.8% (12 / 24 m), cheap A 59.8 / 62.5, banks cheap 69%, insurers 73%, utilities 54%, expensive 51.1%, too_hard 48.1% (v4.2: 57.1 / 59.0, A 59.8 / 62.6) - same picture; issuance warning: flagged rows beat the median 45.8% / 43.7% (12 / 24 m; n 13.9k) vs 52.6% / 53.1% for the other valued rows; stable (2012-18 46.0%, 2019-24 45.7%); expensive + flag 47.1% / 43.8%. Old run kept as bt_valuations_v42b.

### 2c. NEXT (user's order, 2026-12-07)
1. **Stage 5: news and macro** — explain the plan first, get the OK.
2. Stage 4 (technical) after that: the user has ideas and is still
   thinking (`docs/stage4_plan_he.md`).
3. Everything else with dates: CLAUDE.md "פתוח לעתיד הקרוב" (EODHD
   Fundamentals cancel by 2027-01-02; January Claude budget items).

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.1 left for December (2026-12-07 run ~$0.015) | small |
| Cloudflare R2 | free plan | $0 expected |
