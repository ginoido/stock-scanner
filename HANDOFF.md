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

## 2. Where we stand (2026-12-06 evening) — the ONE summary, START HERE

Hebrew version for the user: `docs/open_items_he.md` (same content). When
the user asks "what is open": show section 2c (open now, with the
proposals) and 2d (future), in Hebrew, short.

### 2a. Done (short)
- Method ("the Torah", `docs/valuation_method.md`) v3.0-v4.2 approved and
  built: owner-earnings DCF, full equity bridge, quality, scenarios /
  certainty / decision, checks, a model per sector (v4.1), v4.2.
- v4.2 (2026-12-06, CLAUDE.md item 35): no "cheap" for equity REITs; bank
  moat 0-5; FDIC name matching; P&C combined-ratio fallback (14 -> 45 of
  60); classification fixes (AMT / OUT / WY / VICI, bitcoin miners, CME /
  ICE); over-priced study (control only); stage 4 plan
  (`docs/stage4_plan_he.md`). Backtest v4.2: cheap 57.0% / 59.0% (12 /
  24 m), cheap A 59.9 / 62.7, banks cheap 69%, insurers 74% / 82%;
  expensive 51.2% (no edge), too_hard 48.1%.
- Same day, later (user: "fix everything that can be fixed"), CLAUDE.md
  item 36: FDIC capital 212 -> 230 of 241 US deposit-takers (small banks
  on the community bank leverage ratio report no CET1 -> RWA estimated;
  a "core name" pass; aliases SLM / BFH / HTH; "\ CA" suffix and "&" in
  names); total liabilities = (liabilities + equity) - equity when the
  Liabilities tag is missing (Rayonier); `config/sector_overrides.csv`
  (Safehold = equity REIT); RYN and SAFE are now equity REITs (fair, no
  cheap call for REITs); paid interim run `interim_d20261207` (22 6-Ks,
  actual $0.072): stale foreign filers 25 -> 20. Tests 90 pass.
- Explained to the user: the model is "strict" (median value ~30% under
  the price) by design — Buffett-style assumptions (WACC ~9%, growth <= 3%,
  excess returns fade) give ~13-20x profit vs a market at ~25x. Not a
  bug: "cheap" works in the backtest, "expensive" is information only.
- Backtest control rerun with the item-36 fixes (v4.2 run kept as
  `bt_valuations_v42a`): cheap 57.1% / 59.0%, cheap A 59.8 / 62.6, banks
  cheap 69%, expensive 51.1%, too_hard 48.1% — unchanged. Data pushed to
  R2 (2026-12-06 evening).

### 2c. OPEN NOW — with proposals for the next session
1. **Stage 4 (technical) plan** — 4 decisions in `docs/stage4_plan_he.md`.
   Proposal: horizons as listed; "today" = next close (real time in
   TradingView); ETFs SPY QQQ DIA IWM + 11 sector SPDRs + SMH XBI KRE;
   agreement shown as a flag only until the backtest shows value. Then
   build (~3 days, free).
2. **Warning "share issuance + asset growth"** (over-priced study: both
   in the worst fifth beat the median only 47.6% / 44.9%, stable before
   and after 2019). Proposal: add as an information warning (no value or
   certainty change), check it in the backtest. Needs the user's OK.
3. **20 stale foreign filers** — each a special case. Proposals (mostly
   free): TIMB extraction has no prior-year year-to-date -> retry with a
   prompt asking for the comparison column (~$0.01); WSE 12-month report
   to March 2026 = a fiscal year, should be used as FY (code: months 12
   handling); BBUC / HSLV changed fiscal year (period mapping); CGAU
   annual 2024 / 2025 missing (check its 20-F XBRL instance); NTB: the
   6-K picked was CIBC Caribbean's, find Butterfield's own; TGS / ELPC /
   ATHM / LKFT / SLGL / XNDU / AZUL / EMBJ / HUBG / TJGC: look at why
   (not found / months 0 / not newer); ASR, BEPC, IVA, NFGC, CSHR, RZLV
   rejected by the checks (justified, leave).
4. **48 companies without total liabilities** (46 general, mostly IFRS:
   SU, ERIC, WPP, VOD, TTE, SNY, BTI, EPD, PAA, CCJ...). Proposal: add
   `ifrs-full:EquityAndLiabilities` (and check EPD / PAA tags) to the
   collected SEC concepts (`config/sec_concepts.yaml`), re-collect SEC
   (free, ~15 min), then the item-36 fallback fills them.
5. **Rayonier D&A missing** (company-specific tag; `xbrl_instance` reads
   only us-gaap / ifrs). Proposal: for companies with no D&A, read the
   company's own D&A / depletion tag from the filing instance (free).
6. **P&C combined ratio**: slightly high for the 31 fallback insurers
   (corporate costs inside), 15 unknown. Proposal: leave (certainty
   effect only near 100%) or subtract a corporate-expense tag where
   tagged — check first how many cross 100% because of it.
7. Add to the CONTROL CHECKLIST (done in item 36): CBLR RWA density =
   median RWA / assets of reporting banks < $10B the same quarter.

### 2d. OPEN — FUTURE (later stages / after budgets reset)
**January Claude budget (~$7.5-11):** decision 7 (~$4: insurance
receivables vs contingent accruals at PG&E, long-term part of
settlements at Chemours; re-read with `contingent.py`); KPI history for
moat condition 4 and REIT occupancy (~$3.5-7; test 30 first; `kpi.py`
action `history` -> `kpi_history`) + refinancing at today's rates ->
backtest whether REITs may get "cheap" again.
**Stages (each only with the user's OK):** 4 technical; 5 news / macro
(consensus before 2019 has no source); 6 website; 7 automation,
Telegram, branch protection, Yahoo-from-GitHub risk; 8 paper trading.
**Known limits:** strict model (median ~-30%); backtest has no past
consensus / contingent data; Honda / Stellantis too_hard (decided);
First Republic not in the backtest; property type for REITs unknown;
control checklist items 1-36 in CLAUDE.md.
**Reminders:** cancel EODHD Fundamentals by 2027-01-02; Claude budget
December ~$2.1 left (this session spent ~$0.07; `state.json` claude
spend had been empty and now records $0.144 = estimate x2).

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.2 left for December (contingent full run ~$4) | small |
| Cloudflare R2 | free plan | $0 expected |
