# CONTROL CHECKLIST — to verify in the method's control step (part 7.6)

(Moved out of CLAUDE.md on 2026-12-07, unchanged. Add new items here.)
User's rule (2026-12-02): every judgment call / threshold / assumption that
can only be judged when everything is built goes HERE, so the control step
checks each one (backtest as control + 20 hand-checked companies). Add to
this list in the same session whenever such a choice is made.
1. Whole-market level: median upside ~-28% (strict DCF ~13-20x NOPAT vs
   market ~25x). Does "expensive" by the method predict weak returns?
   USER 2026-12-07: keep the strict (Buffett) valuation for now; in the
   system's control / testing step consider loosening the checks a bit.
2. v3.1 "building ahead": thresholds capex > 1.5x depreciation and PP&E /
   sales up > 10% over 3 years (`owner.BUILD_AHEAD_*`); check false
   positives / negatives (255 companies on 2026-12-02; AMZN not caught).
3. v3.1 structural margins: 3 years above the 10-y median, >= 5 years of
   history (`owner.STRUCTURAL_*`); is the 3-y level too optimistic?
4. Depreciation-only D&A detection: floors 3% of gross / 5% of net PP&E
   (MDT uncertain: no gross PP&E).
5. Inflation factor for old asset-heavy plants: constant 2.5%, asset
   heavy = net PP&E > 15% of assets, age = accumulated / annual dep.
6. Provisional moat score: condition 1 FIXED 2026-12-03 — each year's
   ROIC vs that year's WACC (today's WACC moved by the change in the
   10-y Treasury yield since then, `owner._rf_at`; ERP / beta held at
   today's; 91 companies +1 point); condition 4 still uses today's KPI
   only (KPI history would need paid reading of old filings); 80% /
   3-point / 3% thresholds.
7. RONIC: historical capped at 50%, floored at WACC; long-run share of
   the gap 50% / 25% / 0% by moat; "grew without capital" = 50%.
8. Growth investment charged on every NOPAT rise (also margin recovery),
   none released when NOPAT falls (conservative choice). MEASURED in 7.6
   (consistency): WACC +1 pt lowers the value for 99.5% (median -15%);
   growth +1 pt raises it for 98% (median +3.6%); 32 companies FALL with
   more growth (median -1%, worst -21%) because of this asymmetry when
   RONIC = WACC.
9. Tax: 3-y median effective rate clipped 15-30%, default 21%.
10. Scenario definitions (bad: half growth, q25 margins, all capex,
    WACC+1%, RONIC = WACC; good: +2% growth, q75 margins, WACC-0.5%).
