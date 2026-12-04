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

## 8. Read 2026-12-02 (primary texts, see valuation_method.md for use)
- Owner's Manual: intrinsic value = "the discounted value of the cash that
  can be taken out of a business during its remaining life"; an estimate
  that changes with rates and forecasts; principles 7 (little debt), 9
  ($1 retained -> >= $1 value), 10 (issue stock only for full value).
- 1986 letter appendix: owner earnings (a)+(b)-(c), (c) "must be a guess";
  "cash flow" without (c) misleads; acquisition criteria (consistent
  earning power, good ROE with little or no debt, simple business...).
- 1987: Mr. Market. 1992: value and growth "joined at the hip"; growth
  helps only when incremental returns are enticing; margin of safety.
- 2007: moat, great / good / gruesome (See's, FlightSafety, airlines),
  options are expenses, pension return assumptions, reserves are guesses.
- 1977 Fortune: stocks as ~12% "equity coupon"; five ways to raise ROE;
  unfunded pensions as debt; inflation consumes reinvestment.
- 1984 Superinvestors: price vs value, margin of safety (bridge analogy).
- Secondary: Old School Value wrongly calls D&A "Greenwald's method";
  StableBread discounts at the 10-y Treasury with 50-70% margin; Dividend
  Line: value as a bad / base / good range; Wise Academy: 15-25% / 25-35%
  / 40%+ margins by stability; DeepValue: owner-earnings yield on price.

## 9. More primary texts (2026-12-02, for v3.0)
- 1979: primary test of management = high return on equity without undue
  leverage / accounting gimmickry, not EPS growth.
- 1983 appendix: economic goodwill = capitalized excess return on net
  tangible assets (See's 25% after tax); sources: consumer franchise,
  government franchise not profit-regulated, low-cost producer.
- 1984: retain earnings only if they earn high returns, else pay out.
- 1989: "cigar butt" approach foolish unless liquidating; "never is there
  just one cockroach in the kitchen".
- 1996: "Inevitables"; goal = rational price, understandable business,
  earnings virtually certain to be materially higher in 5, 10, 20 years.
- 2000: Aesop - three questions (how certain, when / how many, risk-free
  rate = long-term US bonds); precise numbers foolish, use a range; range
  usually too wide; yardsticks (P/E, P/B, yield, growth) only clues;
  growth can destroy value.
- 2014: Munger broke Buffett's cigar-butt habits.
- Munger, USC 1994: "Over the long term, it's hard for a stock to earn a
  much better return than the business which underlies it earns."

## 10. Research round 2026-12-03 (user: "how Buffett picks investments, not only valuation; then serious general sources")
Primary texts read (verbatim): Berkshire letters 1989, 1993, 1996, 2007, 2011; acquisition criteria (2001 annual report); FCIC interview 2010 (via transcript reports). Not reachable from this environment: Fortune 1999 / 2001 (fortune.com, money.cnn.com) and the partnership letters (ivey.uwo.ca) — taken from secondary reports, marked.

### Buffett / Munger (tier 1)
- **Four filters** (2007): "a) a business we understand; b) favorable long-term economics; c) able and trustworthy management; and d) a sensible price tag." "Our criterion of 'enduring' causes us to rule out companies in industries prone to rapid and continuous change ... it precludes investment certainty." A business needing a superstar manager "cannot be deemed great".
- **Acquisition criteria** (2001 AR, repeated yearly): large; "Demonstrated consistent earning power (future projections are of no interest to us, nor are 'turnaround' situations)"; "good returns on equity while employing little or no debt"; management in place; "Simple businesses (if there's lots of technology, we won't understand it)"; an offering price.
- **Risk** (1993): risk = "the possibility of loss or injury", not volatility / beta. The five factors of real risk: (1) certainty with which the long-term economics can be evaluated; (2) certainty with which management can be evaluated — ability to realize potential and to wisely employ cash flows; (3) certainty that management channels the rewards to shareholders rather than to itself; (4) the purchase price; (5) taxation and inflation (purchasing-power return). Concentration may decrease risk for the investor who knows businesses; the know-nothing investor should diversify (index).
- **Institutional imperative** (1989): resist change; projects / acquisitions soak up available funds; the leader's cravings get supporting studies; peers mindlessly imitated (expansion, acquisitions, pay). "far better to buy a wonderful company at a fair price than a fair company at a wonderful price"; "Time is the friend of the wonderful business, the enemy of the mediocre."
- **Buybacks** (2011): only when (1) ample funds for operating / liquidity needs and (2) "its stock is selling at a material discount to the company's intrinsic business value, conservatively calculated"; "Continuing shareholders are hurt unless shares are purchased below intrinsic value"; "what is smart at one price is dumb at another".
- **Pricing power** (FCIC, 26 May 2010): "The single most important decision in evaluating a business is pricing power"; "An extraordinary business does not require good management."
- **1996**: circle of competence; goal = rational price, easily understandable business, earnings "virtually certain to be materially higher five, ten and twenty years from now"; ten-year holding; look-through earnings (investees' retained earnings counted).
- **EBITDA** (2000, secondary): "References to EBITDA make us shudder"; CEOs predicting growth rates is "deceptive and dangerous" (secondary).
- **Market level** (Fortune 2001, secondary): total market value / GNP "probably the best single measure of where valuations stand"; ~70-80% attractive, near 200% "playing with fire"; limitations admitted.
- **Partnership era** (secondary): generals (undervalued), workouts (corporate events / arbitrage), controls.
- **Munger**: circle of competence, inversion, three baskets "yes / no / too tough" (Poor Charlie's Almanack, secondary).

### Serious general sources (tier 2)
- **Buffett's Alpha** (Frazzini, Kabiller, Pedersen, FAJ 2018, Graham & Dodd award): Berkshire's alpha disappears after controlling for betting-against-beta and quality-minus-junk: leverage (~1.7x, float) on cheap, safe, high-quality stocks.
- **Quality Minus Junk** (Asness, Frazzini, Pedersen, RAS 2019): quality = profitability, growth, safety, payout; quality stocks earn higher risk-adjusted returns in the US and 24 countries.
- **Graham** (Intelligent Investor ch. 14): defensive criteria — adequate size, strong finances, no deficit in 10 years, 20 years of dividends, EPS +1/3 over 10 years (3-y averages), P/E <= 15 on 3-y average earnings, P/B <= 1.5 (P/E x P/B <= 22.5).
- **Fisher** (1958): 15 qualitative points, "scuttlebutt" (not measurable from filings).
- **Lynch**: six categories (slow growers, stalwarts, fast growers, cyclicals, turnarounds, asset plays) — close to our life stages.
- **Greenblatt**: ROC = EBIT / (net working capital + net fixed assets) (tangible), earnings yield = EBIT / EV — good business at a cheap price; same idea as ours.
- **Klarman** (Margin of Safety 1991): price is the only source of extra return; margin protects against errors; cash as an option.
- **Marks** (Oaktree memos, "Risk Revisited" 2014): risk = permanent loss, not volatility; second-level thinking (what is already priced in); cycles.
- **Mauboussin** (Expectations Investing; The Base Rate Book 2016): start from what the price implies (reverse DCF), then test the implied growth against base rates; sustained very high growth is very rare.
- **McKinsey** (ROIC studies 2006 / 2013): high ROIC tends to persist (about half of > 20% companies stay high a decade later); low-ROIC companies often get acquired or fail; convergence is partial.
- **Damodaran**: "lazy" value screens (low P/E, P/B) stopped working; quality = excess return over the cost of capital.
- **Academic evidence** (for the later "expensive" study): accruals (Sloan 1996), net share issuance (Pontiff-Woodgate 2008), asset growth (Cooper-Gulen-Schill 2008), gross profitability (Novy-Marx 2013), Piotroski F-score (2000) — overpricing tends to sit in high issuance, high accruals, high asset growth, low profitability.

## 11. User's link (2026-12-04): Meritshot, "Warren Buffett Never Builds a DCF" (secondary, tier 3)
Claim: Buffett does not build formal spreadsheet DCFs (false precision,
terminal value 60-75% of value); he answers four questions in order
(understand the business; durable moat; trustworthy, able management;
price) and only buys "fat pitches". Methods named: owner earnings (1986
letter); margin of safety as business quality + reasonable price
(Coca-Cola 1988 at ~15x earnings, See's 1972 $25M on ~$4M earnings);
"back-of-the-envelope test": what will the business earn in 10 years,
and is today's price obviously less than that stream discounted at a
rate he is comfortable with — "mathematically equivalent to DCF, but
with wide bounds". Limits named: cyclicals at peaks, businesses in
transition, capital-deployment businesses (financials, infrastructure).
Check vs the Torah: already covered (four filters = principle 18, owner
earnings = step 3, ranges / scenarios / certainty / margin of safety =
steps 8-9; the method already rejected "Buffett uses only multiples").
Quote attributions in the article are not verified (the "key to
investing ... durability of that advantage" line is usually sourced to
Buffett's 1999 Fortune article, not the 1995 letter; the spreadsheet
quote was not found in a primary text). Possible addition (needs the
user's OK): show a simple "Buffett 10-year check" per company — owner
earnings in 10 years at a conservative growth x a conservative multiple
vs today's price — as information next to the DCF.

## 12. User's link (2026-12-04): The Investor's Podcast / BuffettsBooks, "Lesson 35: Warren Buffett DCF Intrinsic Value Calculator" (Preston Pysh & Stig Brodersen; secondary, tier 3; Walmart example from 2013)
Method: 10-year average free cash flow as "owner earnings"; short-term
growth from the 10-year net income CAGR (Walmart 9B -> 17B = 7.32%) for
~10 years; then perpetuity growth 2-3% ("simply the estimated
inflation"); a "generic 10%" discount rate = the return you require;
divide by shares; intrinsic value > price = bargain. Extra: solve for
the discount rate that equals today's price = "expected annual return"
(Walmart at $75.2 -> 7.76% a year). Also stresses: "estimates are exactly
what you get"; two people get two numbers.
Check vs the Torah: same skeleton as our DCF (10 explicit years +
terminal, g <= 3%). Ours is stricter where Buffett is: owner earnings
with MAINTENANCE capex only (they use total FCF averaged); growth must be
paid for with reinvestment at RONIC (1992 letter; their growth is free);
normalized margins and scenarios instead of one point. Their "required
return" (10%) is close to our WACC (~9% median).
Useful addition (needs the user's OK): show per company the EXPECTED
ANNUAL RETURN at today's price (the discount rate that makes our base
DCF equal the price), next to the 10-year Treasury — Buffett compares a
business's return with long government bonds (Aesop 2000). Information
only; fits with the "Buffett 10-year check" of section 11.

## 13. User's link (2026-12-04): deepvalue.co.il, Hebrew translation of Buffett's 1994 letter ("intrinsic value vs book value"; primary text in translation)
Points: book value is easy but of limited use, intrinsic value ("the
discounted value of the cash that can be taken out of a business during
its remaining life") is what counts, subjective and moving with
forecasts and rates; college-education example = discounted EXCESS
earnings over the no-degree alternative (economic goodwill, as in 1983);
Scott Fetzer: paid $315.2M for $172.6M book value, earnings doubled
while book value fell because earnings were paid out — ROE became
extraordinary; amortization of the purchase premium "is not an economic
cost"; managers must judge every acquisition / buyback by intrinsic
value PER SHARE, not by EPS accretion; most large acquisitions transfer
value from the acquirer's owners; "all the other kids have one".
Check vs the Torah: all covered — principle 1 (definition), step 2
(acquired amortization added back), principle 13 / excess-return checks
(economic goodwill), step 4 red flags (failed acquisitions, buybacks
judged by outcome), book value only as a check (step 8). No change.
