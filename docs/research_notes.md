# Valuation method: research notes (2026-12-02)

Input for `docs/valuation_method.md`. The user also uploads articles on
Warren Buffett's method; those are added below when they arrive.
Secondary summaries are marked as such; primary texts (Berkshire letters,
Damodaran's own pages, McKinsey's book) win where they differ.

## 1. Warren Buffett
- **Owner earnings** (1986 Berkshire letter, appendix; the Scott Fetzer
  example): reported earnings + depreciation, depletion, amortization and
  other non-cash charges - the average annual capital spending needed to
  keep the business's competitive position and unit volume (+ extra working
  capital if needed). Buffett: the capex part "must be a guess". GAAP
  earnings overstate owner earnings when maintenance capex > D&A.
  Greenwald's way to estimate maintenance capex: PP&E / sales ratio over 5
  years x the change in sales = growth capex; the rest is maintenance.
  Sources: Wikipedia "Owner earnings" (secondary); 1986 letter at
  berkshirehathaway.com (primary, to read).
- **Intrinsic value** = discounted value of the cash that can be taken out
  of a business during its remaining life (Owner's Manual; exact wording
  to confirm from the primary text).
- **Criteria for a business** (1976 / 1983 / 1987 / 1995 letters; secondary
  summaries Morningstar, Motley Fool):
  1. A business he can understand (circle of competence).
  2. Favorable long-term economics: a durable competitive advantage
     ("moat"); a moat that must be rebuilt all the time is no moat.
  3. High return on equity / on capital with little or no debt (debt can
     inflate EPS and ROE).
  4. Predictable, consistent earnings / cash flow.
  5. Able to reinvest at high returns (or returns cash).
  6. Able and honest management (candor; Capital Cities 1987).
  7. A sensible price: margin of safety (Graham) - buy well below
     intrinsic value; the margin needed depends on how well the business
     is understood.

## 2. Damodaran (NYU Stern)
- Every number needs a story and every story a number ("Narrative and
  Numbers"). Steps: story -> test it (possible, plausible, probable) ->
  value drivers (market size, share, revenue, margins, reinvestment,
  risk) -> DCF -> feedback from people who know the business.
- Keep the model parsimonious; do not obsess over the discount rate.
- Sources: CFA Enterprising Investor 2014 / 2022 (interviews),
  pages.stern.nyu.edu slides ("From Stories to Numbers").

## 3. McKinsey "Valuation" (Koller, Goedhart, Wessels, 7th ed. 2020)
- Value comes from growth AND return on invested capital (ROIC) above the
  cost of capital. Key value driver formula:
  Value = NOPAT(next year) x (1 - g / ROIC) / (WACC - g).
  If ROIC = WACC, growth adds no value. When ROIC is low, raising ROIC
  creates more value than growth.
- Caveat: a steady-state simplification (Stockholm School of Economics
  technical note).
- Sources: mckinsey.com explainer "How are companies valued?", "Balancing
  ROIC and growth to build value".

## 4. Greenwald (Columbia) - three layers of value
- Asset value (reproduction cost) -> earnings power value (EPV =
  sustainable adjusted earnings / cost of capital, no growth) -> value of
  growth (only counts inside a franchise / competitive advantage).
- Franchise value = EPV - asset value; EPV ~ asset value means no moat.
- Critique: EPV is a no-growth DCF, sensitive to the discount rate.
- Sources: Columbia Business School, Kellogg lecture notes, GuruFocus.

## 5. From enterprise value to equity value (the bridge)
- Equity = enterprise value - debt - preferred equity - minority interest
  - unfunded pensions / OPEB - leases (if not in cash flow) + cash and
  non-operating assets. Debt-like items need judgment.
- Off-balance-sheet obligations: the SEC requires them in MD&A (contractual
  obligations, guarantees, contingent liabilities) -> source for purchase
  commitments, guarantees, lawsuits.
- Still to research: employee options / warrants (treasury stock method),
  contingent liabilities, purchase commitments as debt-like items.
- Sources: Wall Street Prep, Ankura, Hebbia (secondary); SEC rule 2003.

## 6. Signals beyond the statements (research evidence)
- Insider purchases: informative, sales mostly not. Lakonishok & Lee 2001:
  purchase portfolios ~0.4% a month abnormal (secondary summary), stronger
  in small companies. Cohen, Malloy & Pomorski 2012 (NBER w16454):
  "opportunistic" (non-routine) insider trades ~0.8% a month, routine ones
  ~0. Data: SEC Form 4 (we have it since 2009).

## 7. Still to research before writing the method
- Primary Berkshire texts (1986 appendix, Owner's Manual).
- CFA curriculum: equity valuation (DDM, FCFE / FCFF, residual income,
  multiples) and when each fits.
- Sector methods (banks, insurers, REITs, E&P, biotech, utilities).
- Macro in valuation: rates, inflation, cycle; regulation / policy risk
  as scenarios with probabilities.
- Quality / accounting red flags (accruals, Beneish), short interest.
