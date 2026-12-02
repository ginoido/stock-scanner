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

## 2b. Night of 2026-12-02: the method's build order 7.1-7.6 is DONE
Owner-earnings DCF, full bridge (incl. contingent liabilities from the
notes, tax at the paid share), quality, scenarios / certainty / decision,
checks, control (backtest rerun: NEW "cheap" beats the median stock 56% at
12m / 58% at 24m vs 52 / 53% for the old method; "expensive" has no edge).
Simple Hebrew list of everything open for the user: `docs/open_items_he.md`.
A one-time follow-up is scheduled for 2026-12-03 00:20 UTC to finish the
EODHD download (4,313 codes left).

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