11. CHECKED 2026-12-02: 401 companies with no value ("no normalized
    profit"): sample of 20 = real losses (PLUG, BNTX, RGTI, QBTS...);
    data gaps small (EBIT missing 6, operating income missing 16). OPEN ->
    part 7.3: 110 of them are profitable NOW but loss-making on the 10-y
    median (BILL, WK, YEXT, SITM) — life-cycle stage 3 ("operating
    leverage", valued on future margins) is the method's answer.
12. Model views from before: GM / Toyota cheap, oil majors, TSLA.
13. Bridge (part 7.2): operating cash = 2% of sales; minority by its
    profit share (v3.2; NCI income tag, share clipped 0-90%), else book x
    P/B clipped 0.5-10; pension deficit x (1 - normal tax),
    OPEB not separate; investees / long-term investments at book (risk of
    double counting where investee income is inside EBIT); preferred at
    liquidation value else carrying value.
14. Dilution: options by treasury method, RSUs in full, USD statements
    only; a count > 25% of shares is dropped as a likely unit error
    (`dilution_suspect`); annual-only items carried up to 4 periods;
    convertibles NOT included yet.
16. FIXED 2026-12-02: 44 companies tag a combined pension + retiree-health
    liability AND the retiree-health part apart (318 company-periods) ->
    the separate OPEB tag is ignored under a combined tag
    (`analysis.pension_tag_combined`). Still: IFRS = net defined-benefit
    liability only.
17. Investments excluded when the company has insurance / deposit
    liabilities (policy_liabilities, claims_reserve, deposits) or no
    operating-income line (EBIT from pre-tax income already holds their
    income: GE). MEASURED 2026-12-02: 498 dcf companies add investments,
    77 > 10% of EV, 31 > 25%. FIXED 2026-12-02: `scanner/equity_income.py`
    (`python -m scanner equity-income`, free) reads each company's XBRL
    calculation tree (_cal.xml, or the .xsd where newer filings embed it)
    and checks whether investee income is a descendant of operating
    income -> table `equity_income_position`: 620 companies, inside 23
    (TAP, SBUX, MPC, CARR, QSR, MPLX...), outside 391, not in the
    calculation 202, no linkbase 4. Inside -> investees not added again
    (only securities beyond them). Re-run it when annual reports change.
18. Contingent liabilities (contingent.py): accrued amounts subtracted in
    every case, incl. uncertain tax positions (META $11.2B, AMZN, NVDA).
    MEASURED 2026-12-02 (user asked to check how much is really paid):
    ASC 740 roll-forward tags (settlements / statute lapses / prior-year
    decreases, annual reports since 2016, `analysis.tax_paid_share`):
    1,722 companies; amount-weighted 39% of closed tax reserves was PAID,
    company median 10% (INTC 83%, GOOGL 64%, META 42%, AAPL 34%, MSFT
    29%, IBM 13%). v3.3 APPROVED and ON 2026-12-02 (`owner.TAX_PAID_SHARE_RULE`): tax contingencies at the company's own paid share
    (>= 3 years of roll-forward, else the market's 39%), the full amount
    only in the bad case; effect small (30 companies > 1 pp; only 257
    companies have tax items from the notes). Settlement amounts are
    reserve reductions, close to but not exactly cash paid.
    Other contingency notes: the bad case adds
    the high end of "reasonably possible" losses, judgments under appeal
    (META AMI EUR 542M) and third-party guarantees. Passage selection
    (heading + claim words near money, 60k chars) may still miss matters;
    test hand check 13/15 right. CHECKED 2026-12-03: PCG's two $243M
    accruals are two real fires (Dixie, Mosquito) — the dedup rule had
    DROPPED one; now only the same matter + amount + sentence is a
    duplicate (PCG $1.65B -> $1.89B). CC: only the current $99M of a
    $270M-NPV settlement was read (long-term part elsewhere, ~$170M low;
    needs a re-read, paid). OPEN (method, user to decide): insurance
    receivables recognised for the same matter (PCG $521M Dixie, $363M
    Mosquito) are not netted against the accruals.
19. Contingent build rules: a "total" absorbs same-kind items it covers
    only if its label says total / aggregate / all sites / provision for
    legal cases; business provisions filtered by words (sales deduction,
    rebate, product return, chargeback, statutory discount, warranty
    reserve). Reserves against receivables (FCX Cerro Verde $179M) may be
    counted as a liability (not filterable).
20. Dilution: the larger of our option / RSU / convertible count and the
    reported diluted - basic share gap (GAAP drops anti-dilutive shares
    in loss years); in-the-money convertible debt stays in debt when the
    dilution comes from the reported gap (slightly conservative).
21. Quality thresholds (part 7.3): great = median ROIC > 20% and > WACC
    in 80% of years; good = > WACC + 3 pts; gruesome = losses in >= 2 of
    5 years (GAAP net income, one-off write-offs included) or ROIC < WACC
    with capital growing faster than NOPAT — regulated utilities (NEE,
    NGG) land in gruesome by the formula; red flags: auditor change counts
    routine rotations (308), share growth > 3% counts stock-paid
    acquisitions (811); dollar test needs a 5-year-old market cap from
    the backtest panel (954 unknown); life stage rules (revenue < $100M
    for start-up, margin +2 pts for stage 3, payout > 10% of profit).
22. Stage 3 valued on the margin already reached (no further rise): the
    method says "future margins" without a formula; this is the
    conservative reading (319 companies in stage 3; +42 valued).
23. Scenario / decision choices (part 7.4): recession drop 30% / 20% and
    trough = 10-y minimum margin; raise-or-fail probabilities by Z''
    (10 / 20 / 30%) and value (half the base or 0); base weight floor 10%;
    certainty: data-warning list (capex / cash flow estimated, stale
    report, debt from text / stale, lease payments estimated, interest
    replaced), leverage_driven counted as a red flag (-10), unknown short
    history counted like "other" (-10) plus short history (-15);
    needs_review -> too_hard. Grade A is common (1,007 of 2,527 valued):
    the bad / good spread is narrow for stable companies — check whether
    A-grade calls are really more reliable in the backtest.
24. Companies profitable now, buying back shares, but loss-making on the
    10-year median (BILL-type) are stage 4 by the payout rule and get no
    value; the method's stage definitions overlap here.
25. Checks (7.5): EPV warning at 3x with -10 certainty (the method says
    "lowers certainty" without a number); own-history band +-1 sd over
    >= 36 monthly points; reverse-DCF ranges growth -10%..40%, margin
    0.5%..90%; tangible equity as reproduction cost (no asset
    adjustments).
26. FIXED in 7.6 (20-company check vs EODHD's independent figures):
    the total-debt item took the FIRST tag in order, so Realty Income had
    $1.5B instead of $28B (LongTermDebt = one $37M loan, NotesPayable =
    $26.5B); now `pick: largest` for long_term_debt_total: 27 companies
    corrected, all upward (O, KIM, MAA, FR, UHAL 0 -> $8.2B, RF, FLG...;
    ETSY $3.0B -> $4.3B to verify). Other gaps in the 20-company check
    were explained: captive arms (CAT, GM), insurers' investments, TSM in
    TWD at EODHD, leases counted differently, real one-offs (CHTR Q3 2026
    operating loss $3.5B, MRK acquired R&D). NVIDIA's latest quarter
    (Oct 2026) is not in our data: we use filed 10-Qs, not earnings
    press releases (8-K) — data lags results by a few weeks.
28. FIXED 2026-12-03 (user: "close all open ends"): (a) current debt
    counted twice — `fundamentals.stock_wide` carried each balance-sheet
    item up to 3 quarters on its own, so a 6-K / 10-Q with current
    borrowings got the annual short-term borrowings added again (GSK:
    $34.3B -> $30.3B, ~= GBP 23.7B as printed); now the two current-debt
    lines move as a pair (`DEBT_GROUP`); long-term debt still carried
    (T-Mobile / Con Edison tag it only yearly — a first, wider group rule
    broke them and was narrowed). (b) Etsy: DebtLongtermAndShortterm
    CombinedAmount was in the long-term list, short-term borrowings added
    on top ($4.3B vs $3.0B) -> own item `debt_combined_total`, total debt =
    max(combined, long-term + short-term) (`metrics.total_debt`). 116
    companies' debt moved > 5% (89 down, mostly -8..-13%; XOM now $34.25B =
    EODHD's figure; HON $16.6B -> $28.7B). (c) EODHD CIKs
    (`backtest.merge_eodhd_ciks`, `python -m scanner backtest eodhd-ciks`):
    191 disagreements — keep our SEC-ticker matches (EODHD often holds a
    predecessor CIK: APA, Six Flags), elsewhere the CIK whose XBRL
    filing span best fits the trading span wins (12 changed); 615 of the
    1,960 unmatched codes added (the rest fail the span check / no XBRL).
    Backtest rerun with them (sec, fundamentals, panel, run, calibrate):
    5,073 companies 2012-2024; cheap 56.0% / 57.8% (12 / 24 m), grade A
    58.1% / 60.1%, expensive 50.4%, too_hard 48.2% — same picture.
    (d) Closed, no change needed: the 48 IFRS filers without lease-payment
    figures — the owner-earnings DCF uses EBIT (after right-of-use
    depreciation) with leases in debt, so lease payments are no longer
    used; Telus (too_hard: debt vs thin cash flow — model view); ADT
    (maintenance = depreciation 0.74B > tagged capex 0.19B, conservative).
27. 20-company decision review (7.6): DAL counts as "great" (10-y median
    ROIC 21%) although Buffett calls airlines gruesome — tangible invested
    capital leaves out the leased fleet (operating leases), inflating
    ROIC for lease-heavy businesses; consider adding capitalized operating
    leases to invested capital. MRK value $116B vs $351B: acquired R&D
    write-offs depress its margins; check the normalization. CHTR / AXON
    too_hard (debt, losses) — consistent with the method.
29. v3.4 (2026-12-03) choices to control: operating-lease capital for the
    quality ROIC (US GAAP OperatingLeaseLiability; before 2019 the first
    known lease / sales ratio; interest = 10-y Treasury + 2%,
    `owner.LEASE_SPREAD`): DAL great -> good, 83 business types moved;
    newly-profitable stage 3 (10-y median margin <= 0, margin +2 pts,
    any payout): 73 companies 4 -> 3, ~27 valued again (BILL, WK, YEXT);
    acquired IPR&D: only the part above the company's 10-y median share
    of revenue added back (`analysis.add_back_acquired_ipr_d`, tags
    ResearchAndDevelopmentAssetAcquiredOtherThanThroughBusinessCombination
    WrittenOff / ResearchAndDevelopmentInProcess, Pfizer-type R&D excl.
    acquired), the added part becomes capital for 10 years; interest
    cover < 1.5x after refinancing fails the stress test
    (`owner.INTEREST_COVER_MIN`; profit = max(TTM, 3-y margin x sales);
    rate = 10-y + synthetic-rating spread from that profit vs interest
    paid; skipped when cash >= debt, financials, utilities, REITs):
    287 fail; stale foreign filers from EODHD (`eodhd_interim.py`,
    table sec_facts_eodhd, warning statements_from_eodhd = data warning):
    35 of 52 updated, 17 not (no EODHD data / not newer / failed checks).
    "expensive" = information only (`decision.actionable` = cheap only).
30. Threshold control (decision 12, `scanner/threshold_check.py`,
    `python -m scanner threshold-check`): every 3rd month 2012-2024,
    variants build-ahead off / 2x, structural margin off, RONIC shares
    strict / loose, milder recession; table `threshold_check`. CONTROL
    ONLY (user: the backtest never tunes the method). RESULT 2026-12-03:
    cheap beat 56.5% in base and 56.5-56.7% in every variant -> none of
    these thresholds is clearly wrong; kept. v3.4 backtest: cheap 56.1% /
    58.4% (12 / 24 m), grade A 58.0% / 60.3%, expensive 51.2%, too_hard
    48.5% (same as v3.3). The 72 companies that failed SEC 429 in that
    run were fetched 2026-12-03 (`python -m scanner backtest sec-missing`,
    adds only companies missing from the *_bt tables) and the backtest
    rerun (old run kept as bt_valuations_v34a).
31. Moat condition 4 from RPO (2026-12-03, free): remaining performance
    obligations / revenue > 1 (`owner.RPO_MIN`) in the latest year AND in
    each of the last 3 yearly observations when >= 3 are tagged (same
    "lasting" idea as the method's 3 years of same-store sales; RPO is
    tagged only since 2018). RPO counts multi-year contracts (Boeing,
    software subscriptions) — check that long-contract businesses without
    real customer loyalty are not over-rewarded. KPI history (paid,
    January plan, `docs/open_items_he.md`) would complete condition 4. RESULT
    2026-12-03: RPO known for 831 companies (IFRS tag works: ASML, SAP),
    lasting > 1x for 155 (MSFT, ORCL, CRM, LMT, RTX, BA, GE, NOW, SNPS,
    WMB, KMI, SNDK...); condition-4 point now 249 companies. Backtest
    unchanged (cheap 56.1% / 58.5%).
32. Backtest unmatched codes (2026-12-03): of the 1,345, 318 stopped
    trading before 2012; most others are warrants / units / SPACs / funds,
    local foreign lines (Kuwait, Russia, Philippines) or EODHD junk prices
    (e.g. "$41,200" a share, prices carried years past a delisting). A
    looser name search (difflib >= 0.85 vs XBRL filer names, >= 180 days
    overlap with the real trading days) + hand check: 54 right matches,
    22 already in the backtest under a later ticker (Tupperware, Conn's,
    Luminar...), 32 added (`config/bt_cik_manual.csv`, `python -m scanner
    backtest manual-ciks`; how = "manual"): CoreSite, Trulia, ETP, Saks,
    Corinthian, Noranda, StoneMor, Southern Union, Vectren... 18 of them
    reach the rankable backtest. Results unchanged: cheap 56.2% / 58.5%,
    grade A 58.1% / 60.5%, expensive 51.1%, too_hard 48.5%. Not fixable:
    First Republic (filed with the FDIC, no SEC XBRL). Remaining 1,313
    unmatched = closed as "not a usable US common stock".
33. v4.0 "how Buffett selects" (2026-12-03, `scanner/selection.py`,
    tables `industry_mortality` / `growth_base_rates` built by `python -m
    scanner backtest selection-tables` from all backtest statements, dead
    companies included, point in time; FRED GDP + NCBEILQ027S added).
    Judgment calls to control: mortality = revenue < 50% of 5 years ago or
    stopped trading below half the price (5 years, not 10: data from 2009;
    revenue halving also catches spin-offs / divestitures), top quarter of
    sub-industries with >= 10 companies (today: pharma_biotech 21%,
    consumer_finance, internet, retail, it_services...; 679 companies);
    NOPAT drop > 25% in >= 3 of 10 years, 2020 skipped, cyclicals not
    tested (250); growth above the 90th percentile of realised 5-y revenue
    CAGR by size (p90: 59% / 25% / 19% / 14% / 12% for < $250M / < $1B /
    < $5B / < $25B / larger; 166 companies incl. NVDA, MSFT, GOOGL, LLY —
    consensus growth for mega caps is rare by base rates); buyback flag vs
    our own "expensive" call (a price > value test flagged 945 companies
    because of item 1; now 396, still AAPL / NVDA / WMT — our strict DCF);
    impairments / (goodwill + intangibles) > 20% over 5 y (368; the tag
    includes asset impairments); stock pay > 20% of NOPAT 3 y (509);
    pricing power: gross-margin fall > 2 pts in a CPI > 4% year (2021-23
    in the data; before 2021 only stability applies). Buffett indicator
    (Z.1 equities / GDP) 251% (2026-04) — information only.
    Today after v4.0: cheap 164, grade A 600, too_hard 773 (when part 7.4
    was built: cheap 203, A 1,007, too_hard 564 — other changes since too).
    BACKTEST v4.0 (control, 2012-2024, beat the median stock 12 / 24 m;
    v3.4 run kept as bt_valuations_v34d): cheap 56.4% / 58.5% (n 15,676;
    was 56.2 / 58.5, n 18,054), cheap grade A 59.1% / 61.1% (was 58.1 /
    60.5), expensive 51.4%, too_hard 48.5% (n 24k -> 39k). Each new flag
    vs the rest (12 m): fast-changing industry 50.3 vs 52.2, inconsistent
    earnings 51.3 vs 52.0, growth above base rate 51.1 vs 52.1, failed
    acquisitions 50.3 vs 52.2, heavy stock pay 50.5 vs 52.3 — all in the
    expected direction; buyback-above-value 54.1 vs 51.7 = OPPOSITE: it
    leans on our "expensive" call, which has no edge (quality compounders
    buy back while our strict DCF calls them expensive). DECIDED by the
    user 2026-12-03: measure buybacks by their OUTCOME instead, prices
    only: buybacks of the 5 fiscal years ending >= 3 years ago, each at
    its year's average price; flag when 3 years later the shares bought
    are worth < 75% of the price paid (dollar-weighted) and buybacks >= 2%
    of market cap (`selection.BUYBACK_*`). Today 148 flagged of 1,656
    measured (BA 0.59, DAL, UAL, NKE, CHTR, DG, JD, ILMN, GPN, FTI 0.37);
    AAPL 2.4x, NVDA 8x, MSFT 2.0x, WMT 1.9x not flagged. Judgment: 3-year
    lag, 75% line, absolute price (market moves included).
    BACKTEST with the outcome rule (control; previous run kept as
    bt_valuations_v40a): flagged stocks beat the median 48.1% (12 m) /
    45.9% (24 m) vs 52.1% / 52.4% for the rest -> now the RIGHT direction
    (was 54.1% opposite); cheap 56.6% / 58.6%, cheap grade A 59.6% /
    61.5%, expensive 51.5%, too_hard 48.5%. Data pushed to R2.
34. v4.1 sector models (approved 2026-12-04, `scanner/sector_models.py`;
    user: "every sector is different"). Judgment calls to control:
    regulated utility = regulatory assets + liabilities > 3% of assets
    (else `utility_merchant`, cyclical DCF); allowed ROE = own 5-y median
    NI / (equity - goodwill) clipped 8-11% (decision B, no regulatory
    filings read); rate-base growth = 5-y net PP&E CAGR 0-8%; bad case
    ROE -1 pt; utility quality "good" if earned ROE >= 7%, never "great".
    REIT: equity REIT = real estate (or PP&E) > 20% of assets, else
    mortgage REIT (lender; NaN real estate + liabilities > 70%); AFFO =
    FFO - 1/3 of D&A (no uniform recurring-capex tag); AFFO normalized as
    3-y median AFFO margin x revenue; growth 0-6% fading to 2.5%; return
    on new money max(Ke, AFFO / undepreciated equity) capped 20%; NAV
    check at 10-y + 2 pts for every property type (decision A; no
    property-type data). Lender = deposits, liabilities > 80% or loans >
    30% of assets (in consumer finance / brokers / financial other; Morgan
    Stanley, Goldman, Schwab, Ameriprise, Apollo land here); loss rate =
    mean provision / loans over all years since 2009 (>= 5); excess
    capital from FDIC by name match (Tier 1 = leverage ratio x assets,
    RWA = Tier 1 / CET1 ratio; capped 30% of equity; foreign banks none);
    ROE clipped 0-25%; excess ROE fades by moat like RONIC (owner.
    RONIC_SHARES) — the moat score is ROIC-based and means little for
    banks. Insurers: P&C ROE without the year's loss-ratio deviation from
    its 5-y mean; combined ratio needs claims + DAC amortization + other
    underwriting tags (coverage partial); combined > 100% -10, adverse
    development in 2 of 3 years -5. BDC: value = NAV x (1 - h), h = half
    of (1 - fair value / cost); NAV per share -10% in 3 y -10. Stress
    test (interest cover) now also for utilities / REITs. Extras
    (information): expected return = solved discount rate (DCF: WACC ->
    equity return; sector: Ke); Buffett 10-year check = normalized owner
    earnings after interest x (1+g)^10 x 15 + 10 years of earnings, g =
    10-y net-income CAGR clipped 0-10%.
    Also changed with v4.1 (2026-12-04): `analysis.fill_parent_equity`
    (117 companies tag only equity incl. NCI: PPL, PSEG -> equity = total
    - minority, also in the backtest); regulated utility also when the
    PublicUtilities PP&E tag > 50% of assets (Southern tags regulatory
    assets only by dimension); stress test: regulated utilities and
    lenders / insurers / BDCs not tested, REITs on EBITDA and AFFO; excess
    ROE of lenders / insurers fades by moat (step 6); REIT growth -5..6%
    (as the general DCF). New SEC line items (re-collected 2026-12-04,
    today + backtest): regulatory_assets / _liabilities (70 companies),
    utility_ppe_net, claims_pc, claims_prior_years (55), dac_amortization
    (93), other_underwriting_expense (89), premiums_written,
    nav_per_share, investments_fair_value / _cost (BDC).
    TODAY after v4.1 (rf 5.06%): valued 2,510; cheap 92, fair 874,
    expensive 806, too_hard 738, no_value 590; grade A 900. Regulated
    utilities 55 (median upside -34%, all good, 48 grade A); REITs 104
    (median -36%); lenders 337; P&C insurers 60, life 21; BDCs 18.
    BACKTEST v4.1 (control, 2012-2024; v4.0 run kept as
    bt_valuations_v40b, first v4.1 run as bt_valuations_v41a): all cheap
    56.1% / 57.6% (12 / 24 m; v4.0 56.5 / 57.9, n 17.5k -> 12.6k), cheap
    A 58.2 / 60.2 (59.7 / 61.3); companies without a sector model
    unchanged (cheap 53.7 / 55.1). On the sector companies (same rows):
    cheap 63.4% / 64.9% (v4.0 60.5 / 62.2, n 7.4k -> 3.1k); banks cheap
    69% / 69% (n 1.5k), insurers cheap 73% / 82% (n 700), utilities cheap
    53% / 63% (n 283), BDC too few. OPEN (user to decide): REIT "cheap"
    has NO edge — 44% / 37% (n 644) vs REIT fair 47%; old peer multiples
    47% too; REITs lagged as a group 2012-24; the cheap ones are malls /
    offices / hotels in decline (CBL, Washington Prime, Macerich,
    Brandywine, SITE). Negative growth did not fix it (prices fell with
    rates and property values, not revenue). Ideas (method change, need
    OK): occupancy trend (KPI, January budget), refinancing at today's
    rates for the next maturities, property-type risk (needs property
    type data), or no "cheap" call for REITs until then (certainty).
35. v4.2 (approved 2026-12-06, user: "approve the proposals, do all that
    is free"). (a) Equity REITs get no "cheap" call (`decision.decide`,
    reason "no cheap call for REITs until occupancy / refinancing data")
    — today CPT, DEI, GLPI, VICI held. (b) Bank moat 0-5
    (`sector_models.bank_moat`, column bank_moat_score; drives the
    excess-ROE fade and the "wonderful" relief for lenders): ROE > today's
    Ke in >= 80% of years since 2009 (>= 5), ROE sd < 4 pts, 3-y deposit
    cost in the cheapest third, 3-y efficiency ratio in the best third,
    cycle loss rate <= median; judgment: thirds are cross-sectional each
    month; today's Ke for all past years. Today: 0 102, 1 92, 2 91, 3 37,
    4 11, 5 4. (c) FDIC matching by `bank_key` (abbreviations, word order)
    per holding company, banks' assets 30-115% of the company's, one
    holding company of the name must fit (0.85-1.1 if several): US
    deposit-takers with FDIC capital 153 -> 212 of 241; foreign groups
    with a small US bank (TD, RY, HSBC, SAN, BCS, UBS...) no longer get
    excess capital (correct: group capital is not the US sub's). (d) P&C
    combined ratio fallback = (BenefitsLossesAndExpenses - interest) /
    premiums when premiums >= 70% of revenue (new line item
    benefits_losses_expenses; re-collected today + backtest): known 14 ->
    45 of 60; > 100%: 13 (LMND, CNA, HMN, HIPO, WTM, AIZ, MCY...);
    slightly high (corporate costs inside). (e) Classification fixes found
    in the hand check: towers / billboards / timber / gaming REITs (AMT,
    OUT, WY, VICI) were "mortgage REITs" -> equity REIT when D&A > 1% of
    assets or liabilities < 60% (`PROPERTY_DA_MIN`); still mortgage: RYN
    (no tags), SAFE (ground leases, 66% levered); bitcoin miners (WULF,
    CIFR, CORZ, HUT, KEEL) were lenders through convertible debt -> high
    liabilities count only with D&A <= 1.05% of assets
    (`LENDER_DA_MAX`); exchanges CME / ICE (Yahoo industry "Financial Data
    & Stock Exchanges": members' margin is not their debt) -> general DCF.
    (f) Over-priced study (`scanner/overpriced_study.py`, `python -m
    scanner overpriced-study`, CONTROL ONLY, non-financials 2012-2024,
    145k rows): expensive beats the median 52.2% (no edge). Worst fifth vs
    best fifth (12 m): net share issuance 49.0 vs 54.4 (24 m 47.1 vs
    55.2) = the clearest signal; asset growth 49.7 vs 51.7; accruals and
    low gross profitability point the OPPOSITE way (53.5 / 52.4 for the
    "bad" fifth) in this period. Issuance AND asset growth both in the
    worst fifth: all stocks 47.6% / 44.9% (stable: 47.1 before 2019, 48.0
    after); expensive + both 46.7% / 44.5% but unstable (52.7% before
    2019, 41.1% after; by year 18-63%). Conclusion: still no reliable
    short signal; "issuance + asset growth" could become a warning (needs
    the user's OK). (g) Stale foreign filers: 25 left (not 54); free SEC
    search found interim 6-Ks for 23 (set `interim_check_d20261206`);
    extraction costs ~$0.10 (Claude) -> needs the user's OK.
    BACKTEST v4.2 (control, 2012-2024; v4.1 run kept as
    bt_valuations_v41b): all cheap 57.0% / 59.0% (12 / 24 m; v4.1 56.1 /
    57.6, n 12.6k -> 12.2k), cheap A 59.9 / 62.7 (58.2 / 60.2); sector
    companies cheap 68.5% / 72.5% (63.2 / 64.7); banks cheap 69% / 70%
    (n 1.5k -> 1.7k), insurers 74% / 82%, utilities 53% / 63%; REITs no
    cheap; other companies unchanged (cheap 53.8 / 55.2); expensive
    51.2%, too_hard 48.1%. Today: cheap 92, fair 891, expensive 791,
    too_hard 733, no_value 593 (valued 2,507). Data pushed to R2.
36. Fixes 2026-12-06 evening (user: "fix everything that can be fixed"):
    FDIC capital 212 -> 230 of 241 US deposit-takers: small banks on the
    community bank leverage ratio report CET1 = 0 -> RWA = assets x the
    median RWA / assets of reporting banks < $10B that quarter (JUDGMENT,
    `rwa_estimated`); a third "core name" pass without generic words
    (`sector_models.core_key`, size check kept: AMAL, MCHB, FBIZ...);
    `FDIC_ALIASES` SLM -> Sallie Mae Bank, BFH -> Comenity banks, HTH ->
    PlainsCapital; SEC "\ CA" suffix and "C & F" fixed in `bank_key`. Not
    matched 11 (foreign groups, AMP / NNI with a small bank, odd ones) =
    correct. `analysis.fill_parent_equity` also fills total liabilities =
    liabilities_and_equity (new line item, us-gaap LiabilitiesAndStock
    holdersEquity / ifrs EquityAndLiabilities) - equity incl. minority
    (Rayonier: 29% -> equity REIT); 48 still missing (mostly IFRS: the
    ifrs concept is not collected yet). `config/sector_overrides.csv`
    (hand-checked; Safehold = equity REIT, ground leases). Interim run
    `interim_d20261207` (22 6-Ks, NTB dropped: wrong document; actual
    $0.072, state records $0.144): stale foreign filers 25 -> 20; NOTE
    `interim.build()` must get ALL run names (`["interim"] +
    state claude.interim_runs`), a bare build() keeps only the first run.
    Tests 90. BACKTEST control rerun with these fixes (v4.2 run kept as
    bt_valuations_v42a): cheap 57.1% / 59.0% (12 / 24 m), cheap A 59.8 /
    62.6, banks cheap 69% / 70% (n 1,740), expensive 51.1%, too_hard
    48.1% — unchanged picture. Today: cheap 92, fair 893, expensive 789,
    too_hard 733, no_value 593 (valued 2,507). Data pushed to R2.
37. v4.3 and data fixes (2026-12-07, user approved items 2-6 of the open
    list). Judgment calls to control:
    (a) Warning `issuance_and_asset_growth` (information only, no value /
    certainty change): diluted shares AND total assets 1-year change both
    in the worst fifth of the month's non-financial / non-REIT / non-
    utility cross-section (`valuation._issuance_growth`, 0.8; features
    `asset_growth_1y`, `net_issuance_1y` from history_features, period
    nearest 365 days back +-65). Today 150 companies. BACKTEST: flagged rows beat the median 45.8% / 43.7% (12 / 24 m; n 13.9k) vs 52.6% / 53.1% for the other valued rows; stable (2012-18 46.0%, 2019-24 45.7%); expensive + flag 47.1% / 43.8%. Old run kept as bt_valuations_v42b.
    (b) P&C combined-ratio fallback (research: combined ratio = losses +
    LAE + acquisition + underwriting expenses / earned premiums; interest,
    holding costs and non-P&C lines excluded): only "pure" P&C insurers -
    premiums + net investment income >= 90% of revenue
    (`INS_PURE_REVENUE`) and, where both tagged, P&C reserve-roll-forward
    claims >= 90% of all policyholder benefits (`INS_PURE_CLAIMS`);
    underwriting loss for the fallback only above 103%
    (`INS_FALLBACK_TOLERANCE`, holding costs ~1-3 pts). Checked: CNA was
    124% vs ~94% reported (long-term care), HIG / HMN / AIZ / WTM high
    from life / fee lines. Known 45 -> 36 of 60; penalised now: MCY 110%,
    EIG 104% (component formula).
    (c) D&A completion (`analysis.fill_depreciation`; 205 companies with
    revenue had no D&A -> 34, 22 of them financials): parts = IFRS
    depreciation incl. right-of-use, else PP&E (+ us-gaap
    OtherDepreciationAndAmortization) + right-of-use, else depletion, plus
    all amortisation; else D&A-incl.-impairment less tagged PP&E /
    intangible / goodwill impairments (TTE, SU, CVE, NGG); else 4 x the
    latest quarter (`da_annualized`); company-own XBRL tags
    (`scanner/custom_da.py`, `python -m scanner custom-da`, weekly in
    daily, table `sec_facts_custom_da`: RYN, PCG, DEO, PR, AMG, GLP, MTX,
    TPB, RBB, IAUX, VEEV-type; name rules NAME_OK / NAME_BAD, largest per
    period). Effect: maintenance capex = depreciation now applies to them
    (EQNR -47%, NVO -33%, BHP -32% with its minority) — the method working.
    Not found (12 non-financial): NWPX, INVA, AGI, FENC, OBE, LKFT, PMT,
    AUGO, SITE, MTA, IVA, MRP. Backtest statements were NOT re-collected
    for the impairment / net-investment-income tags (only today's).
    (d) IFRS minority: equity = owners' equity (ifrs
    EquityAttributableToOwnersOfParent before Equity), minority =
    ifrs NoncontrollingInterests -> IFRS minorities are now deducted (they
    were not at all before: BHP $20B, TX, ENIC, SVM 47% NCI profit share
    from a low NI year). Partners' / members' capital for MLPs (EPD, PAA).
    Total liabilities = total assets - equity incl. minority when untagged
    (48 -> 4 missing: WPP, CLSK, RTO, CNK).
    (e) Revenue `pick: first_unless_partial` (`fundamentals.PARTIAL_SHARE`
    0.70): "Revenues" below 70% of another revenue concept of the period
    is partial -> the largest, never revenue incl. excise taxes (PM).
    Fixed ATHM (RMB 0.33B -> 6.45B), FLS (0), BLK, OWL, FINV, KOPN, AXP /
    IBKR / SOFI (net revenue instead of contract revenue only), PFSI.
    (f) Foreign filers: newest year-to-date annualized x 12 / months when
    no prior YTD / FY matches (only 6-K / 20-F / 40-F filers, only the
    newest period, only with revenue or profit; flag ttm_annualized = data
    warning): BBD, ATHM, BBUC, TIMB, CGAU, RZLV, HSLV, XNDU. Quarter-only
    6-Ks used as a 3-month period; 6-K D&A / capex always positive (EQNR
    TTM D&A was negative); carve-out documents skipped (NTB had CIBC
    Caribbean's numbers). Paid run `interim_d20261207b` (4 6-Ks, ~$0.015):
    NTB, TGS, TIMB re-read (TIMB still gives no prior column -> annualized),
    ELPC bad JSON. Stale foreign filers 20 -> 11 (see "פתוח לעתיד הקרוב").
15. Stress test: debt due in 2 years (current debt + short-term
    borrowings + year-2 maturity) vs cash + 2 years of owner earnings;
    fail if > 1. Interest cover after refinancing < 1.5x also fails (v3.4).

38. Stage 5a macro study (2026-12-07): FRED revised data (small
    look-ahead); monthly macro series lagged one month; state thresholds
    (Fed funds +-0.25 pt in 6 months, CPI yoy > 3%, Sahm 0.5, VIX 25,
    NFCI > 0); surprise size = robust MAD of the previous 36 surprises,
    clipped +-3; "reliable" = |t| >= 3 (events) / 2.5 (regimes) and the
    same sign in both halves; reaction window per announcement type.
- 5b (2026-12-08): news weights (regular 1 / senior prefilter 2 / official 5), 1/sqrt(n) split, 13-week base, theme thresholds (2x, 8 stocks, 2 sites) and the Federal Register keyword map (news FR_MAP) are judgment calls; backtest found no edge, info only.
- 5b contracts (2026-12-08): ALIASES list and one-word-exact name rule in news_contracts.py, size buckets (0.5 / 2 / 5% of revenue), award day = start date; FR_NOISE phrases.

39. CONTROL PASS 2026-12-13 (user: "make sure everything behind the scenes
    and every rule is accurate"). Our inputs vs EODHD's independent
    figures for 2,692 companies (TTM at our period end; script kept in the
    session scratchpad, rerun idea: make it a command). FIXED:
    (a) SEC tagging errors won over the annual report because the newest
    filing wins: 10-Q values for a full year (Comfort Systems: Q1 2025
    revenue tagged as all of 2025 -> Q4 -$4.6B, TTM $5.3B vs $12.5B) and
    for periods that are not the 10-Q's own or its year-ago comparative
    (H&R Block: the Jul-Sep 2026 loss also tagged as Jan-Mar 2026 -> TTM
    net income -$325M vs +$711M); a "quarter" equal to its full year
    (NiSource 10-K: Oct-Dec = the year's $6.52B -> TTM revenue x1.7).
    `fundamentals.drop_tagging_errors`; 261 full-year cases / 101
    companies before; also NSIT, STRA, MRK, GM, OMC net income now match.
    (b) XBRL instances: a lone LegalEntityAxis member was taken as the
    registrant even when the undimensioned contexts hold the statements
    (BXP: "unconsolidated joint ventures" revenue $105M instead of $911M);
    now only when the member has more facts than the undimensioned ones.
    (c) Claude interim 6-K readings: UK-style brackets gave NEGATIVE debt /
    liabilities (GSK -$23.7B, WPP, IHG, Pearson, Polestar) -> negative
    debt raised the value; liabilities, debt, assets, cash now always
    positive (equity may stay negative: IHG). Interim debt is WITHOUT
    leases (the prompt says so): Shell's annual report puts leases inside
    debt, so its $34B of leases were dropped in Q3 2026 -> for periods
    whose debt comes from a 6-K, leases are added by the bridge
    (`analysis.interim_debt_without_leases`).
    (d) `daily.mark_done("claude")` replaced the whole Claude state (month
    spending for the budget guard, runs, reports already read) after every
    daily run; mark_done now keeps the stored keys. State restored from
    the R2 snapshot of 2026-12-08 + the 2026-12-13 runs (December spend
    estimate $0.464, x2 safety included). `interim build` (CLI) now
    builds with every run.
    (e) Honda / Stellantis: the funding split IS printed (Honda 20-F Item
    5.B: finance subsidiaries JPY 12,252.7B, other businesses JPY 1,238.8B;
    Stellantis "Industrial net financial position" table) ->
    `config/captive_manual.csv` (hand-checked, each number with its
    source; wins over the Claude reading). Honda's arm equity is an
    estimate (earning assets 16,327.2B - debt; flagged).
    NOT a bug (definitions): D&A at about half of EODHD's for ~470
    companies = depreciation without acquired-intangible amortization
    (method step 3 handles that amortization apart); debt gaps = operating
    leases (not debt by design under US GAAP), finance arms, dealers' floor
    plan; semiannual reporters (RIO, BUD, IHG, GFI) are doubled in EODHD's
    4-"quarter" sum; YPF in ARS at EODHD; Amer Sports' debt really fell to
    $75M (notes repaid with an equity offering).
    APPROVED 2026-12-13 -> v4.4 (`capex_intangibles` + PaymentsToDevelopSoftware /
    PaymentsForSoftware / PaymentsToAcquireSoftware, pick largest; other
    intangible purchases NOT included: judgment). Was: US GAAP capitalized software / intangible
    purchases (PaymentsToDevelopSoftware...) are not collected, while IFRS
    intangible purchases are in capex -> capex too low for software /
    service companies (Western Union $44M vs ~$159M); 238 US GAAP companies
    have capex > 25% below EODHD's (only 4 of them "cheap").
    Consistency (method part 8.3), values saved 2026-12-08 vs 2026-12-13,
    same report period: 31 of 3,017 values moved > 30%, most "too_hard"
    with small values; the others from the DCF's starting growth = Yahoo
    analysts' NEXT-year revenue growth ("+1y") alone (PAAS 25% -> 4.9%,
    IDCC +13% -> -5%, TRMD +9% -> -5%, ASR 16% -> 23%): one year of a few
    analysts' numbers moves the value by 40-50%. APPROVED 2026-12-13 ->
    v4.4: starting growth over two years (`analysis.add_consensus`;
    first measured from the last completed year, corrected the same day
    to the TTM, see below). Judgment: equal weight to the two years.
    BACKTEST after the control fixes (before v4.4; run kept as
    bt_valuations_v43b; previous v4.3 run as bt_valuations_v43a): cheap
    57.7% / 59.8% (12 / 24 m; was 57.0 / 58.8), cheap A 60.3% / 62.7%
    (59.8 / 62.5), banks cheap 70.6% (69), insurers 73.1% / 81.2%, fair
    53.5%, expensive 51.6%, too_hard 48.4%.
    FIX after the v4.4 run (2026-12-13, approved): measuring from the last
    COMPLETED year counted this year's growth twice, because the TTM we
    start from already holds most of it (December: 3 of 4 quarters). Shell
    got 11.6% a year (2025 267B -> 2027 333B) while TTM 321B -> 333B is
    ~-1%; ~300 values moved > 20%, Shell / BP / OMC became "cheap" by
    mistake. Now: growth from the TTM, rebuilt in Yahoo's own currency
    (last completed year x (1 - f) + this year's estimate x f, f = quarters
    of this year already reported, from SEC fiscal_year_end), over 2 - f
    years (`analysis.elapsed_share`, `add_consensus`). Judgment: straight
    interpolation of the TTM (Shell rebuilt 338B vs real 321B); a spin-off
    still distorts it (APTV -7%: Yahoo's numbers are post-spin, the TTM not).
    v4.4 RUN (2026-12-13; SEC re-collected with the software tags, backtest
    re-run; the backtest has no consensus, so the growth fix does not touch
    it): cheap 57.8% / 60.1% (12 / 24 m), cheap A 60.4% / 63.2%, banks cheap
    70.5% / 71.6%, insurers 73.2% / 81.2%, fair 53.5% / 54.6%, expensive
    51.7% / 51.4%, too_hard 48.5% / 48.0%. Today vs before v4.4: 84 values
    up > 20%, 47 down; cheap 105 (new ATAT, CEPU, EVR, FMS, OMC, PBR; out
    APTV, CENTA, CNM, NOMD, REZI, YALA).
40. STANDING EODHD CHECK (2026-12-14, user: make the comparison permanent):
    `scanner/eodhd_check.py`, `python -m scanner check-eodhd`, in `daily`
    after analyze and at the end of `all`. EODHD quarters are parsed once
    into `eodhd_quarters` (521,680 quarters, 7,529 companies); every run
    compares `fundamentals_pit` with EODHD for the same CIK, period end and
    currency since 2019 (TTM = 4 consecutive quarters within 250-380 days).
    First run: revenue within 5% in 90.3% of 52,742 periods, operating
    income 83.0%, net income 93.9%, operating cash flow 94.5%, capex 70.7%
    (definitions, item 39), equity 94.5%, cash 91.2%. Alerts: an item's
    share within 5% falls > 1 point vs the last report; a "cheap" stock off
    > 25% in revenue / net income / operating cash flow (banks / BDCs left
    out: not comparable, not used). Reviewed gaps go into
    `config/eodhd_check_accepted.csv` (EODHD errors: EEFT, AIG, SOLV, JAZZ,
    ICLR; definitions: OMC, ESRT, ASR). Judgment: thresholds 5% / 25% and
    "material" = gap > 2% of revenue. After the EODHD subscription ends no
    new quarters arrive: the check keeps guarding the history.
    FOUND AND FIXED on the first run:
    (a) Hamilton (HG, "cheap"): profit = ProfitLoss including the
    REDEEMABLE minority (Two Sigma fund investors, $147M of $228M in Q3
    2026); the company's own share is tagged
    NetIncomeLossIncludingPortionAttributableToNonredeemableNoncontrollingInterest
    -> added to net_income before ProfitLoss.
    (b) Camden (CPT) and other lessors without a "Revenues" total: revenue
    = contract revenue only ($15M vs lease income $1.5B) -> us-gaap:
    OperatingLeaseLeaseIncome added last to revenue (counts only when the
    first concept is partial, `first_unless_partial`).
    (c) Facts for a period ending after their own filing (future
    amortization schedules) made phantom "latest" periods in 2027-2034:
    CleanSpark, Legacy Housing, BayCom got no value -> dropped in
    `build_fundamentals`.
    (b2) Lease income alone made banks' / utilities' "revenue" a sliver
    (revenue within 5% fell 90.3% -> 89.8%), and Investar's one-quarter typo
    ($85B) won as "largest" -> `fundamentals.SECONDARY_ONLY`: the concept
    counts only beside another revenue concept of the same period, and
    never above 10x the company's median for it. After: 90.3%, off 2,496.
    Result 2026-12-14: HG cheap -> fair (TTM profit $915M -> $531M), CPT
    revenue $15M -> $1.55B, LEGH valued (fair), BCML valued (expensive),
    CLSK no value (losses; its revenue reads 0, open). Cheap 104.
    NOT fixed, written down: Cinemark (CNK) tags its balance sheet only
    with the LegalEntityAxis (two filers in one report), so companyfacts has
    no assets / equity after 2022; WPP / RTO (IFRS) give no total assets.
    Fix: read them from the XBRL instance with the parent's member.

41. METHOD v5.0 NEUTRAL VALUE (2026-12-15, user approved the 7 principles).
    Judgment calls to verify in the control step:
    - blend weights by type (stable 50/25/25, cyclical 40/30/30, growth
      70/0/30, decline 40/40/20; DCF / EPV / peers) are set from principles,
      not fitted; the peers part pulls the value toward market prices.
    - long growth min(rf, 4%) in every model; margin halfway rule for
      non-cyclicals; value >= 2x price -> certainty -10.
    - listed investees: gain over ALL investees' book, tax 21% (book of the
      listed part is not tagged; conservative). Only 15 companies report it.
    - v4.5 fix (bad case maintenance as base) checked on MSFT (229 -> 1,292).
    Comparison of our method with simple ones (2012-2024, same number of
    stocks a month, beat the median 12 / 24 m): ours 57.8 / 60.1, FCF yield
    59.0 / 63.0, low P/B 59.6 / 62.5, earnings yield 55.5 / 57.7, our gap
    alone 54.1 / 55.3 -> the filters add value, the formula alone does not.
    BACKTEST v5.0 (2026-12-15, 2012-2024): value more accurate (price in 2 y /
    value median 1.83 -> 1.67; reach value 35.0 -> 36.8% 12 m, 47.1 -> 48.7%
    24 m; rank IC 0.054 -> 0.056) but cheap slightly weaker: 56.6 / 58.1 vs
    57.8 / 60.1 (92 vs 67 picks a month; same count 55.6 / 57.0); grade A
    59.0 / 61.6; by type cyclical 58.4, growth 54.2, stable 53.5, decline
    48.1 (below the median). Not tuned (control only): user decides.

42. FREE FIXES 2026-12-15 (user: "handle the whole free list"):
    - Revenue 0 next to positive cost of revenue (same period) dropped as a
      tagging error (`fundamentals.drop_tagging_errors`, 653 facts; CLSK).
    - XBRL instances: a report without total assets is read from the
      filing (`xbrl_instance.missing_filings`); the registrant's own
      entity member named after its prefix (cnk:CnkMember) FILLS gaps of
      the undimensioned contexts (Cinemark: assets, equity, debt, cash
      flow now present). IFRS total assets = current + non-current when
      only the parts are tagged (`noncurrent_assets`, ifrs-full only:
      us-gaap NoncurrentAssets means long-lived assets by area) (WPP, RTO).
    - Interim (Claude 6-K) interest expense always positive
      (`interim.POSITIVE_FLOWS`): Nomad TTM 4.3M -> 206M, Adecoagro
      -116M -> 212M (AGRO cheap -> fair).
    - `valuation.justified_pb` g = min(rf, 4%) like every model (was 3%):
      EQNR peers 153 -> 128B, cheap -> fair (bad case > 40%).
    - SCOPE CHANGE (judgment call): Yahoo's this-year revenue estimate
      < 75% of its own last-year revenue, >= 3 analysts, non-financial
      -> `scope_change` -> `corporate_action` -> review (too_hard). 46
      companies, mostly biotechs already without value; removed cheap
      HON (0.54, aerospace spin), REZI (0.39), GOLD (0.64); APTV, SWX
      fair -> too_hard. It also catches expected collapses, not only
      spin-offs (accepted: the trailing year is not a safe base then).
      APPROVED by the user as a rule 2026-12-16 (method doc).
      Threshold 0.75 set by judgment, not fitted. No history in the
      backtest (no past estimates).
    Result: cheap 127 -> 122.

43. ANALOGS + YAHOO STATEMENTS (2026-12-15, user: "check similar past
    situations ... what made them rise"; "build Yahoo as a source").
    Judgment calls (set by principle, NOT fitted):
    - similarity features and weights (`analogs.FEATURES`: gap x2, moat and
      beta x0.5, others x1), robust z-scores, same sector when >= 3,000
      past cases, K = 150, at most 2 cases per company.
    - drivers: market = sector return >= half the stock's; earnings = E or
      FCF +20%; raise = shares +10%; buyback = shares -5%; contract = DoD
      awards >= 5% of revenue in the window; window 12 m (24 m when the
      value was reached after month 12). Drivers are measured from our own
      backtest rows at the window end (96% of reached cases have one).
    - final chance = simple average of the reach model and the analogs
      (no fitted weight). Out of sample 2019-2024 (pool known before 2019):
      12 m AUC model 0.835 / analogs 0.820 / average 0.835 (best Brier);
      24 m 0.805 / 0.795 / 0.811; big gaps (>= 50%) 12 m 0.693 / 0.697 /
      0.713, 24 m 0.648 / 0.696 / 0.700. Analogs overstate big gaps a bit
      (0.12 vs 0.10 at 12 m), the model understates (0.05): the average is
      close (0.09). Time to reach: predicted median 4.2 vs actual 4.9 months,
      Spearman 0.57. Earnings as the reason is under-predicted (13% vs 24%).
    - Yahoo statements: no filing dates (period end + 60 days, as EODHD);
      only periods newer than SEC and EODHD; same sanity checks as the
      Claude 6-K numbers; warning `statements_from_yahoo` (-5 certainty).

44. **Freshness control (v5.2, 2026-12-16)** — judgment calls to verify:
    - Domestic filers always quarterly; foreign: own cadence, at most 6
      months (exchange rule). Next period = last period + cadence.
    - Due: quarter +45, year +100 (90 + 10), foreign max(120, own lag + 15)
      capped at 200; "late" 5 days after due.
    - A SEC filing counts as "newer" only if its report date is >= next
      period - 20 days and >= 10 days before filing (SAH had report date =
      filing date); a foreign 6-K counts the same way (UL / RIO quarterly
      trading updates and TSM monthly sales are not reports).
    - Year-end detection: month of the latest annual report's period.
    - Effect: missing_ours / late_company -> too_hard (live only, not the
      backtest). results_out = information only.
    - First run (16 Dec, data of 13 Dec): late HUBG (NT), LKFT, DRVN (NT),
      SPWR (NT), GSHD (NT), ABX (NT); missing ours: QVCG (10-Q), and the
      foreign 6-K interims not read (SLGL, DRUG, HSHP, EMBJ, ELPC, QNC, CSHR).

45. **Company events (2026-12-16)** — judgment calls to verify:
    - 8-K kind = first of: 2.01 acquisition, 1.01 deal, 3.02 raise,
      8.01 / 7.01 other_event, 5.02 management, 2.03 debt, 2.02 results;
      9.01 / 5.07 alone = no event. 8-K/A ignored.
    - 2-day move = close of the day after / close of the day before, minus
      SPY; main listing = the code with the highest dollar volume.
    - Strong = +5% and >= 3x the stock's median absolute 2-day return
      (whole history, not point in time: used only to explain the past).
    - Analog reason only when the jump >= 1/3 of the needed rise.
    - FDA: NDA / BLA only (no generics), ORIG + EFFICACY supplements;
      sponsor matched by exact name core or `FDA_ALIASES`; must be listed
      on the date. Roche (Genentech), Boehringer, Bayer, etc. not SEC-listed.
    - (added) New reporting entity: flow periods < 80 days each, the second
      starting the day after the first ended, together 80-100 days, not on
      the 1st of a month (`fundamentals.successor_starts`, table
      `successor_periods`, 40 companies in history). Blocked while the
      successor start is < 360 days before our latest period. Live only.
      First run: QVCG (Chapter 11 exit 2026-08-07), LCLN.
    - (added) Catalyst test (2026-12-16, `bt_analog_oos` = out-of-sample
      predictions per test case, saved by `analogs test`): strong event in
      the 90 days before as_of. Estimate 2019-21: +13 points over predicted
      (12 m); check 2022-24: 0. Big gaps 2022-24: 19.1% vs 15.5% (24 m) with
      the same prediction. Not added to the chance; information only.
    - (added) One target (2026-12-16): reach targets, the reach model, the
      analogs (gap feature, months, event share) and the page gap all use
      the WEIGHTED value (`backtest.value_gap`); they had used the base value
      (`upside`, still the model feature for the beat-the-median calls).
      After: reached 36.3% / 47.5%; AUC average 0.829 / 0.804 vs gap only
      0.835 / 0.811 (ranking comes from the gap; models add calibration).

46. **FULL CONTROL OF THE VALUE PAGE (2026-12-16, user: "do the full control").**
    Every cheap stock's inputs vs Yahoo (TTM revenue, net income, operating
    cash flow, equity, market cap) + the rules of items 43-45. Fixed:
    - Charge scale errors (`fundamentals.drop_tagging_errors`): a charge
      (impairment / restructuring tags, `CHARGE_CONCEPTS`) > 10x the same
      tag for a longer period with the same start, or > 10x its own total
      (`CHARGE_PARTS`) -> BOTH values dropped (which one is wrong is not
      known: Intel 2022 the 10-K, Insight Q1 2026 the 10-Q). NSIT cheap
      2.48x -> expensive 0.62x; FINV goodwill 50.4B vs 50.7M.
    - Always-positive flows (`POSITIVE_ITEMS`: capex, capex_intangibles,
      special_charges, impairments) taken as absolute values at the fact
      level (6,854 negative values: SAH 10-Q impairment -173.8M vs 10-K
      +173.8M -> phantom Q4 charge 347.6M added back); a negative derived
      quarter or TTM of these is dropped (MIDD: 10-K moved a $709M
      impairment to discontinued ops -> Q4 -569M; NICE / CIG: EODHD
      nine-month capex > the 20-F year). MIDD cheap -> fair.
    - Insurance carriers under SIC 6411 (`sector_models.refine_sub_industry`,
      `INS_CARRIER_SHARE` 0.50 of revenue in premiums or benefits; life if
      policy liabilities tagged, else P&C): EQH (no_value now), ACT (fair),
      HGTY, ARX. Judgment call: threshold 0.50 set by principle.
    - Freshness: own lag > 200 days ignored (WSE 451 = listing history);
      expected date <= due date; Yahoo statements for the next period
      (`_yahoo_ends`) -> results_out, and > 60 days after that period's end
      (`YAHOO_NEWER_DAYS`) -> missing_ours (WSE, NMM, BGIN). Manual `events`
      / `analyze` runs now mark the state.
    Checked, no fix: price / market cap (Yahoo's marketCap uses older
    prices), equity / cash flow gaps (Yahoo quarter missing: CRI, AN, HPQ),
    GGAL (Argentine inflation accounting; periods differ), events (ATVI
    +28%, SGEN +14%, AMZN split +5.7%), analogs examples. Limits recorded:
    an 8-K filed the day after the news misses the first day's move (2-day
    window around the filing date); managed care (CI 3.8x, HUM, CVS 2.7x)
    cheap from the method (WACC ~6.5%, margins halfway to normal), a
    deep-read item; Yahoo's 2026-12-15 close is NaN (prices end 12-14);
    BACKTEST REBUILT with the fixes the same day (`backtest fundamentals`,
    `run`, `calibrate`, `analogs all`; old run archived as
    `clean/bt_valuations_v52pre.parquet`). 2012-2024, beat the month's
    median 12 / 24 m: cheap 56.3 / 57.3 (before 56.4 / 57.2), cheap A
    59.1 / 61.7 (59.0 / 61.5), expensive 50.8 / 50.0, too_hard 47.9 / 47.5;
    cheap picks a month 77 (83): fewer false picks, same hit rate. Reach
    AUC 0.821 / 0.789 (0.823 / 0.792); analogs + model average 12 m AUC
    0.827, calibrated by quintile. Today's cheap: 16% (12 m) / 30% (24 m),
    ~10 months.
    Result: cheap 126 -> 122 (out ACT, EQH, NSIT, WSE; IHS borderline: out
    and back in as the peer multiples moved).

47. **PREDICTION JOURNAL + CONTROL PAGE (2026-12-16, user: "a control page:
    the journal, tracking of the stocks shown as cheap, is the system right
    over time")** (`journal.py`, `python -m scanner journal`, in `daily` /
    `all`; page `data/site/control_he.html`). Judgment calls:
    - starts 2026-12-16 (v5.2 after the full control); the earlier daily
      valuations in R2 (`history/valuation/`) used older methods: not used.
    - one entry per stock with a value per day; a day already written is
      never rewritten (a same-day re-run keeps the first entry); `method`
      column = method version.
    - entry price = adjusted close of the last trading day before the
      entry; "reached" = one daily adjusted close >= entry x value / price.
    - cheap tracking from the FIRST cheap day of each stock.
    - chance check by bands of the predicted chance once entries are 12 /
      24 months old (first: 2027-12-16).
    Open: add the improvement ideas as tracked signals (analyst revisions,
    insider buys, earnings surprises) and test each on the past first.

48. **IDEAS TESTED ON THE PAST + SIDE SIGNALS (2026-12-16, user: "test the
    improvement ideas on the past").** Point in time: insider open-market buys
    (Form 4 code P, by filing date, >= $50k in 90 days; `sec_insider_transactions`),
    last earnings surprise (EODHD history, report <= 120 days before), two beats
    in a row; analyst revisions have NO point-in-time history (EODHD earnings
    trend rows are periods, not snapshots) -> not testable, recorded from today.
    Target 1 = beat the month's median stock (`bt_returns`), 2012-18 vs 2019-24.
    Target 2 = reach the value vs our own out-of-sample chance (`bt_analog_oos`),
    2019-21 vs 2022-24. Results (points, flagged minus rest):
    - insider buys, ALL valued stocks: +4.5 / +5.0 (12 / 24 m) in 2012-18,
      +3.7 / +5.7 in 2019-24 (consistent; 2+ buyers slightly more);
      CHEAP only: -1.8 / -0.1, then +7.4 / +9.1 (not consistent);
      reach above our chance: +10.9 in 2019-21 (2020 lows), +1.7 in 2022-24.
    - earnings beat > 2%, ALL: +2.4..+4.7 both periods; CHEAP: +2.4 / +3.4, then
      -1.3 / -3.2 (reverses); two beats: +5.4, then -4.6 among cheap; no reach gain.
    - miss < -2%: ALL -0.4..-2.4; cheap inconsistent.
    Decision: nothing enters the value-page chance (no consistent gain among
    cheap stocks or in reaching the value). Recorded daily as information in
    `journal_signals` (insider $ / buyers 90 d, last surprise, Yahoo revisions
    up / down 30 d for this year's EPS) and shown in the control page details;
    candidates for the main page (short-horizon weighting), to re-test there.
    Verify: insider data is the SEC quarterly bulk set (lags up to ~3 months;
    today only 36 valued stocks with buys); the $50k / 90-day thresholds were
    chosen once, not tuned; Yahoo revisions are as fresh as the last Yahoo refresh
    (1/5 of the list per weekday).

49. **ECONOMIC CALENDAR WITHOUT EODHD (2026-12-16, user: keep the calendar
    after the cancel).** `econ_calendar.py`: Nasdaq (history 2019+, consensus,
    date param shifted by one day, times fixed UTC-5), Forex Factory (this week,
    fills a missing consensus by same time + same previous), Yahoo (dates ~3
    weeks, no consensus, crumb rate limits). Name map learned automatically
    (`config/econ_name_map.csv`: same day +-1 h, actual AND previous equal after
    one unit factor, >= 5 matches, the most-matched name per series; 123 of 127
    study series). Shared names (CPI mom / yoy) resolved by the previous value
    vs the series' last actual (closest, <= 10% for revisions). `econ_events` =
    EODHD rows with an actual win, else Nasdaq. Check vs EODHD 2019-2026: 11,668
    releases, consensus present 79%, equal 85% (Fed 100%, core CPI yoy 99%,
    unemployment 99%, ISM 96%, CPI mom 91%, NFP 77%, median gap 4k). Verify:
    the map (unmapped: JOLTs quits, Manufacturing PMI, Manufacturing
    Production yoy, Pending Home Sales yoy); after the cancel the study's
    surprise scale mixes two consensus sources; dates beyond ~2 weeks need
    an official calendar (FRED API key).

50. **MONTHLY RELEASE DATES + THE NEW MACRO PAGE (2026-12-17, user: "connect
    the official dates for a whole month, then build page 3 by the
    definition").** `econ_schedule.py` + `macro_page.render_page`. Judgment
    calls to verify:
    - FRED key works (`fred/releases/dates`), but FRED holds the agencies'
      future dates only to the END OF THE CURRENT YEAR (checked 2026-12-17:
      no BLS / BEA / Census date in 2027). Re-check in January whether FRED
      adds the 2027 schedule; until then most dates past ~2 weeks are
      PROJECTED.
    - FRED release per series is learned: >= 80% of the series' release days
      since 2019 on the release's days AND >= 50% the other way (a weekly
      release must not carry a monthly series: Kansas Fed / Challenger were
      wrongly linked to jobless claims before this). ISM excluded by name
      (private; its days match Construction Spending by coincidence). 63
      series linked.
    - Projected dates: four rules (n-th weekday, n-th business day, same
      weekday a year before, median day of month); per series the rule with
      the best exact-day hit over its last 18 releases, judged point in time.
      Test 2023-2026 (EODHD dates): ISM 92% (n-th business day), payrolls
      74%, Philly Fed 98%, NFIB 100%, CPI ~55%, PCE ~30% (BEA moved its
      dates after the 2025 shutdown). The hit rate is shown in the pop-up.
      A rule day on a holiday: n-th weekday -> the same weekday a week later
      (payrolls on 1 January -> 8 January); other rules -> next business day.
      Weekly: same weekday, a holiday -> a day earlier. Quarterly series are
      not projected (GDP / PCE quarterly appear only from the calendars).
    - A projected row is dropped when the series or a sibling (same FRED
      release, or same name without mom / yoy) already has a date within 5
      days; a FRED row when the series has one within 2 days.
    - FOMC dates: `config/fomc_dates.csv` from federalreserve.gov (host needs
      the user's network OK). Until then the Fed decision shows only from the
      Nasdaq / EODHD calendars (~2 weeks ahead).
    - NYSE holidays and early closes by the exchange's standing rules (not
      from an official list): verify each new year against nyse.com. Monthly
      options expiry = third Friday (Thursday when that Friday is a holiday);
      March / June / September / December marked "quarterly (big)".
    - Earnings of the 20 largest companies by our market cap (Yahoo dates;
      Yahoo sometimes shows an estimated date until the company announces).
    - Times: every time on the page is Israel time (`Asia/Jerusalem`,
      converted from New York time with both daylight-saving rules).
    - Sector sensitivity of the month: the important releases of the next 31
      days with a clear sector effect (max 8 columns), each cell = the
      sector's average past move for a WORSE-than-consensus release by one
      usual surprise; "total" = sum of absolute moves.
    - Nasdaq name map: a Nasdaq name equal to a study series' name wins
      (other learned links of that name / series dropped), but only when
      >= 80% of >= 5 shared releases equal EODHD after a unit factor
      (`econ_calendar._exact_names`; same-name Housing Starts / CPI / New
      Home Sales failed this test and keep the learned link). Fixed the
      lost S&P Global Services / Composite PMI results (2026-12-16).
    - Board: two rows for one release -> the one with a result, then with
      a consensus.

51. **FED SPEECHES, MINUTES, AUCTIONS + CONSENSUS COVERAGE (2026-12-17,
    user: "add Fed speeches and bond auctions; how do we get a consensus
    for every release of the coming week?").** `econ_others.py`,
    `macro_board` (`cons_share`, claims 4-week average).
    - Sources: the Fed's calendar JSON (Board members' speeches /
      testimony with topic, FOMC minutes, Beige Book; ~1 week ahead) and
      Nasdaq rows (regional presidents' speeches; coupon auctions with the
      auction yield; ~2 weeks). Same day + same surname -> the Fed row
      wins. Bills left out. Auctions beyond Nasdaq projected per tenor
      (hit rate 67-83%).
    - Importance measured on days WITHOUT an important release, 2019-2026,
      mean |move| vs quiet days: chair speech / testimony (Fed calendar,
      n=18) S&P 500 x1.30, 2y x1.74, 10y x1.26; Nasdaq "chair" n=48: 2y
      x1.49, S&P x1.01 -> "medium". Other speakers (n=199) x0.94-1.00,
      minutes (n=23) S&P x1.08 / 2y x0.72, Beige Book (n=6) < 1, coupon
      auctions x0.6-1.1 (30y: n=7) -> "low". Small samples; re-measure.
    - Consensus: surveys are collected only in the week before a release;
      no source has them weeks ahead (EODHD's own snapshot of 2026-12-16
      had 10 of 62 this week, 3 of 69 next week, 0 later). Forex Factory's
      week file covers the whole week from Sunday (2026-12-16: 4/4 high,
      2/3 medium, 17/24 low); Nasdaq adds a consensus a few days before.
      Coming week on 2026-12-17: 7 of 19 important with consensus, 7 "not
      yet", 5 "never in the free sources" (`cons_share` < 30% of the
      series' releases 2023-2026 in the Nasdaq rows: Kansas / Richmond /
      Dallas Fed surveys, yoy variants, export prices yoy...). EODHD had a
      consensus for these (until the cancel); only a paid source keeps them.
    - Claims 4-week average consensus = (3 latest weekly actuals + claims
      consensus) / 4 (exact arithmetic, no survey exists).
    - To have the week's consensus every week: run `econ` + `macro-board` on
      Sunday evening / Monday (stage 8: a light scheduled refresh).


52. **Themes in SEC filings (2026-12-17, `sec_themes.py`, `sec-themes fetch|build|test`).**
    - Source: SEC full-text search (efts.sec.gov), forms 10-K, 10-Q, 8-K, 20-F,
      6-K incl. exhibits, monthly 2015-01.., 117 themes in `config/sec_themes.csv`
      (hot and faded themes; the list itself was written in 2026 = some hindsight;
      `HINDSIGHT` set = themes known to have become market stories, test run
      also without them).
    - Rising = companies in the last 3 months >= 2x the same 3 months a year
      before (+5 prior each side) and >= 10 companies; months with > 3,000
      documents are capped (company list partial) and never rising (COVID).
    - Test 2017-2026 (bt_returns, beat the month's median, 6 / 12 m): rising
      writers 51.0 / 51.6% vs not rising 49.3 / 50.1%; one vote per theme-month
      47.5 / 48.5% (worse); without hindsight themes the same; only press
      releases (EX-99): 51.5 / 52.7 vs 49.2 / 50.2, per theme 46.8 / 47.3;
      first-time writers 50.1 / 50.4. -> NO edge; information only (page 4).
    - Industry test (user: a theme influential people talk about gets hot;
      `sec-themes test-industry`, table `sec_theme_industry_test`): the theme's
      industry = up to 2 SIC codes with the highest lift of writers in the 12
      months before (>= 3 writers, >= 5 companies, lift >= 3; point in time).
      Episode starts (73): industry beat the median 51.8 / 51.3% (6 / 12 m),
      without hindsight themes 53.6 / 51.6%; not rising 51.0 / 52.3%. NO edge.
      SIC codes are coarse (3674 = every chip maker).
    - Re-test idea: beneficiaries chosen by Claude instead of "who writes" (but
      Claude knows what happened later: hindsight risk in any past test).

53. **Statements by influential people / institutions (2026-12-17, `news_speakers.py`,
    `news-speakers extract|test`).**
    - 22 speakers (`SPEAKERS`: Trump, Biden, White House, Pentagon, Commerce,
      Treasury, Energy, HHS, Musk, Huang, Altman, ... Buffett, Burry) by TITLE regex
      in EODHD articles 2021-2026 tagged with 1-5 universe stocks; event = first
      article per (speaker, stock) in 30 days; day 0 = first trading day (after
      16:00 NY -> next); abnormal = stock - SPY; continuation = sign(day 0) x days
      1-5 / 6-20 / 21-60; baseline = 60k random ordinary articles.
    - Result: no continuation (same direction 49-50%, t within +/-1.6), also for
      day-0 moves >= 5%; Pentagon days 1-5 +0.8% / 54-56% in both periods, t 1.6-1.9
      (hint only, 22 speakers tested -> multiple testing). Cheap / fair peers of the
      same sub-industry (bt_returns, month of the event): 51.0-54.2% beat the median
      (6 / 12 m) vs 55.6-57.1% for all cheap / fair that month -> worse.
    - Bug fixed before the result: duplicate index after explode counted events 2x+.
54. **Statements from the source itself (2026-12-20, `statements_history.py`,
    `statements truth|presdocs|interviews|prices|test`):**
    - Data: Trump's Truth Social posts 2022-02..2026-12 (trumpstruth.org archive,
      37,629 posts, `stmt_truth`), presidential documents 2009-2026 (govinfo DCPD
      sitemaps + MODS + HTML, 17,931, `stmt_presdocs`; president by date), sector ETFs
      from EODHD (`stmt_etf_prices`). YouTube interviews NOT collected: YouTube asks
      the server to "confirm you're not a bot" for video details; not bypassed.
    - Sector by keyword regex (`config/stmt_sectors.csv`, 25 sectors / ETFs);
      posts >= 1 match, documents >= 3. New talk = first per (source, speaker,
      sector) after 20 quiet trading days. Day 0: posts by NY time (after 16:00 ->
      next); documents date-only -> day 0 = days 0-1. Continuation = sign(day 0) x
      ETF - SPY over 1-5 / 6-20 / 21-60; baseline = all days of the same ETFs.
    - Result: no continuation. Truth new talk n=254: 49.6% / 44.6% / 52.7% same
      direction (6-20 reverses, 21-60 +1.1%, opposite signs); documents n=981:
      51.5 / 52.3 / 47.9%, nothing significant per president / period / sector
      (25 sectors tested -> multiple testing). Day-0 move no larger than an
      ordinary day. Big day-0 subset: no consistent continuation.
    - Limits: keyword tagging is noisy, statement direction unknown (taken from the
      day-0 move); Claude classification would clean it (paid, needs OK).
55. **Page 4 news feed classification (2026-12-21, `news_feed.py`)** — judgment
    calls to verify live:
    - Sources and who-labels: search / video items are "official" only when an
      official actor is in the title; Musk / Huang upgrade social to person.
    - Points: who 3/2/2/1/1/0, kind 3/2/1/1, breadth 2/2/1/0, new +1;
      high >= 8, medium >= 6; company items capped at medium.
    - Sector tagging by keywords (`config/stmt_sectors.csv`), 2 hits in text
      > 300 chars; NOISE (endorsements) -> no sector. NEW_DAYS = 20.
    - Direction by positive vs negative word counts (crude).
    - Weight zero; `news_feed_journal` logs medium+high with the sector ETF:
      test whether high items move the sector more than usual (range, not
      direction) before giving any weight.
56. **Statement impact on the day itself (2026-12-22, `statement_impact.py`)** —
    judgment calls: 48 speakers (`SPEAKERS`) found in titles only with a
    statement verb within 80 characters (`SAY`); company targets = EODHD tags
    (1-5) or `COMPANIES` names; niche basket = 15 top SEC writers in the 12
    months before; usual move = std of days -126..-6; big = |z| >= 2; placebo =
    5 random days within a year; dedup 3 days per speaker / target; own company
    excluded. Results: speakers on companies ~ ordinary news (lift ~2 both);
    sectors / niches mostly ~1; consistent exceptions: cannabis, nuclear,
    steel, quantum, gene / cell (FDA), crypto. Confounds: big days attract
    statements; some titles follow the move (day -1 big 6-8%). Re-check with
    Claude classification (stage 8) and live in the journal.
57. **Impact power, cards, suppliers, outcomes on page 4 (2026-12-23, `news_impact.py`)** —
    corrects item 56: one case per target and DAY (several speakers on one day were
    counted several times: cannabis 6.2 -> 3.8 raw). Judgment calls:
    - Power counts only with >= 10 cases before AND since 2024, both >= 10% off 1 on
      the same side, Poisson p < 0.01; shrunk with 5 expected big moves; >= 20 cases
      per subject, >= 30 per speaker + subject; the better of ETF / pure plays.
      p < 0.01 was ADDED after a control with random days (`false_alarms`): without
      it 17 real vs ~16 random speaker + subject powers >= 1.2; with it subjects +
      speaker-subjects 7 real vs ~1.4 random. Quantum (2 early days) and crypto fail.
    - Speaker type + kind: computed, NOT used (1 real vs ~0.6 random).
    - Points +2 (>= 1.5) / +1 (>= 1.2) / -1 (tested >= 60 cases, no effect).
    - Threat -> official act: keywords; Trump 40% vs 38% from any date (n = 114).
    - `config/supply_chains.csv` written by hand from business lines: check yearly
      (tickers leave the universe).
    - Outcomes: Yahoo closes, members clipped at 0.4 log, a single stock > 1.1 log
      = data error, not measured. Live check by the power journaled in advance:
      `data/raw/checks/news_live.json`; needs months. Rows journaled before
      2026-12-23 have no power.
58. **Country risk, foreign regulated utilities, concession capex, finance income (v5.3, 2026-12-27)** —
    judgment calls:
    - Premium = beta x Damodaran country premium (July 2026 table), only emerging
      markets (MSCI sense); developed ones 0 although his table gives 0.3-2.4%.
    - Country by statement currency, else business address; weights of multi-country
      companies in `config/country_exposure.csv` are approximate, from general
      knowledge, NOT read from filings -> replace with segment data. The list of
      US-addressed companies with emerging operations (YUMC, LAUR, SCCO) is not complete.
    - Peer values x (r0 - g) / (r1 - g).
    - Regulated list by hand; allowed-return ceiling + country premium, floor not.
    - EBIT fallback less finance income up to 5% of revenue, pure interest tags only.
      Against EODHD operating income it was a draw (38 closer / 38 further, first
      version, mixed tags included): the reason for it is the logic (cash is added separately), not proof.
    - Growth is in the local currency while the discount rate is in USD: value too
      high where local inflation is above US inflation (not fixed).
    - The backtest and the probabilities have no premiums.
59. **Doubted cash flow (v5.4, 2026-12-27, `valuation.cash_doubted`)** — judgment calls:
    value > 3x price AND free cash flow > 15% of market cap, cash flow model only.
    The limits are from judgment, not fitted; seen on the past before choosing: all
    > 15% yields would drop 32 of 108 cheap (dcf ones 54.4 / 51.7). Effect on the
    past by filtering the saved results (backtest not rerun): 56.4 / 58.0 vs 56.3 / 57.3.
60. **Macro results from FRED (2026-12-30, `econ_actuals.py`)** — judgment calls:
    - A series is used when >= 90% of its last 12 releases equal the stored EODHD / Nasdaq
      result at the published precision. First run (all releases since 2025, no exclusion)
      failed retail sales, housing, permits; the "last 12" window and leaving out days with
      two periods at once were chosen AFTER seeing that: the misses were the shutdown
      backlog and stored numbers in another unit. Rejected: FHFA
      index (3), wholesale inventories.
    - Unchanged GDP revisions are proven by a new vintage of nominal GDP.
    - Independent check on 2026-12-23: Yahoo equal in 5 of 5 (GDP, final sales, consumer
      spending, deflator, new home sales change).
    - Rerun `econ fred-check` yearly, or when a series is added.
61. **Macro results from Yahoo (2026-12-30)** — judgment calls:
    - Yahoo keeps ~2 weeks, so most names were verified by ONE number (its `previous` = our last
      result), 1-3 in all; no mismatch in ~55 comparisons. Agreement keeps accumulating in
      `econ_yahoo_check`: look again after three months.
    - "Richmond Fed Manufacturing Index" = Yahoo's composite index (same previous, 3.0).
    - Guard per result: `previous` within the usual change of our last result; a large
      revision leaves the result empty.
    - Fed decision = FRED DFEDTARU of the next day, so it appears a day later.
62. **New Home Sales / Building Permits split (2026-12-30, `econ_calendar.MIXED`)** — EODHD kept level and %
    under one name until 2025-09, even a % result next to a level consensus. Those rows (177) are
    dropped and Nasdaq's separate rows used (2 days without a Nasdaq %: lost). FRED then agrees 12 of 12.
    All other results unchanged. `previous` of a coming release is moved to the last result only when
    it equals the result before it (`_fresh_previous`).
63. **Page 4 cleanup (2027-01-01)** — `news_feed.COMMENTARY / TICKER / PRODUCT_OK`, `news_page._stories` (threshold 0.45
    chosen by reading the merged lists of one week, 300 items), `_split_medium` (20). On the same 5,193 items: 6 high -> low,
    6 high -> medium, 68 medium -> low, none up. Journal rows logged before keep the old classes: split the live check at this date.
