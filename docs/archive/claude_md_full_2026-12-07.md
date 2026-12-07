# Stock Scanner: project memory

Read this first in every new session. It holds what was agreed with the user,
where the work stands, and what comes next.

## !!! Valuation method ("the Torah") — read before touching valuation code !!!
`docs/valuation_method.md` (v4.3, 2026-12-07) is the system's valuation
method: Buffett / Munger principles, 10 steps with exact formulas and
decision rules, sector models, data, gaps, build order, controls. **The
system's valuation must follow its rules.** Any change to the method:
update the document, get the user's approval, then change the code.
Source weights (user): Buffett's / Munger's own writings decide; other
material counts less. Status: **APPROVED by the user 2026-12-02 (v3.0; v3.1-v3.3 the same day; v3.4 decisions and v4.0 "how Buffett selects" 2026-12-03; v4.1 sector models 2026-12-04; v4.2 2026-12-06; v4.3 2026-12-07).** Build in the order of its
part 7 (see HANDOFF.md section 3), after the EODHD download is finished.

## פתוח לעתיד הקרוב (עודכן 7 בדצמבר 2026). בכל שיחה חדשה: לבדוק את התאריכים ולהזכיר למשתמש
| # | מה | מתי לטפל | תזכורת |
|---|---|---|---|
| 1 | **לבטל את מנוי EODHD Fundamentals** (כ-60 דולר, הנתונים כבר הורדו) | עד 2 בינואר 2027 | להזכיר למשתמש מ-28 בדצמבר 2026, בכל שיחה, עד שהוא מאשר שביטל |
| 2 | **שלב 5: 5א מאקרו, 5ב חדשות וסקטורים חמים** (המפה ב-`docs/system_map_he.md`). 5א אושר בחלקו (7 בדצמבר): רק ארה"ב, לוח הודעות, הפתעה, עמוד מאקרו, דירוג מאקרו (מידע בלבד אם אין יתרון), "מצב הכלכלה". הגדרת ההשפעה סוכמה, והבדיקה נעשתה (`docs/macro_study_he.md`): הפתעות מתומחרות ביום ההודעה, ו"מצב הכלכלה" בלי יתרון (מידע בלבד). הבא: לבנות את לוח ההודעות, עמוד המאקרו ודירוג המאקרו, אחרי אישור. דירוג שווי "הסיכוי שהמחיר יגיע לשווי" אושר | עכשיו, מיד אחרי השיחה של 7 בדצמבר | בתחילת השיחה הבאה |
| 3 | **שלב 4: ניתוח טכני.** למשתמש יש רעיונות, והוא עוד חושב. התוכנית ב-`docs/stage4_plan_he.md` | אחרי שלב 5 | לשאול את המשתמש בסוף שלב 5 |
| 4 | **תקציב Claude של ינואר (כ-7.5 עד 11 דולר):** (א) החלטה 7: החזרי ביטוח מול תביעות (PG&E) והחלק לטווח ארוך בהסדר של Chemours, כ-4 דולר; (ב) היסטוריית מדדי פעילות (תפוסה, צבר, NRR) לתנאי 4 של החפיר ול-REIT, כ-3.5 עד 7 דולר, קודם בדיקה על 30 חברות; (ג) מחזור חוב בריבית של היום ל-REIT, ואז בדיקה היסטורית אם להחזיר להן "זולה"; (ד) Centerra (CGAU): הדוחות השנתיים 2024-2025 בלי XBRL, קריאה ב-Claude, כ-0.02 דולר; (ה) Copel (ELPC): ניסיון חוזר על דוח הרבעון (תשובה לא תקינה ב-7 בדצמבר) | מ-1 בינואר 2027 (התקציב מתחדש) | בשיחה הראשונה בינואר, לקבל אישור לכל הוצאה |
| 5 | **11 חברות זרות עם דוחות ישנים.** WSE, AZUL, EMBJ: אין דוח ביניים בדוחות 6-K מאז הדוח השנתי. HUBG: הגישה באיחור את הדוח הרבעוני (NT 10-Q), סימן אזהרה אמיתי. TJGC: צו עצירה של ה-SEC. CSHR, IVA, NFGC, SLGL, LKFT: נדחו בבדיקות, ובצדק. ELPC: ראו שורה 4 | הריצה היומית בודקת לבד כל 6-K חדש. לבדוק שוב באמצע ינואר 2027 | 15 בינואר 2027 |
| 6 | **איסוף מחדש של הנתונים ההיסטוריים מ-SEC** (בחינם, כ-25 דקות) כדי שגם בבדיקה ההיסטורית יהיו תגי ירידות הערך והכנסות ההשקעה החדשים | בריצת `all` החודשית הבאה | ריצת `all` הבאה (בערך 1 בינואר 2027) |
| 7 | **פחת חסר ב-12 חברות לא פיננסיות** (NWPX, INVA, AGI, FENC, OBE, LKFT, PMT, AUGO, SITE, MTA, IVA, MRP): אין שום תג, גם לא פרטי. אפשר לקרוא מהטקסט עם Claude (כ-0.05 דולר) | ינואר 2027, עם התקציב | עם שורה 4 |
| 8 | **שלבים 6-9 (מספור חדש מ-7 בדצמבר):** 6 שקלול ועמוד "מניות חמות"; 7 אתר; 8 אוטומציה (GitHub Actions), טלגרם, הגנה על ענפי הקוד, בדיקה אם Yahoo חוסם שרתים של GitHub; 9 מסחר על הנייר. מפה: `docs/system_map_he.md` | אחרי שלבים 4-5, כל אחד רק באישור | לשאול בסוף כל שלב |
| 9 | **מגבלות ידועות (לא תקלות):** המודל קשוח בכוונה (שווי חציוני כ-30% מתחת למחיר); "יקרה" היא מידע בלבד; בבדיקה ההיסטורית אין קונצנזוס עבר ואין התחייבויות תלויות; Honda / Stellantis "קשה מדי"; First Republic חסרה; אין סוג נכס ל-REIT; ארבע חברות בלי סך התחייבויות (WPP, CLSK, RTO, CNK) | לבחון בשלב הבקרה (רשימת הבקרה בהמשך) | - |

## CONTROL CHECKLIST — to verify in the method's control step (part 7.6)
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
    January plan in HANDOFF 3b) would complete condition 4. RESULT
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

## Keep this file up to date (user's standing instruction)
**Every time something important is decided, changed or finished, update this
file in the same session, then commit and push it.** This includes: a decision
the user makes, a change to the plan or to a stage, a stage or sub-task that is
finished, a new data source or paid service, a new setting or environment
variable, a known issue found or fixed, and what the next step is. Keep the
"Stages and status" section accurate, so a new session can continue exactly
where the last one stopped. Tell the user in one short line that the file was
updated.

## Starting a new session — do this first
0. Read `HANDOFF.md` (short summary: rules, start commands, what is open,
   what to buy, what comes next), then this file.
1. Branch: `git fetch origin stage-1-data-collection && git checkout
   stage-1-data-collection && git pull` (a new session may start on another
   branch; all work lives on `stage-1-data-collection`).
2. `pip install -r requirements.txt`
3. Is the data there? `python -m scanner status`. If it lists tables such as
   `valuation_latest`, `fundamentals_latest`, `prices_daily` -> skip to 5.
   No data: `python -m scanner pull` downloads the latest snapshot from the
   private R2 bucket (a few minutes; see "Permanent data home"). Only if
   that fails, rebuild (step 4).
4. No data and no snapshot: rebuild, detached so the 2-hour limit on background
   commands does not kill it:
   `setsid nohup python -m scanner all > rebuild.log 2>&1 &`
   About 3 hours, free. It first restores the paid Claude results from
   `snapshots/claude/` (debt, captive finance arms, oil reserves, foreign
   interim results), so do NOT re-run `extract-debt`, `captive`, `oil` or
   `interim` (they cost money). Watch it: `grep "=== .* done\|failed" rebuild.log`.
   If it stops in the Yahoo step, run `setsid nohup python -m scanner yahoo > y.log 2>&1 &`
   (resumes), then `python -m scanner fundamentals` and `python -m scanner analyze`.
5. Check: `python -m pytest -q` (99 pass) and `python -m scanner analyze`
   (last run 2026-12-02: "Valued 2522 of 3099" with the new owner-earnings DCF; it also adds the stage 3
   probabilities from `data/raw/backtest/model_*.pkl`).
6. Stage 3 started (user, 2026-12-02): the user BOUGHT both EODHD plans on
   2026-12-02 (cancel Fundamentals around 2027-01-02). The key goes in the
   environment variable `SCANNER_EODHD_API_KEY` (set by the user in the
   environment settings). EODHD accepts the key ONLY as the `api_token`
   query parameter (no header), so the proxy's network secrets cannot be
   used. Never log a URL with the token (mask `api_token=` in logs and
   errors). Host eodhd.com is already allowed. First task: check what the
   key can reach (prices incl. delisted, fundamentals depth, filing dates,
   historical market cap, economic data / macro consensus).
   See "Stage 3" under "Stages and status". Open refinements are under "Still open".
7. After any paid Claude run: `python -m scanner snapshot`, then commit and
   push `snapshots/` with the code.

## Working with the user
- Reply in **Hebrew only** — every message, including short progress notes
  between steps (user's explicit request 2026-11-30). Short and simple. No
  long or complicated explanations. Code, commits and this file stay English.
  In the 2026-11-30 session replies slipped into English many times and the
  user had to ask again and again: before sending ANY message, check that it
  is Hebrew.
- The user wants maximum accuracy and honesty. Keep using "הערה כנה" notes for
  limitations; the user likes them. Never present made-up data as real.
- **Every problem found gets one of two outcomes, never neither** (user's
  rule, 2026-12-01): it is fixed, or it is written down in this file (under
  OPEN ISSUES / "Still open") with what it is and what would fix it. No
  problem may stay open without being recorded. Before ending a session,
  check that every problem mentioned in it is in one of the two states.
- Automatic scheduled runs are NOT wanted yet (user, 2026-12-01): the system
  is still being built; `daily` is run by hand when needed. Scheduling
  comes at stage 8 (renumbered 2026-12-07; was 7), when the system is ready.
- Do not start a new stage before the user agrees. Explain the plan first.
- **One summary only (user, 2026-12-03):** each new summary of "what was
  done / what is left" (HANDOFF.md, docs/open_items_he.md) REPLACES the
  previous one — rewrite or delete the old summary, never keep two side by
  side, so there is no confusion about the current state.
- **End EVERY message with a short bullet summary** of what was said /
  done / decided (user, 2026-12-07), so the user can follow everything.
- Never write the user's email or API keys into code, config, commits or chat.
- Commit and push work on branch `stage-1-data-collection` (the user's repo
  `ginoido/stock-scanner`). Commit messages end with the session attribution.

## Goal
A system that scans US stocks, finds stocks trading below or above fair value
(long / short), and gives the **probability that the conclusion is right**
(calibrated on history, stage 3). Not investment advice.
**The system must run continuously, not once** (user, 2026-11-30): it keeps
re-valuing companies and keeps finding under / over-valued stocks as prices
and filings change. Every step must therefore work incrementally (new prices
daily, new filings as they come, Claude only on new filings) — see stage 8 (automation).

## Agreed decisions
- Universe: US common stocks on Nasdaq/NYSE/CBOE, market cap > $300M, average
  daily dollar volume > $1M, no ETFs/SPACs/closed-end funds/preferreds
  (~3,100 companies). A separate micro-cap page may come later.
- Valuation per sector (banks, insurers, REITs, BDCs, oil sub-sectors,
  cyclicals, pre-revenue biotech each have their own model).
- Data: SEC (free), Yahoo (free, unofficial), FRED, FINRA, Damodaran, FDIC,
  ClinicalTrials.gov, EIA (needs free key, optional).
- Paid, agreed:
  - EODHD "EOD All World" ~$20/month (prices incl. delisted companies, news
    with sentiment) — buy at stage 3.
  - EODHD "Fundamentals" one month only (~$60) at stage 3, to download
    historical macro consensus (actual vs forecast since 2019), then cancel.
    In that month also cross-check the foreign filers' interim numbers that
    Claude read from 6-Ks (Yahoo quarterly statements are blocked, HTTP 401).
    The $20 EOD plan has prices / news only, no financial statements (check
    the plan page at purchase). Foreign statements stay SEC + Claude.
  - Claude API (user's key, spend cap $10/month, alert at $5): text
    extraction with claude-haiku-5-5 via the Batch API. Test on ~50 filings
    first and check accuracy before running on everything.
- Alerts via Telegram (stage 8). TradingView (user has paid) may send
  real-time alerts to Telegram.

## Environment
- Cloud environment `stock-scanner`: network allows the data hosts
  (www.meritshot.com, www.theinvestorspodcast.com added 2026-12-04 for
  the user's article links).
- Environment variables set by the user: `SEC_USER_AGENT`, `SCANNER_ANTHROPIC_API_KEY`,
  `SCANNER_EODHD_API_KEY` (from 2026-12-02; never print it).
  The Claude API key is read from `SCANNER_ANTHROPIC_API_KEY` (the name
  `ANTHROPIC_API_KEY` is reserved by the session and hidden from commands).
  Pass it to the SDK explicitly: `anthropic.Anthropic(api_key=os.environ["SCANNER_ANTHROPIC_API_KEY"])`.
  Never print it.
- Data lives in `data/` (git-ignored, ~1.5 GB) and is lost when the session's
  machine is reclaimed. Rebuild it with `python -m scanner all` (about 3 hours,
  see "Starting a new session"). The paid Claude results are kept in git under
  `snapshots/claude/` (~1.2 MB; `python -m scanner snapshot` / `restore`).
  Stage 7 will give data a permanent home.
- **Permanent data home (since 2026-12-01, user approved)** — see also
  "Accounts and security" below.
  - Where: private Cloudflare R2 bucket `stock-scanner-data` in the user's
    own free Cloudflare account (10 GB storage, 1M writes, 10M reads a month
    free; R2 needed a credit card on file even for the free plan; Cloudflare
    has no hard spending cap, expected cost $0; > 10 GB costs ~$0.015/GB a
    month). Data today ~1.3 GB on disk, 954 MB uploaded.
  - Code: `scanner/cloud.py`. `python -m scanner push` uploads only changed
    files (content-addressed `objects/<sha256>`, files > 90 MB in parts),
    writes a manifest per snapshot (`manifests/<UTC time>.json` +
    `latest.json`), keeps snapshots of the last 7 days (at least 3), deletes
    objects no kept snapshot uses, and saves one
    `history/valuation/<date>.parquet` per day forever (the system's own
    valuation history). `python -m scanner pull` downloads the latest,
    checks every checksum; `pull list`, `pull <manifest>` restores an older
    snapshot. **Run `push` after any run that changes data/.**
  - Directories with >= 200 files (today only `raw/sec/submissions`,
    ~3,200 JSON) go up as one reproducible .tar.gz, because the Cloudflare
    API allows 1,200 requests per 5 minutes (the first push failed on that;
    the code now also waits for the limit window to reset on HTTP 429).
  - Tested 2026-12-01: first push 954 MB in ~9 min; full pull into an empty
    dir 14 s, byte-identical to the original; push with no changes ~1 min;
    tests in `tests/test_cloud.py`.
  - What it solves: a machine reset no longer means a 3.5-hour rebuild.
    What it does NOT solve yet: refreshing the data (new prices, new
    filings) still means re-running the full 3.5-hour collection — the
    incremental daily update is the next task (open issue 8).
- **Daily incremental update (since 2026-12-01)**: `python -m scanner daily`
  (`scanner/daily.py`; `daily nopush` skips the upload). Needs data first
  (`pull`). Steps: slow sources only when due (`INTERVALS`: universe /
  insider / 13F / FDIC / trials weekly, short interest 3 days, macro daily;
  run times in `data/state.json`); prices = last month for all tickers
  merged into the history (`merge_prices`: split -> full re-download of
  that ticker, dividend -> old adjusted closes rescaled, new ticker -> full
  history); universe price / market cap / dollar volume moved to the latest
  close (`refresh_universe_prices` — before this the valuation used the
  price of the day the stock list was built!); SEC = only companies in the
  EDGAR daily form index since the last run (`sec-daily.through` in state)
  plus companies new to the list, rows replaced with pyarrow
  (`replace_rows`); XBRL instances only for filings not read before; Yahoo
  details for 1/5 of the list per weekday (crc32 group) + earnings from 3
  days before to 1 day after... (EARNINGS_DAYS) + new filers + new tickers,
  merged into the tables (a ticker Yahoo did not answer keeps its old rows);
  then fundamentals, analyze, push. Tests: `tests/test_daily.py`.
  First real run 2026-12-01: 40 min total (prices 2.5 min, SEC 157
  companies 1 min, XBRL 15 s, Yahoo 804 tickers 33 min, fundamentals 2.3
  min, analyze 16 s); push 88 s (761 MB changed: prices_daily, sec_facts,
  sec_filings, fundamentals are rewritten whole each day -> ~5 GB of 7-day
  snapshots in R2; optimisation later: split big tables by year / cik).
  Results vs the day before: median upside change 0.5 pp; RSI / OPFI got
  Yahoo's all-class market cap (correct); Vodafone interest expense fell
  from $2.6B to $71M after a new 6-K's XBRL (data issue, VOD now
  needs_review). The full `all` should still run about monthly (restated
  old filings, list changes).
- **Daily run 2026-12-01 evening — bug found and fixed**: `daily` was killed
  for lack of memory (14 GB) in the fundamentals step. Cause: the weekly
  `lease-rpages` step only re-read companies with NO lease figure, so on its
  second run it saved an empty table over the 32 figures of the first run;
  the empty all-null table then turned sec_facts' date columns into Python
  objects when concatenated (> 14 GB). Fixed: `lease_rpages.candidates`
  re-reads companies found earlier, `collect` keeps earlier figures it did
  not find again and saves typed columns; `fundamentals` adds the extra fact
  tables (`EXTRA_FACT_TABLES`) only when not empty, cast to sec_facts'
  types. The 32 figures were restored (20 re-read, identical; 14 from the
  R2 backup). fundamentals now 85 s. Test in tests/test_fixes.py (45 tests).
  After the fix: valued 2,737 of 3,099; data pushed to R2.
- **Paid Claude steps on new filings only (since 2026-12-01)**:
  `scanner/claude_daily.py`, run inside `daily` after the SEC step, or alone
  with `python -m scanner claude-daily [dry]`. interim: foreign filers'
  6-Ks of the last 30 days newer than their statements, each 6-K checked
  once (`interim_checked` in state; sets of earlier runs excluded), runs
  named `interim_dYYYYMMDD`, `interim.build` over all runs; debt: companies
  with debt from text or unknown whose latest 10-Q/10-K/20-F/40-F (last 15
  months) is not yet extracted, then an R-pages retry for those not found
  (`debt_dYYYYMMDD`, `debt_retry_dYYYYMMDD`; `combine_debt` now keeps one
  row per company AND period); captive: parents with a new 10-Q/10-K/20-F,
  3 runs on the new filings only (results merged into captive_results_N);
  oil: producers with a new annual report. Spending guard: estimate x2
  checked against DAY_BUDGET $0.50 and MONTH_BUDGET $4.00 (state
  `claude.spent`). Daily run names are snapshotted (`*_dYYYYMMDD*`).
  First run 2026-12-01: 793 6-Ks checked (one-time backlog, ~25 min of SEC
  requests), 26 with interim statements sent ($0.051); debt 7 + retry 2
  ($0.022); actual ~$0.07 (estimate $0.14). sec_facts_interim 334 -> 345
  companies. Debt unknown -> 0 (TNK 0, CSTM $1.8B, NTNX $1.35B, JOYY
  $10.7M, BEPC $16.8B).
- **Reporting currency fix (2026-12-01)**: `fundamentals.reporting_currency`
  took the most used currency over ALL history, so 12 companies that
  switched currency (DEO GBP->USD, YPF ARS->USD, RTO, FMS USD->EUR, GMAB,
  NBIS, VLRS, JOYY, CSTM, OR, SGML, ECX) lost every new number. Now the
  most used currency of the filings of the last 400 days. Valued 2,709 ->
  2,723, rankable 2,541 -> 2,553 (e.g. DEO -27%, JOYY +52%, CSTM +84%).
  Other companies moved through the peer groups (170 by > 1 pp, median ~1
  pp). Limitation: their history in the old currency is no longer used
  (10-year features shorter).
- **Accounts and security (set up by the user 2026-12-01)**:
  - GitHub: two-factor authentication enabled (authenticator app, recovery
    codes saved by the user). Repo `ginoido/stock-scanner` stays PUBLIC
    (user agreed after discussion): unlimited free GitHub Actions minutes;
    estimated need ~1,300 min/month (daily ~30 min + weekly heavy Yahoo
    ~2.5 h), more with several runs a day — a private repo has only 2,000
    free. Public means anyone can READ the code, not change it; keys live
    only in encrypted secrets. TODO at stage 8: branch protection on the
    main branches and "require approval for fork pull request workflows";
    never use `pull_request_target` workflows.
  - Cloudflare: account opened, two-factor authentication recommended and
    done by the user; R2 enabled; bucket `stock-scanner-data` (automatic
    location, private, no public access).
  - Two R2 API tokens:
    1. `stock-scanner` — "Object Read & Write", only bucket
       `stock-scanner-data`. Its S3 keys (Access Key ID / Secret Access Key)
       are kept by the user, NOT stored anywhere by us. It does NOT work
       with the Cloudflare REST API (tested: authentication error), only
       with the S3 API, which needs the secret inside the process (the
       session's proxy cannot sign S3 requests). Possible later use:
       GitHub Actions via S3 (narrower access).
    2. `stock-scanner-admin` — "Admin Read & Write" (all R2 buckets of the
       account; only one exists). Its token value is saved as a network
       secret for host api.cloudflare.com on the cloud environment
       `stock-scanner` (entered by the user in the secure form; the proxy
       adds it to requests; never in code, config, logs or chat). This is
       what `cloud.py` uses. For GitHub Actions (stage 8) set it as the
       repository secret `CLOUDFLARE_API_TOKEN`. If more R2 buckets are
       created later, reconsider its scope.
  - The Cloudflare account ID is not secret; `cloud.py` reads it from the
    API (or `SCANNER_R2_ACCOUNT_ID`).
- Full rebuild takes more than 2 hours (Yahoo step alone ~2h10m). A
  background command is killed at 2 hours, so run long steps detached:
  `setsid nohup python -m scanner yahoo > log 2>&1 &`. Since 2026-11-30 the
  Yahoo step saves every 250 tickers and a re-run within 24h resumes. Last full
  rebuild: 2026-12-01 (20:30 -> 00:04, ~3.5h, Yahoo 2h23m), all steps OK,
  26 tests pass. Valued 2,702 of 3,099; rankable 2,535; needs_review 167
  (166 extreme); median upside -9.6%; stale_report 111.

## Stages and status
**THE SYSTEM MAP (user's vision, 2026-12-07): `docs/system_map_he.md`
(visual: `docs/system_map_he.html`). Read it in every new session.**
Final output: each stock gets FOUR scores — (1) valuation: probability
the price reaches our fair value; (2) technical: probability of a rise;
(3) news / hot sectors: rank in its sector by the weight of the news;
(4) macro: expected effect of upcoming announcements — each on its OWN
page showing only that score, then ONE combined score (weights from what
predicted rises in history) on a combined "hot stocks" page ranked
hottest first (hot sector + technical up + price below fair value).
STAGES RENUMBERED 2026-12-07: 1 data (done), 2 fundamentals (done), 3
backtest + probabilities (done; NEW sub-task proposed: valuation score =
probability of reaching fair value), 4 technical (after 5), 5 NEXT: 5a
macro + macro page, 5b news / hot sectors + page, 6 combined score + hot
stocks page (NEW), 7 website (was 6), 8 automation + Telegram (was 7),
9 results tracking / paper trading (was 8). In older text below, "stage
7" = automation (now 8), "stage 6" = website (now 7).
1. Data collection — **done**.
2. Fundamental analysis by sector — **done** (2026-12-01; open items under
   "Still open" are refinements, each recorded):
   - done: clean point-in-time statements (`fundamentals.py`), metrics and
     Piotroski / Altman / Beneish (`metrics.py`), cost of capital, DCF,
     excess-return, fair-multiple regression, cycle normalization, biotech
     pipeline model, FX, predecessor CIKs, FDIC-only banks, data guards
     (`valuation.py`, `analysis.py`). Accuracy vs Yahoo on 300 companies:
     market cap 96%, revenue 87%, net income 84%, cash 81%, debt 72%.
   - Claude API extraction tasks (a, b, d done; c open) (`SCANNER_ANTHROPIC_API_KEY` in env):
     a) debt / net income for ~125 companies with company-specific XBRL tags
        (Ford, GM, Textron, Hertz...), flagged `debt_missing`;
     b) oil & gas PV-10 and proved reserves;
     c) text KPIs: same-store sales, REIT occupancy, backlog, net revenue
        retention;
     d) also re-collect SEC facts once (new IFRS revenue tag was added) —
        done 2026-11-30 (full rebuild).
   - Extraction test (2026-11-30, same 50 latest 10-Qs: 40 with known XBRL
     values, 10 `not_valued_debt_unknown`; Haiku 5.5 batch, ~$0.16 a run):
     | run | period | cash | debt | revenue | net income |
     | v1 | 40/40 | 39/40 | 32/40 | 30/40 | 32/40 |
     | v3 | 40/40 | 39/40 | 33/40 | 38/40 | 40/40 |
     v1 errors: took the nine-month column. Fixed in v2/v3: separate
     three-month and year-to-date fields; Claude lists every debt line
     (`debt_lines` with kind debt / finance_lease / other_obligation) and the
     code sums them. Of the 7 v3 debt "misses", 4 (Camden, Keurig Dr Pepper,
     Tanger, Core Scientific) match the balance sheet and the XBRL truth
     differs; real model errors: Lionsgate film obligations counted as debt,
     American Superconductor lease called finance lease, Cadiz related-party
     debt (debatable). Debt found for 8/10 debt-unknown companies (other 2,
     UTHR and Pandora, truly have no debt).
   - a) DONE 2026-11-30 — debt for companies without a usable XBRL debt tag:
     `python -m scanner extract-debt prepare|submit|collect` (latest
     10-Q/10-K/20-F text) plus a retry on R pages (`extract.r_pages_text`,
     SEC's XBRL-rendered statements; used for 40-F filers and 20-Fs whose
     balance sheet is not in the main text). Runs combined into table
     `debt_extracted`; `analyze` uses it only where XBRL debt is missing,
     same period end, converted if the currency differs (`debt_from_text`
     flag + warning). Label rules after Claude (`extract.line_kind`): film /
     royalty / derivative / sale-leaseback lines -> other obligations, a
     lease line without "finance"/"capital" -> operating (dropped). Test v3
     re-scored with the rules: debt 34/40. Empty debt list = zero only if
     Claude saw the balance sheet (`balance_sheet_found`). Debt-unknown
     129 -> 2 (AUGO no R pages, HSLV period mismatch). Cost ~$0.42.
   - DONE 2026-11-30 — SEC companyfacts was missing the latest filing's
     numbers for ~1 in 3 foreign filers (112 latest 20-Fs incl. TSMC, 13
     40-Fs, some 10-K/10-Q), so their statements were a year old. New step
     `sec-instances` (in `all`, after `sec`) reads the filing's own XBRL
     instance (`sources/xbrl_instance.py`) -> table `sec_facts_instances`,
     added by `fundamentals`. Latest period moved forward for 165 companies.
   - DONE 2026-11-30 — FX for 25 currencies FRED lacks (ARS, CLP, PHP, IDR,
     KZT, TRY, VND...) from Yahoo, 5-day median (`fx.collect_yahoo_fx`, run
     in the `macro` step, table `fx_yahoo`). Before this those companies
     could not be valued at all.
   - DONE 2026-11-30 (user approved) — captive finance arms valued apart
     (`captive.py`, `python -m scanner captive prepare|run|build`, not in
     `all` because it costs ~$0.21: 3 runs at effort high, a number kept only
     if 2 runs agree within 5%). Claude reads the parent's latest filing
     (plus passages about the arm): finance-arm debt / cash / equity /
     receivables / net income and the industrial side's debt / cash /
     revenue / operating cash flow / capex; the arms' own SEC filings fill
     missing equity / income. Sum of the parts: industrial debt and cash;
     DCF margin = the industrial side's printed FCF margin (else consolidated
     less the arm's profit); only equity multiples in the relative model;
     finance arm = equity x (ROE-g)/(ke-g), P/B clipped 0.5-2. Separated:
     CAT, F, GM, DE, PCAR, CNH, HOG, SNA, TM, TXT, KMX (KMX arm equity
     estimated = receivables - debt). Not separable (no split printed):
     HMC, STLA -> `needs_review`. IBM unchanged (arm income missing, arm
     <20% of debt). Warnings: captive_finance_sum_of_parts /
     captive_finance_not_separated.
   - DONE 2026-11-30 (user asked to fix the auto peer group) — the cause was
     NOT Tesla (auto peer median P/E 17.9, outliers trimmed) but the
     fair-multiple regression: sector-level dummies (a carmaker priced like
     restaurants), depressed earnings read as "deserves a high P/E", R2 only
     ~0.3. Fixed in `valuation.relative` / `fair_multiple`: sub-industry
     dummies (>= 15 companies), fitted multiple pulled halfway to the peers
     (geometric mean) and kept within peers' 10th-90th percentile; P/B and
     P/TBV from justified P/B = (ROE-g)/(ke-g) within the peer range.
     Effect (rankable companies): median upside -5.3% -> -8.6%, share up
     >50% 22.1% -> 19.7%, down >30% 28.5% -> 31.8%. GM +183% -> +131%,
     MSFT -7% -> -28%, MGA +118% -> +84%.
   - Known, not a data error: GM still +131% because its real FCF (~$11B,
     16% FCF yield) looks cheap to both DCF and P/FCF; the market prices
     tariff / EV / cycle risk. Stage 3 calibration should judge such cases.
     Ford has no fair value (industrial FCF negative in 2026, no positive
     earnings). Valued 2,694 of 3,088.
   - DONE 2026-11-30 (user: "solve the open issues"):
     - Debt unknown 2 -> 0: HSLV changed its fiscal year (15-month period,
       now annualized as a "TP" period in `fundamentals.build_flows`); AUGO's
       XBRL is only in its 20-F/A (retry now picks amended filings).
     - Captive: 3 runs at effort high with a 2-of-3 agreement rule (single
       low-effort runs were unstable). Toyota, Caterpillar, CarMax
       (equity estimated = receivables - debt), Textron now separated. Honda
       and Stellantis really print no finance-arm split -> stay needs_review.
     - Vehicle makers (SIC 3711) are their own group `auto_manufacturers`,
       valued only on DCF + P/B justified by their own ROE (peer multiples of
       Tesla / Ferrari / EV start-ups mean nothing for Toyota / GM). Parts
       suppliers stay in `automotive`.
     - `analysis.fix_market_cap`: market cap replaced by Yahoo's all-class
       value when that is >1.5x ours (Up-C / several share classes: IBKR, BX,
       TPG...; share count changed by a merger: KMB, WAT, SNDK). 45 companies,
       warning `market_cap_all_classes`.
     - Extreme results (upside >300% or < -90%): 165, kept in needs_review.
       Checked against Yahoo: most are foreign filers where Yahoo's own P/B
       is wrong (currency mix, e.g. Ecopetrol), distressed companies valued
       at 0, or genuine model-vs-market disagreements; they need case-by-case
       review (website "why this could be wrong").
     - Known model view, not a data error: DCF sees GM (+90%) and Toyota
       (+89%) as cheap because of high real FCF; stage 3 to judge.
   - b) oil & gas reserves — DONE 2026-11-30 (`oil.py`, `python -m scanner
     oil xbrl|run|build`, not in `all`; full run cost ~$0.19). XBRL
     instances give the standardized measure (SM) for 31 of 77 producers
     (companyfacts has almost none after 2018); Claude (Haiku 5.5, effort
     high, passages around reserve keywords, 40-F exhibits) gives SM, PV-10,
     reserves, production, SEC prices. Test on 20: SM 19/20 exact. Volumes
     copied with their printed unit, converted in code; check in USD: SM per
     boe > $200 -> volumes x1000 (YPF), < $0.1 or SM <= 0 -> reserves_suspect,
     not used (VIST, NUAI). Table `oil_reserves`: SM for 59, reserves for 52.
     Refiners correctly have none. Valuation (`analysis.add_oil_reserves`,
     `valuation.combine`): only for producers whose production (x $55/boe)
     is >= 60% of revenue (`nav_eligible`, 44 companies) — integrated majors
     by SIC as E&P (Shell, Eni, Petrobras, Ecopetrol) excluded: NAV = SM
     (x0.8 / 1 / 1.2 for low/base/high) - net debt, averaged with the DCF,
     plus the EV / SM multiple. Oil extremes 22 -> 16; EOG +35% -> -2%,
     FANG +125% -> +38%, DVN +192% -> +75%. COP has no production figure
     -> NAV not used for it.
   - Foreign filers with stale statements — DONE 2026-11-30: 441 companies
     (TSMC, ASML, SAP, Toyota, Alibaba...; 160 worth > $10B) had statements
     ~11 months old (annual 20-F / 40-F only). Now 108.
     - Free: 6-K / 6-K/A kept from companyfacts (21 companies tag 6-K XBRL).
       SEC facts streamed to disk (`sec.collect_companies`; the process was
       killed for memory before).
     - `interim.py` (`python -m scanner interim prepare|run|build`, not in
       `all`; full run $0.82): finds the newest 6-K with interim statements
       (368 of 425 found; ~25 min of SEC requests), Claude (Haiku 5.5,
       effort high) extracts year-to-date (this and last year) and balance
       sheet numbers -> `sec_facts_interim`, added by `fundamentals` (TTM =
       last FY + YTD - prior YTD). RMB = CNY; another report currency is
       converted (flows at the period's average rate, stocks at the end);
       12-month reports (fiscal year ending mid-year, e.g. Amdocs) = FY.
     - Checks before use (`interim.sanity`, table `interim_checks`): balance
       sheet (net assets not below parent equity by >10% of assets, signs),
       last year's YTD revenue must fit the last ANNUAL statements (30%
       pro-rata to 105% of FY; catches wrong column / scale without
       punishing real growth), trailing revenue 0.2x-5x. 14 rejected, all
       justified (banks / insurers / fintechs: other revenue definition;
       GSK, Polestar sign errors; Infosys reports in crore = 1e7, a scale
       the code does not know).
     - Every number must appear as printed in the report text (`in_text`):
       99.6% of 8,004 did; the rest are dropped.
     - Accuracy test vs 6-K XBRL: 17 companies, 93 of 97 numbers exact
       (`interim.accuracy`). Yahoo quarterly statements are blocked (HTTP
       401), so no Yahoo cross-check; to be cross-checked with EODHD
       Fundamentals in stage 3.
     - Result: 334 companies updated (e.g. TSM, ASML, SAP, TM, PBR to Sep
       2026). Valued 2,697; rankable 2,532; extreme results 164 (they rose
       because several companies near +300% crossed it with new data; no
       data errors found in them).
   - OPEN ISSUES to discuss with the user (state at the end of 2026-11-30):
     1. (Now 54, see 3c.) 108 foreign filers still had ~11-month-old statements: 57 with no
        interim statements found in their last 12 6-Ks (check why, e.g.
        Novartis, Novo Nordisk, Unilever), 11 that publish only the last
        quarter (no year-to-date; would need 4 quarters), 14 rejected by the
        checks (banks / insurers / fintechs, GSK and Polestar sign errors,
        Infosys reports in crore = 1e7, a scale the code does not know).
     2. DONE 2026-12-01: foreign financials get their own interim check
        (total assets and profit instead of revenue), see 3b.
     3. DONE 2026-12-01 (extreme results). Column `review_reason`
        (`valuation.review_reasons`, only for needs_review rows): known
        situations where the models are often wrong — corporate_action,
        captive_not_separated, negative_equity, value_below_debt (fair value
        <= 0), far_below_price (< 10% of price), very_high_fcf_yield (> 15%),
        losses_or_negative_fcf, depressed_earnings (net margin < half its
        10-y median), models_disagree, stale_report, foreign_statements,
        commodity_cycle, debt_from_text; "unexplained" if none (1 left: ZIM).
        Hand-checking the largest found FOUR systemic bugs, all fixed:
        a) 3-year / 10-year history windows counted ROWS (12 / 40), assuming
           quarters: for annual-only (foreign) filers that was 12 / 40
           YEARS (JD revenue growth "92%/yr", TSM 82%, BABA 117%). Now by
           date (`_rolling_median`, 1100 / 3660 days; 3-year revenue CAGR
           from the period nearest 3 years back, +-200 days, over the real
           time between). Test in tests/test_valuation.py. Foreign filers
           moved by a median 6.8 pp (JD +414% -> +177%, BABA +174% -> +19%).
        b) DCF starting growth extrapolated acquisitions (ONEOK 3-y revenue
           growth +35%/yr, Cigna +15%): now analysts' next-year revenue
           growth (Yahoo `+1y`, >= 3 analysts; 2,201 companies), else the
           history (`analysis.add_consensus`). OKE +340% -> +21%. In
           backtests no past consensus exists -> history is used there.
        c) IFRS free cash flow ignored lease payments (IFRS 16: financing)
           and intangible capex (spectrum, software): new line items
           `lease_payments`, `capex_intangibles` (IFRS only), plus
           `new_lease_liabilities` / `lease_liabilities` as an estimate when
           the payment tag is company-specific (Vodafone; flag
           `lease_payments_estimated`, 4 companies); carried forward from
           the last annual figure for 6-K interim periods
           (`metrics._carry`). Needed a SEC re-collect. FCF changed for 209
           companies (median -6%): VOD +863% -> +51%, AZN +72% -> -5%, NVO
           +191% -> +73%, GSK +147% -> +76%, BHP +120% -> +14%.
        d) Split / spin-off after the latest statements (Yahoo books a
           spin-off as a "split"): `analysis.corporate_actions`, warning
           `corporate_action_after_statements`, needs_review (10: CTVA after
           its 2026 separation was +591% vs pre-spin statements, SCCO stock
           dividend, MOD, SENEA, ARAY, MSGK, LU, SPWR, TJGC, BUUU).
        Result: needs_review 170 -> 161 (extreme 153), rankable 2,553 ->
        2,565; median upside -9.9%; >50% 18.7%; <-30% 31.4%.
        Checked by hand, model views / limitations (NOT data errors),
        recorded so they are not forgotten:
        - TSLA -94%, AXON -90%, NBIS, TLN, DKNG, AUR: prices imply growth
          the models do not see (far_below_price).
        - APD -95%: 2025 impairments depress earnings and 3-y FCF is
          negative from project capex -> no DCF, P/E on depressed EPS.
          Possible fix: earnings before impairments / normalized capex.
        - JBS -100%, TU (Telus) -100%, QXO -100%: debt above the DCF value
          (FCF ~0 after capex / leases, or a big debt-funded acquisition).
          Telus lease payments are untagged and not estimated (no
          new-lease tag) — check Telus FCF later.
        - WSE (Wise) +1125%, OSCR +406%, WU, LYFT, ADT: very_high_fcf_yield.
          For payment companies and insurers operating cash flow includes
          customer funds / float — OPEN: exclude customer-fund movements
          (fintechs) and reserve build (insurers) from FCF.
        - SMCI +653%, KEP +397%, SUZ +377%, CI +236%: loss / cycle /
          regulated / low-WACC model views; stage 3 calibration to judge.
        - HMC, STLA: captive arm not separated (issue 4).
        - Vodafone TTM interest expense from a 6-K is wrong ($63M); it only
          affects the interest add-back in FCFF (small) — OPEN.
     3b. DONE 2026-12-01 (user: "fix first what can be fixed with high
        confidence"):
        - Unusual impairments / restructuring added back (new line item
          `special_charges`, largest tag of the period, needed a SEC
          re-collect; `analysis.add_back_special_charges`): only when > 2%
          of revenue AND > 3x the company's own 10-year median
          (`special_ratio_10y`), so serial restructurers are not adjusted;
          to EBIT / EBITDA in full, to net income after 21% tax; reported
          figure kept in `ttm_net_income_reported`; warning
          `special_charges_added_back`. 203 companies (APD -95% -> -48%,
          PFE -15% -> +36%, CARR -36% -> -11%, GM / F / HMC / INTC too).
        - Interest expense sanity (`analysis.fix_interest`): a > 80% fall in
          a year with debt within +-30% -> year-ago figure, warning
          `interest_replaced` (9 companies in the latest snapshot, VOD
          included; 436 company-periods in all history).
        - Interim (6-K) build (`interim.build`): `fix_signs` (liabilities in
          brackets: GSK; liabilities / equity swapped: Polestar), scales
          `lakh` / `crore` (`extract.SCALES`, `text_scale` when the report
          says "in ... crore": Infosys), Indian digit grouping in `in_text`
          (1,63,480), the company's CURRENT reporting currency instead of
          the one stored in the set (YPF, GMAB, NBIS, JOYY, ECX, SGML had
          switched), financials (sector Financials) checked on total assets
          (0.5-2x the annual) and prior year-to-date profit instead of
          revenue (issue 2), and report texts downloaded when missing
          (`_doc_text_path`) — on a new machine the "number printed in the
          report" check was silently SKIPPED before; now a report without
          text is not used ("no report text").
          Rejected 14 -> 6 (all justified: ASR probably a quarter read as a
          half year, BEPC balance does not tie, IVA / NFGC / CSHR / RZLV
          odd small companies). sec_facts_interim 345 -> 352 companies.
        - Tests: tests/test_fixes.py.
        Result: valued 2,728, rankable 2,571, needs_review 159; median
        upside -10.0%; 308 companies moved > 5 pp (add-backs and peers).
     3c. DONE 2026-12-01 (user: "do everything that can be done now"):
        - Fintech / health-insurer FCF (`analysis.cap_float_fcf`): for
          managed care, SIC 6099/6141/6153/6199, and SIC 7389 companies with
          operating cash flow > 3x net income, FCF capped at net income +
          D&A - capex (customer funds / claims payable are not theirs).
          Warning `fcf_capped_customer_funds`, 54 companies. WSE +1124% ->
          +190%, OSCR +393% -> +116%, CNC +164% -> +51%. WU unchanged
          (+343%: its cash flow is only 1.4x profit; a model view).
        - No cash-flow statement in an interim period (`metrics`):
          operating cash flow and capex at the last known share of revenue,
          warning `cash_flow_estimated` (48 companies).
        - Missing capex tag: new tags (IFRS combined PP&E + intangibles tag
          used by SAP / BP / Sony / Rio, PaymentsToAcquireOtherProductive
          Assets (Verizon), ...MachineryAndEquipment), and when still
          missing in a capital-intensive business: change in net PP&E +
          depreciation (else depreciation), flag `capex_estimated`
          (Essential Utilities uses a company tag since 2018). YPF now
          valued (-46%), INFY +95% -> +40%.
        - Growth capex (`valuation.history_features` fcff_maint_margin_3y,
          `dcf`): when the 3-y FCF margin is <= 0 only because capex is
          > 1.5x depreciation, the DCF uses depreciation as maintenance
          capex; warning `growth_capex_normalized` (87). APD gets a DCF
          ($26B; fair value $31B vs $71B price, -56%).
        - Special charges: only the part ABOVE the company's usual level is
          added back (Pfizer writes off acquired R&D every year, ~4.5% of
          revenue): PFE +36% -> +20%.
        - Companies that switched reporting currency keep their history:
          old-currency facts converted at the period-end rate where no
          new-currency figure exists (`fundamentals.convert_switched_
          currency`, only for real switches; 8,150 facts, 16 companies).
        - IFRS lease payments from SEC's rendered cash-flow page
          (`scanner/lease_rpages.py`, step `lease-rpages` in `all`, weekly
          in `daily`, table `sec_facts_rpages`): 32 of 80 IFRS filers with
          no lease-payment tag (UL EUR 301M, RCI CAD 559M, ZIM $1.44B...).
          The others show no separate line (Telus puts leases in debt).
        - Interim search widened (`interim.find_interim`): up to 60 6-Ks
          (big companies file daily buyback notices), documents < 20 KB
          skipped by their index size, more wordings ("Q3 2026", "9M",
          "half year", "nine months"), and several documents of one 6-K
          sent together when the MD&A and the statements are separate
          exhibits (Canadian filers: CNQ, PAAS...; `_pick_docs`). Run
          `interim_more_d20261201`: 49 reports found (SHEL, BP, HSBC, NVO,
          UL, BTI, EQNR, ERIC, RYAAY, HDB...), cost $0.123. sec_facts_
          interim 352 -> 388 companies; stale foreign filers 89 -> 54.
        - XBRL instances without XBRL are remembered for 30 days
          (`sec-instances-none` in state) instead of retried daily.
        - Tests: tests/test_fixes.py (8), 42 in all.
        Result: valued 2,736, rankable 2,575, needs_review 163; median
        upside -10.1%, >50% 18.9%, <-30% 31.8%.
        Claude spend December so far ~$0.22 (estimates in state).
        Then lease double counting and negative liabilities fixed (see
        "Still open" below): rankable 2,575, median -10.1%.
     4. Honda / Stellantis finance arms not separated (no split printed);
        option: estimate from segment data, flagged.
     5. Model questions for stage 3: GM / Toyota look cheap on DCF (high
        real FCF); the model became more pessimistic overall (median upside
        about -10%). Only calibration on history can judge.
     6. DONE 2026-12-01 — the paid steps run only on new filings
        (`claude_daily.py`) and data/ has a permanent home (R2).
     7. DONE 2026-12-01 — c) text KPIs (`scanner/kpi.py`, `python -m
        scanner kpi test|run|build`; daily on new filings via
        `claude_daily.run_kpi`). One KPI per sub-industry group from the
        latest 10-Q / 10-K / 20-F / 40-F: same_store_sales (retail,
        restaurants, apparel, staples / auto / drug retail), occupancy (REITs,
        real-estate operators), backlog (aerospace & defense, machinery,
        construction & engineering, homebuilders; money only, never a count
        of homes), net_revenue_retention (software, internet). Only
        passages around keywords are sent (40k chars, windows with the most
        figures first — the first mentions are usually risk factors). Kept
        only if the value is printed in the passages, Claude's quote is
        found there (letters / digits compared), within a plausible range,
        backlog with a currency. Haiku 5.5, effort high.
        Test on 52 companies (3 tries, ~$0.04): 18 usable, all 18 correct
        by hand; misses are mostly real (the KPI is not in the 10-Q:
        Cousins' occupancy is in a supplement, many SaaS 10-Qs give no NRR).
        Full run `kpi_all`: 763 companies, 476 with KPI passages, 309 usable
        (backlog 103, occupancy 88, same-store sales 73, NRR 45), cost
        $0.194. Random hand check of 15: 14 right, 1 doubtful (ARCO: a table
        row with many columns; 13.0% may be another column) -> ~93%.
        `analysis.add_kpis` joins kpi_name / kpi_value / kpi_period and
        backlog_to_revenue (USD backlogs; median 0.94x); warnings
        comparable_sales_falling (< -3%, 9), low_occupancy (< 85%, 14),
        net_retention_below_100 (6). KPIs do NOT change fair values yet; they
        are features for stage 3. Missing passages are rebuilt from the
        filing in `kpi.build` (new machine). Snapshot includes kpi tables.
        Coverage limit: ~40% of the group companies.
     8. DONE 2026-12-01 — permanent data home (R2), incremental daily
        update, Claude only on new filings (see Environment).
     9. DONE 2026-12-01: 14 companies were `not_valued_debt_unknown` because
        `interim` moved their period to a 2026 6-K (no debt lines) while
        `debt_extracted` was for 2025-12-31. `analysis.add_extracted_debt`
        now falls back to the latest earlier extracted debt (<= 400 days,
        `STALE_DEBT_DAYS`), converted at its own period-end rate, warning
        `debt_stale`. 10 companies valued again (GRVY, WPM, GAU, SBLK, DQ,
        BWAY, SNDL, GROY, ONON, KSPI; debts look right: WPM / ONON / GRVY
        zero, SBLK $1.06B). Still not valued: TNK, JOYY, CSTM, BEPC (never
        extracted; would need a small paid `extract-debt` run).
        Valued 2,709 of 3,099; rankable 2,542.
     Claude API spend so far: ~$2.6 in November; December so far ~$0.45
     actual (state estimate x2: $0.65)
     (2026-12-01, daily steps).
   - Still open after 2026-12-01 (besides 1-7 above):
     - Issue 8 DONE 2026-12-01: data home (R2), incremental daily update
       (40 min), paid Claude steps on new filings only. Not scheduled yet
       by the user's choice (stage 8).
     - BEPC still has no value: negative equity and losses (model cannot
       value it; correct, not a data error).
     - Claude cost tracking is an estimate (x2 safety); actual cost is in
       the logs ("cost ~$"), not stored per run except extract usage json.
     - DONE: Vodafone interest (fix_interest), APD-type one-off charges
       (add_back_special_charges), GSK / Polestar / Infosys interim, foreign
       financials' interim check, currency switch in interim sets.
     - DONE 3c: fintech / insurer FCF, interim cash flow, missing capex,
       growth capex, Pfizer-type recurring write-offs, currency history,
       wider interim search, XBRL retry memory.
     - DONE 2026-12-01 — IFRS lease double counting: `lease_rpages.
       collect_presentation` reads each IFRS filer's balance-sheet R page
       (table `lease_presentation`, 281 filers): no lease line on the face
       = leases inside a debt line (109; Telus, Vodafone, Unilever, SAP);
       BP shows them apart. Where leases are inside debt AND their payments
       are off FCF, lease liabilities are taken out of debt
       (`metrics`, warning `lease_removed_from_debt`, 79 companies). VOD
       +65% -> +91%. Runs with step `lease-rpages`.
     - DONE 2026-12-01 — negative liabilities: some UK filers tag
       liabilities as negative numbers (GSK borrowings -21.7B, Pearson,
       WPP, IHG, Polestar), so their debt counted as CASH and inflated the
       value. `analysis.fix_liability_signs` makes debt / liability items
       positive (382 values in all history; minority interest untouched,
       it can be negative). WPP +250% -> +69%, IHG -20% -> -39%, PSO
       +34% -> +14%. Test in tests/test_fixes.py.
     - CLOSED 2026-12-03 (hand check) — GSK debt: no conflict. The
       21.7B GBP long-term borrowings are real (Q3 2026 6-K, after buying
       Nuvalent / RAPT / 35Pharma; gross debt 23.7B = 2.0B short + 21.7B
       long, net debt 20.7B), and the 14.45B "Borrowings" tag of the 2025
       20-F is GSK's NET debt, not total borrowings (LT 14.7B + ST 3.0B).
       Ours: total debt $30.3B = GBP 23.7B; long_term_debt_total picks the
       largest tag, so the net-debt tag never wins. No change.
     - OPEN — 54 foreign filers still stale: no interim statements found
       even with the wider search (e.g. NVS picked a March bond document;
       Novartis Q3 not found), 8 rejected by the checks (ASR, BEPC, IVA,
       NFGC, CSHR, RZLV, LKFT, SLGL — all justified).
     - OPEN — 48 IFRS filers have no lease-payment figure at all (no tag,
       no separate cash-flow line); FCF may be overstated for the ones not
       carrying leases in debt.
     - Model view, not data: oil majors with heavy capex look expensive on
       mid-cycle margins (EQNR -70%) while BP +65%; stage 3 to judge. WU
       +343%, ZIM +325%: model views.
     - ADT: subscriber-acquisition costs may sit outside capex (FCF high).
     - DONE: TNK, JOYY, CSTM, BEPC debt extracted by the daily Claude step.
     - Risk: Yahoo may block requests from GitHub Actions servers (only a
       test will tell); fallback EODHD at stage 3.
     - Stage 8 security TODO: branch protection, fork PR approval.
     - Not collected: SEC facts of delisted companies (needed for the
       stage 3 backtest; free from SEC companyfacts).
   - **next** (user approved order 2026-12-01): 9, 8, 3, 2, 7 done; 1
     mostly (54 stale left); lease double counting done. Stage 2 is
     essentially complete; remaining items are listed under "Still open".
     Next: stage 3 (backtest and probabilities) — needs the user's OK and
     the EODHD purchase; explain the plan first.
   - Earlier plan: discuss the open issues above with the user (the user said
     they want to decide together), then c) text KPIs (same-store sales,
     REIT occupancy, backlog, net revenue retention).
   - `prices_benchmarks` (SPY, QQQ, sector ETFs) is now built by the
     `prices` step (was missing from code; analyze failed on rebuild).
   - DONE 2026-11-30 — old "known issues" Tanger and Molson Coors (they were
     NOT actually kept out of rankings any more):
     - Tanger: its 10-K numbers carry dei:LegalEntityAxis (combined filing
       with its operating partnership), so companyfacts keeps only 14 of
       them. `xbrl_instance` now (a) reads every filing since 2025 with
       fewer than 25 financial facts in companyfacts, not only the latest
       per form (an amendment hid the original 10-K), and (b) takes the
       registrant's own LegalEntityAxis member as its numbers. SKT -78% ->
       -39% (revenue, FFO now present).
     - Molson Coors: data correct; DCF assumed 3% growth forever for a
       shrinking business. Terminal growth is now own 3-year growth + 2%,
       between 0 and 3% (`valuation.dcf`). TAP +209% -> +114% (rest is P/E
       vs peers; the market prices beer-volume decline).
3. Backtest and probabilities — **built 2026-12-02** (see "Backtest built"
   below; results weak, discuss next steps with the user). (Needed EODHD purchase; pre-2009 statements via
   Claude API extraction, ~$100-150 one-time, needs a higher spend cap).
   Stage 3 plan given to the user 2026-12-01 (waiting for OK): (1) buy EODHD
   EOD All World ($20/month), key via secure form; prices incl. delisted
   since 2009; (2) rebuild the valuation monthly as of past dates from
   `fundamentals_pit` (only filings filed before that date, history growth
   instead of consensus, past market caps); (3) measure the return 6 / 12 /
   24 months later vs SPY and sector ETF, by upside bucket, sector, warning
   flags; (4) calibrate a probability that "cheap" / "expensive" is right
   (isotonic / logistic, train on old years, test on newer); (5) show it
   per stock; (6) check model views (GM, oil, Tesla, median -10%).
   DECIDED by the user 2026-12-02: stage 3 started; buy BOTH EODHD plans
   now — EOD All World $20/month ongoing, Fundamentals $60 one month only
   (then cancel). Pre-2009: first try EODHD Fundamentals (30+ years for
   ~11,000 major US tickers, 10 years for small ones). Limits to check in
   the paid month: fundamentals of delisted companies only for those
   delisted after 2018 (so 2008-crisis failures are missing -> survivorship
   bias before 2009), and whether EODHD keeps filing dates / original (not
   restated) numbers (else look-ahead). Claude pre-2009 extraction
   ($100-150) only if EODHD is not enough, and only with the user's OK.
   Checked 2026-12-02 (EODHD help/plans page): the Fundamentals plan does
   NOT include end-of-day prices, so it cannot replace the $20 plan; both
   together ~$80 for the first month (All-In-One ~$100 has both too). Then
   cancel Fundamentals and keep EOD All World.
   **EODHD key checked 2026-12-02** (`scanner/sources/eodhd.py`: `get()`,
   token masked by `mask()` in every error; test tests/test_eodhd.py; 46
   tests). Account: paid, 100,000 calls/day. Findings:
   - Prices incl. delisted: yes. Delisted list has 16,726 common stocks on
     NASDAQ / NYSE / NYSE MKT / AMEX; a reused ticker gets `_old`
     (DELL_old = old Dell, 2013 buyout). LEH (2008), HNZ (2013) prices
     there. EOD for AAPL from 2000.
   - Fundamentals: AAPL quarterly back to 1985, small companies to ~2003-07
     or their listing. Rows carry `filing_date`, but in old rows (AAPL
     before ~1994) and some later ones it equals the period end (unknown).
     Original vs restated: on 40 SEC quarters later restated (net income
     moved > 5%), EODHD had the ORIGINAL number in 24, the RESTATED one in
     15 (1 other), while its filing_date was the original one in 33 ->
     ~40% look-ahead risk on restated quarters. So: 2009+ backtest uses our
     own SEC point-in-time data; EODHD fundamentals only pre-2009, marked
     "less reliable".
   - Fundamentals of delisted companies: only those delisted ~2019+ (CELG,
     TWTR yes; LEH 2008, HNZ 2013 none) -> survivorship bias in EODHD
     fundamentals before 2019 (prices are fine).
   - Historical market cap endpoint: weekly, only from 2021 -> not useful;
     compute shares x price instead.
   - Insider transactions, news: available.
   - Macro consensus (economic-events, US): from 2019-01-01 only, actual +
     estimate + previous, ~2,500-5,000 events a year. Full consensus
     2019-2026 for CPI / core CPI (mom, yoy), payrolls, unemployment, GDP
     qoq, Fed decisions, ISM PMI, retail sales, PCE. Max 1,000 rows per call
     -> download in half-month windows. Before 2019: OPEN, other source
     needed (stage 5).
   - Foreign filers' interim numbers (Claude from 6-Ks) vs EODHD: 40
     companies, 92 balance-sheet values: 86 within 2%, 6 differ (TGB: EODHD
     ~0.7x, looks converted to USD but labelled CAD -> EODHD error; GDS
     equity; cash definitions VIV, JOYY, FINV), 3 missing in EODHD (NTB).
     Claude's interim numbers confirmed.
   - ~1,200 of 100,000 daily calls used for the checks.
   **Backtest built and run 2026-12-02 (user approved the plan)** —
   `scanner/backtest.py`, `python -m scanner backtest <action>`, run in this
   order (all free; ~1.5 h in all; EODHD ~35,000 calls):
   1. `prices`: EODHD daily close / adjusted close / volume since 2007 for
      22,599 US common-stock codes (5,873 listed, 16,726 delisted) ->
      `bt_prices` (33.7M rows, 18,249 codes with data, 400 MB) + SPY and
      sector ETFs `bt_benchmarks`. Resumable (parts + done.json). Rate
      limiter 800 calls/min (EODHD limit 1,000/min; HTTP 429 seen before).
   2. `map`: code -> SEC CIK (`bt_cik_map`) for 10,697 codes that ever
      traded > $1M a day since mid-2009: by SEC ticker file 4,458 (listed),
      by company name vs every name used in SEC `xbrl.idx` 2009-2026
      (`bt_xbrl_filers`) with filing dates overlapping the trading span
      4,279 (hand check 15/15 right), ambiguous 93, not found 1,960 (1,568
      plausible stocks; mostly small; rest units / warrants / odd foreign
      lines). LIMITATION: the unmatched are missing from the backtest
      (some survivorship bias). Fix later: EODHD fundamentals General.CIK
      for those delisted 2019+.
   3. `sec`: SEC profiles / filings / facts for 4,498 companies not in
      today's data -> `sec_profiles_bt`, `sec_filings_bt`, `sec_facts_bt`
      (`sec.collect_companies(..., suffix="_bt")`); 20 min.
   4. `fundamentals`: point-in-time statements for them ->
      `fundamentals_pit_bt` (131,546 company-periods, 4,384 companies).
   5. `splits`: EODHD official split list -> `bt_splits_eodhd`. EODHD also
      books SPIN-OFFS as splits (Corteva 2026 "1333/200"): only clean
      ratios kept (`real_split`, reduced num/den <= 50): 5,302 of 6,329.
   6. `panel`: month-end and week-end price per CIK (most traded code),
      63-day median dollar volume, split index -> `bt_prices_month`,
      `bt_prices_week` (7,605 companies).
   7. `run`: valuation at each month end 2010-01 .. 2026-11 with the SAME
      code as `analyze` (`snapshot`): statements from fundamentals_pit (as
      first published, by available_date; stale > 450 days dropped), no
      analysts' consensus (history growth), no captive / oil / KPI / trial
      data (only exist for today), universe = dollar volume > $1M and
      market cap > $300M at that date. Market cap = shares x split ratio x
      price; shares = balance-sheet count only when within 25% of the
      diluted average (PSEG tagged a subsidiary's 132M), else the diluted
      average; ADR / share-class ratio from today (foreign filers always,
      others only if > 30% from 1; foreign filers without one are left
      out); new listings wait for the first report after the IPO; market
      caps with daily turnover < 0.001% dropped (XBRL scale errors, RPAY).
      Check vs today: 87% within 20% of today's market cap one month
      apart, 0.4% off by > 2x; upside rank correlation 0.86.
      -> `bt_valuations` (459k rows). Coverage: 2010 only ~70 valued,
      2011 ~480 (XBRL was new; small companies from mid-2011), 2012+
      1,500-2,300 a month. Results are used from 2012.
   8. `calibrate`: `bt_returns` (6 / 12 / 24-month total return; EODHD
      adjusted-close glitches replaced by the split-adjusted raw step when
      they differ > 20%: 1,720 monthly steps, e.g. Caleres x2,000; a company
      delisted before the horizon gets its last price). Targets: beat the
      MEDIAN stock of the same month (main) and beat SPY. Model: shallow
      gradient-boosted trees (value gap, range width, warnings, size,
      model family, sector, Piotroski, FCF / earnings yield, P/B, 3-y
      growth, margin, beta) + isotonic map; trained on dates < 2019 minus
      the horizon, tested on 2019+ (out of sample), then refit on all.
      Models / reports in `data/raw/backtest/` (model_*.pkl,
      report_*.json). `analyze` adds to valuation_latest:
      p_beat_median_<h>m, p_beat_spy_<h>m, p_call_right_<h>m (cheap call:
      P(beat median); expensive: 1 - P; NaN when |upside| < 15%).
   **RESULTS (honest)**: the valuation signal is WEAK.
   - 12 months vs the median stock (2012-2025, rankable): upside < -50%
     beat it 48.4% (so "expensive" right 51.6%); -15..+15% 52.9%; cheap
     +15..+100% 52-53%; > +100% 50.9%. Median gap cheap vs very expensive
     ~3 pp a year (24 months: ~7.5 pp). The signal is mostly "avoid the
     very expensive"; "cheap" is no better than "fair".
   - Out of sample (2019+): AUC 0.52 (12m), 0.54 (24m, upside alone);
     the model's top fifth beat the median 54.9% vs 50.2% for the bottom
     fifth (12m); probabilities calibrated but close to 50% (today's
     p_call_right_12m: median 0.50, range 0.38-0.71).
   - By year: value worked 2012-13 and 2020-22, failed 2015-2019 (growth
     years) — like the known value factor.
   - vs SPY: most stocks lose to SPY (12m base rate 40-46%: giant stocks
     drove it); cheap 44% vs expensive 41%.
   - Model views checked: needs_review > +300% beat median 51.6%, < -90%
     47.2%; far_below_price (Tesla-like) 45.7% (expensive call right);
     very_high_fcf_yield (GM-like) 52.4%; auto makers > +30% cheap 49.2%
     (no edge: the GM / Toyota "cheap" view is not confirmed); median
     upside was -4% .. -15% every year in the past too -> a model offset,
     not a market signal (the probability already corrects for it).
   - OPEN ideas to strengthen (need the user's decision): combine with
     price momentum / technicals (stage 4), sector-relative value,
     quality (Piotroski, accruals) as separate signals, re-centre upside
     by the month's median, the 1,568 unmatched codes, pre-2012 via EODHD
     fundamentals (less reliable).
   **EODHD data kept before the Fundamentals cancel (2026-12-02, user
   asked "finish stage 3 data collection")** — `scanner/eodhd_extra.py`,
   `python -m scanner eodhd econ|fundamentals|parse|all`. What EODHD is
   used for (user asked for order): RELIABLE and used = prices incl.
   delisted, splits, macro calendar, analysts' EPS estimate history, CIK /
   ISIN / sector, share-count history; LESS reliable = financial
   statements (often restated -> look-ahead), kept raw, only for pre-2009
   gaps. Our statements stay SEC.
   - `econ` DONE: economic calendar 2019-01 .. today, 9 countries (US, EU,
     DE, UK, FR, IT, JP, CN, CA) -> `eodhd_econ_events` (69,903 rows, 37,633
     with a consensus estimate; US 28,360: CPI / core inflation, payrolls,
     unemployment, GDP, Fed, ISM, retail sales, PCE from 2019). Nothing
     before 2019 (EODHD has none).
   - `fundamentals`: full JSON of every backtest code (bt_cik_map, listed
     first, then delisted newest first) + universe = 10,713 codes, raw in
     `data/raw/eodhd/fundamentals/part_*.jsonl.gz` (~40 KB each gz). Costs
     10 calls each; stops near the 100,000 daily limit and resumes.
     2026-12-02: 6,400 done; **DONE 2026-12-03 00:27 UTC: all 10,712 codes
     (only AAC_old 404)**. EODHD shows yesterday's call count until the
     first call of a new day -> `_used_today` treats an old date as 0.
     The Fundamentals plan can now be cancelled (~2027-01-02 latest).
   - `parse` -> `eodhd_general` (CIK, ISIN, sector, delisting date, first
     statement dates), `eodhd_earnings_history` (EPS actual vs estimate per
     quarter; estimates for ~1,700 companies in 2005 rising to ~4,700 in
     2021), `eodhd_earnings_trend`, `eodhd_earnings_annual`, `eodhd_shares`.
     Full parse 2026-12-03: 10,712 companies (9,648 with CIK, 9,093 with
     quarterly statements), EPS history 424,598 rows (347,929 with an
     analysts' estimate), shares 576,621 rows. EODHD CIK agrees with our
     map for 8,034 of 8,225 compared codes, disagrees 191 (OPEN: check
     which is right), and gives a CIK for 1,420 of the 1,960 codes we
     could not match (OPEN: add them to bt_cik_map -> less survivorship
     bias in the backtest).
   - NOT used yet (next, after the download): add the EODHD CIKs to
     `bt_cik_map` (fewer unmatched delisted codes), historical consensus as
     a backtest feature, shares history to check the backtest market caps.
   **Valuation method build, part 7.1 "core" — first version 2026-12-02**
   (user: "yes, start"): `scanner/owner.py` + `valuation.dcf` /
   `combine`. Per period: normal tax (3-y median 15-30%), EBIT + acquired
   amortization, NOPAT, invested capital (op. working capital + net PP&E +
   intangibles, no goodwill; `_gw` with), ROIC (replaces metrics' simpler
   one), RONIC 5y, maintenance capex = max(Greenwald, depreciation ex
   acquired amortization x inflation age factor), maintenance gap, owner
   earnings, margins 3y / 10y / quartiles. Snapshot: provisional moat score
   0-5 (`owner.moat`; condition 4 uses today's KPI only; full quality step
   is part 7.3), long-run RONIC by moat. DCF: growth (consensus or 3-y,
   years 1-2, fade to g), margin converges in 5 years to normalized,
   investment = next year's NOPAT rise / RONIC, TV = NOPAT11 x (1-g/RONIC)
   / (WACC-g); bad / base / good per step 8 (low/base/high columns; the
   probability weighting is part 7.4). IFRS leases kept in debt
   (`owner.bridge_debt`, metrics `lease_removed_amount`). Peer multiples
   are NOT averaged any more (`check_peers_vs_value`); relative_only
   sectors (REIT, BDC, brokers...) keep multiples until their own model.
   Tests tests/test_owner.py + rewritten DCF tests (54 pass).
   Result (doc rules as written): valued 2,737 -> 2,410 (475
   `not_valued_no_normalized_profit`, 119 no revenue), rankable 2,574 ->
   2,043, median upside -9.7% -> -31.8%, < -30% 32% -> 52%.
   **v3.1 APPROVED and ON (user 2026-12-02, "must be as accurate as
   possible")**: the two rules below + a third fix found while checking
   them: D&A tags that hold depreciation only (AMD, Amgen, Abbott, Cisco:
   amortization >= D&A) were zeroed by subtracting amortization; now
   `da_is_depreciation_only` (amortization >= D&A, or D&A - amortization
   < 3% of gross PP&E / 5% of net) keeps D&A as is (303 companies).
   Structural-margin rule also needs >= 5 years of history. Tests: 57.
   Result after v3.1: valued 2,484 (dcf 1,734; not_valued_no_normalized_
   profit 401), rankable 2,166, median upside -28.5%, < -30% 48.5%,
   building_ahead 255. Former proposal text: `owner.BUILD_AHEAD_RULE` (capex > 1.5x
   depreciation and PP&E/sales up > 10% in 3 years: Greenwald counts AI
   data-centre build-outs as maintenance; MSFT -52% -> -16%, ORCL -100% ->
   +25%, GOOGL -41% -> -9%; 295 companies) and
   `owner.STRUCTURAL_MARGIN_RULE` (non-cyclical margin above its 10-y
   median 3 years running -> normalized = 3-y median; 952 companies;
   both: median -28.9%). OPEN: whole-market level (median ~-30%) — the
   strict DCF (WACC ~9%, g <= 3%) gives ~13-20x NOPAT vs a market at
   ~25x; to judge with the backtest control (part 7.6), not by tuning.
   **Part 7.2 bridge (2026-12-02, in progress)**: `owner.bridge` — debt
   (incl. IFRS leases), pension deficit after tax, preferred, minority,
   cash beyond 2% of sales, investees / long-term investments, dilution
   (options treasury method + RSUs), stress test. New SEC line items
   (re-collected twice, ~15 min each): preferred_stock, equity_method_
   investments, long_term_investments, pension_net_liability,
   pension_liability_bs, opeb_liability_bs, policy_liabilities,
   options_outstanding / options_strike, rsu_unvested, debt_due_year2,
   nci_income. Coverage in dcf companies: pension 463, preferred 695,
   options 654, maturities 874, NCI income 704. Found and fixed while
   checking: funded-status tag only for 142 (dimensions) -> balance-sheet
   tags; Sony ($94B) / GE ($36B) investments backing insurance; Up-C
   minority already in the market cap; captive arms' debt in the stress
   test (TM, DE). v3.2 APPROVED and ON (user 2026-12-02):
   minority at its share of net profit (`owner.MINORITY_RULE =
   "earnings"`) instead of book x company P/B — P/B explodes when buybacks
   shrink equity (Cheniere minority $54B vs ~$20B, Expedia $12.6B for a
   0.3% profit share, Coca-Cola $21.6B for 1%); 128 companies move > 2 pp.
   After v3.2: valued 2,483, rankable 2,153, median upside -29.5%; 60 tests.
   Contingent liabilities (user approved "must read the notes, must be
   accurate", 2026-12-02): `scanner/contingent.py`, `python -m scanner
   contingent test|run|build`. Latest 10-K / 20-F / 40-F; passages = the
   2 best non-overlapping "contingencies" note headings (25k chars each)
   + keyword pieces (4k) ranked by money amounts in the same sentence as
   accrual / settlement / possible-loss words, 60k chars; Haiku 5.5 batch,
   effort high, max 12k output tokens; items with accrued / possible range
   / claimed / guarantee_max / settlement_total, as_of_year; kept only if
   printed in the passages, quote found, current year; deduped; converted
   to USD -> `contingent_items`, `contingent_latest`; `analysis.
   add_contingent` -> bridge (accrued in all cases, bad-case extra only in
   the low case). Test on 50 (4 rounds of fixes, ~$0.3 in all): truncated
   output (EIX), settlement totals vs remaining (MMM), prior-year reserve
   (JNJ $11.6B -> $3.4B), long notes dropped by the budget (MO, TEVA),
   milestone payments and own letters of credit wrongly counted (BA
   $3.3B). Final: MMM $10.1B, CVS $5.2B, TEVA $4.75B, JNJ $3.4B, PCG $1.65B,
   EIX $1.3B (Eaton fire $897M); hand check 13/15. MMM -43% -> -54%.
   FULL RUN DONE 2026-12-02 (user approved; user: "include everything the
   method counts: tax, coverage, debts, expenses"): `contingent_all`,
   2,796 filings (test 50 skipped), cost ~$3.99 (Claude spend: the user
   says ~$6.17 of the $10 December cap was left BEFORE this run -> ~$2.2
   left for December; keep the daily paid steps small). 1,251 companies
   with amounts, 775 with accruals. build() fixes found on the full run
   (free, no re-run): a total listed with its own parts (FCX environmental
   $2.0B + each site, FMC, Takeda) -> parts dropped only when the largest
   item says it is a total (48 items; CVS's separate lawsuits kept);
   business provisions read as matters (Novo Nordisk $4.2B 340B sales
   discounts; rebates / returns / chargebacks / warranty reserves) dropped.
   Largest: META $11.2B (tax), MMM $10.1B, AMZN $6.6B (tax), MCK $5.7B,
   CVS $5.2B, TEVA $4.75B, CAH $4.3B, NVDA $4.0B (tax), GM $3.6B, GE $3.5B;
   Hawaiian Electric $2.0B (Maui) -> -33% to -100%.
   Also added (SEC re-collect #3): US GAAP finance-lease liabilities in
   debt unless the debt tag already includes them (`analysis.
   debt_includes_finance_leases`, combined "...AndCapitalLeaseObligations"
   tags; 982 with finance leases, 418 already inside debt); convertibles:
   conversion price tagged by only 16 companies, so dilution = max(own
   options + RSU + convertible calculation, reported diluted - basic
   shares) (`dilution_from_reported_shares`, 1,674 companies).
   Result: valued 2,483, rankable 2,145, median upside -30.1%; 287 moved
   > 2 pp vs v3.2. 61 tests.
   **Part 7.3 quality — built 2026-12-02** (user: "yes"): `scanner/
   quality.py`, called from `valuation.dcf` (also in backtests):
   business_type (great 625 / good 418 / other 465 / gruesome 1,209 /
   unknown_short_history 382; repeated losses outrank a good past: INTC
   gruesome; financials use ROE vs cost of equity: AXP, PGR great, JPM
   good), leverage_driven (ROE - ROIC with goodwill > half of ROE above
   10%; 305), red flags (Beneish 208, accruals 89, restatement 8-K 4.02
   74, auditor change 8-K 4.01 308, late filing NT 178, regulatory matter
   >= 1% of market cap 17, share count +3%/yr 811), dollar_test (5 y
   market-cap gain from `bt_valuations` vs earnings kept: pass 721 / fail
   526 / all_paid_out 898 / unknown 954), insider_buyers_12m (Form 4
   open-market purchases; 572 with >= 2 buyers), life_stage 1-5 (82 /
   332 / 319 / 1,663 / 166). Moat score unchanged (provisional, owner.
   moat). Stage 3 (operating leverage, non-cyclical) valued on the margin
   reached instead of a loss-heavy 10-y median (method step 1): valued
   2,485 -> 2,527. Quality does not change values except via the moat
   (RONIC) and stage 3; certainty / decision use it in part 7.4.
   Tests tests/test_quality.py (64 tests). Dollar test fallback: 5-year-old
   market value = EODHD split-adjusted shares x split-adjusted close
   (unknown 954 -> 381). Life stage payout over 3 years, not TTM (META /
   GOOGL paused buybacks -> were stage 3, now 4).
   **Part 7.4 — built 2026-12-02** (user: "yes"): `scanner/decision.py`,
   run in `analyze` and backtest snapshots. Recession case in owner.dcf
   (cyclicals: year-1 sales -30% commodity / -20% other, margin from the
   10-y low back to normal in 5 years). Weights bad 25 / base 50 / good
   25, recession 10 and raise-or-fail 10-30 (Altman Z'' >= 2.6 / >= 1.1 /
   < 1.1; value half the base, 0 in distress) taken from the base (floor
   10%) -> fair_value_weighted, scenario_width. Certainty 0-100 per the
   method's table -> grade A/B/C/D; decision table + "never lose money"
   + "wonderful business" 5-point relief -> decision cheap / fair /
   expensive / too_hard / no_value with decision_reason and
   margin_of_safety; needs_review rows -> too_hard. Result: grades of
   valued companies A 1,007 / B 791 / C 459 / D 270; decisions cheap 203,
   fair 914, expensive 841, too_hard 564, no_value 577. Cheap examples:
   UNH, CVS, CI, CMCSA, ADBE, AON, GM, CB, MPLX, foreign banks (SAN,
   BBVA, BCS, NWG); expensive: AAPL, AMZN, AVGO, LLY, WMT, V, MA, COST,
   KO, HD. Tests tests/test_decision.py (67 tests).
   **Part 7.5 checks — built 2026-12-02**: `scanner/checks.py` (in
   analyze; backtest without the reverse DCF): asset value = tangible
   equity, franchise_share, growth_suspect (moat <= 1 and > 50% of the
   value above the assets; 534); EPV = normalized owner earnings / WACC
   through the bridge, dcf_far_above_epv (DCF > 3x EPV; 75; -10 certainty);
   peers_disagree (|peers vs value| > 50%; 951); own history (P/E in
   stages 4-5, EV/EBITDA in stage 3, vs own 10-y monthly median +- 1 sd
   from bt_valuations, >= 36 months): cheap 177 / expensive 200 / inside
   1,093; reverse DCF (`owner.dcf` g0_override / m_override, bisection):
   implied_growth solved for 1,009 (678 "above_range": with RONIC = WACC
   for no-moat companies growth adds no value, so no growth reaches the
   price — the method's own logic), implied_margin for 1,460 (AAPL needs
   ~88% margins, MSFT 54%, KO 70%). Tests 68.
   **Part 7.6 control — done 2026-12-02 (night, user asleep, "continue")**:
   unit tests with Buffett's 2007 numbers (See's 82/40 pre-tax ROIC,
   FlightSafety (270-111)/509 = 31%) pass; consistency measured (item 8);
   20 companies vs EODHD's independent figures (revenue 17/20 within 5%,
   gaps explained, one real bug fixed: item 26); decision review of the
   20 (item 27). BACKTEST RERUN with the new method (old results kept in
   `bt_valuations_v1`; market caps / multiples for history checks in
   `bt_market_panel`; 203 months, ~16 min; `calibrate` 17 s). Results
   2012-2024 (beat = 12-month return above the month's median stock):
   | call | n | beat 12m | beat 24m | median excess 12m |
   | OLD cheap (upside > 15%) | 93,728 | 52.0% | 53.1% | |
   | NEW cheap | 19,935 | 56.2% | 58.0% | +4.5% (24m +9.2%) |
   | NEW cheap grade A | 10,097 | 58.1% | 60.0% | +5.9% (24m +11.0%) |
   | NEW fair | 102,291 | 52.6% | 53.0% | +1.6% |
   | NEW expensive | 100,169 | 50.5% | 49.9% | +0.3% |
   | NEW too_hard | 30,217 | 48.3% | 48.0% | -1.3% |
   Out of sample 2019+: NEW cheap 58.3% (12m) / 61.4% (24m) vs OLD 53.0 /
   55.3. By year cheap beat 48-65% except 2019 (35%: growth year). Rank
   IC 12m 0.020 -> 0.028. HONEST: the "cheap" call is clearly better than
   before; the "expensive" call has NO edge (A-grade "expensive" stocks
   beat the median 53% — quality companies stay expensive), so shorts
   are not supported by history; median upside is still ~-30% (market
   level, item 1). The backtest has no consensus / contingent / KPI /
   captive data for the past and uses today's thresholds (some fitting
   risk). Probabilities recalibrated (`analyze` uses the new models).
   NEXT (needs the user): decide on the 12 open decisions (HANDOFF.md
   section 2b / docs/open_items_he.md), then the method improvements,
   then stage 4 (technical) planned together with the user.
   FIXED 2026-12-02: PepsiCo had no TTM revenue: its 16-week Q4 (112
   days), 24-week half and 36-week nine months fell outside
   `fundamentals.period_type` ranges; now Q 80-115, H 165-197, 9M 250-287
   days. PEP valued again (+10%); 3 more companies got TTM revenue.
   Still 455 latest rows without TTM revenue: mostly banks / insurers
   (no revenue tag; valued by their own models).
   **DECIDED by the user 2026-12-02 (after the backtest): STOP code work.**
   The backtest is useful but not the main point. The main point is the
   company's TRUE value from its business, financials, macro and micro
   economics, regulation, obligations and debt, net cash, etc. First write
   an orderly VALUATION METHOD document based on research and analysts'
   practice (Damodaran, McKinsey "Valuation", CFA curriculum) and on how
   Warren Buffett evaluates businesses. The user will upload articles
   about Buffett's method; Claude does its own research too (notes in
   `docs/research_notes.md`), then writes the method document
   (`docs/valuation_method.md`): general method step by step, what
   changes by sector, data needed per step and its source, what exists vs
   what is missing, priorities. The user reviews / approves it; only then
   back to the software.
   DONE 2026-12-02: `docs/valuation_method.md` v1 (Hebrew, draft for the
   user's approval) written from the user's uploads (Owner's Manual,
   Superinvestors 1984, Inflation Swindles 1977, 2007 letter), the 1986 /
   1987 / 1992 letters (fetched), Damodaran / McKinsey / Greenwald and the
   secondary articles (funder.co.il blocked 403; YouTube transcripts not
   reachable). Content: 10 principles, 10-step process (classify, clean
   accounting, owner earnings with 3 maintenance-capex methods, quality /
   moat / "great-good-gruesome", full equity bridge incl. pensions /
   preferred / dilution / contingencies, story->forecast with reinvestment =
   growth / incremental ROIC and ROIC fade, risk-adjusted discount rate +
   "Buffett view" check, DCF primary with EPV / multiples / reverse DCF as
   CHECKS only, weighted scenarios, certainty grade A-D with required
   margin of safety, explained output), sector table, data table, gap list
   vs today's code, proposed build order. WAITING for the user's review /
   approval before any code change.
   v2 (2026-12-02, user: "you be the expert, make it right"): exact
   formulas and decision rules per step (NOPAT, invested capital, ROIC /
   RONIC, Greenwald maintenance capex, terminal value NOPAT x (1-g/RONIC)
   / (WACC-g) with RONIC by moat score, Damodaran bottom-up beta /
   implied ERP / synthetic rating, full equity bridge + stress test,
   defined bad / base / good / recession / distress scenarios, certainty
   score 0-100 -> A-D and the buy / short table), sector formulas, checks
   (asset value, EPV, multiples, reverse DCF, sum of parts / private
   buyer), control plan (unit tests with See's / FlightSafety numbers, 20
   hand-checked companies, backtest as control). Funder text came as a
   Word upload (10 rules) and its lessons are in part A.
   v2.1 (2026-12-02): the two YouTube transcripts (Brian Feroldi, not
   Buffett) uploaded as Word files: added company life-cycle stage (5
   phases, step 1 + certainty score), own-history multiple bands as a
   check (step 8), 5 balance-sheet rules of thumb as signals with caveats
   (leases, treasury stock; step 5). NOT adopted: "Buffett uses only
   multiples, no DCF" (his own definition is discounted cash; the point
   is a large margin of safety). Still waiting for the user's approval.
   v3.0 (2026-12-02, user: search more of Buffett's / partners' own
   writings, finalize): added principles 11-17 from Berkshire letters 1979
   (ROE test), 1983 (economic goodwill appendix: consumer / government
   franchise, low-cost producer), 1984 (retain vs pay out), 1989 (cigar
   butt, "never just one cockroach"), 1996 ("Inevitables", investor goal),
   2000 (Aesop's three questions, ranges, multiples only as clues, growth
   can destroy value), 2014 (Munger ended the cigar-butt habit) and Munger's
   1994 USC lecture (stock return ~ business return over time). Source-weight
   rule written into the doc. Session handoff rewritten (HANDOFF.md).
   Network: added hosts www.berkshirehathaway.com, berkshirehathaway.com,
   www.oldschoolvalue.com, stablebread.com, dividend-line.com,
   www.wiseacademy.co.il, deepvalue.co.il, www.funder.co.il,
   www.bizportal.co.il, www.youtube.com (user's article links, approved).
4. Technical analysis (AFTER stage 5; user still thinking, plan in
   `docs/stage4_plan_he.md`): today, this week, 2 weeks, 1 month, 6 months, 2 years;
   direction, target / price range, probability, if-then scenarios; macro and
   earnings days widen the range. Also for indices and sector ETFs.
5. **NEXT (user, 2026-12-07): explain the plan, get the OK, then build.**
   5a macro (calendar, consensus, expected effect from history, macro
   page, macro score) then 5b news / hot sectors. Data already in hand:
   `eodhd_econ_events` (2019+ with consensus), FINRA short interest,
   EODHD news (history depth NOT checked yet).
   News (sentiment, scheduled events from news such as hearings) and macro
   (calendar, consensus, beat/miss scenarios, sector reactions).
   DECIDED by the user 2026-12-07 (second session), stage 5a macro:
   US only first; show (1) a board of upcoming US macro announcements
   with consensus and previous value, (2) the surprise (actual vs
   consensus) once released, (3) a macro page: next 2 weeks, consensus,
   a short note each, (4) a macro score per stock — shown as INFORMATION
   ONLY if the backtest finds no real edge; "state of the economy"
   (regimes: rates, inflation, yield curve, labour, ISM -> how sectors did
   in each) APPROVED as part of 5a. Effect definition (user, 2026-12-07,
   still in discussion): DIRECTION of the score from the state of the
   economy; event risk / scenarios shown as information. BEFORE a release:
   the expected effect if the consensus comes true (consensus vs previous,
   later also news talk from 5b); AFTER the release: recomputed from the
   actual surprise and the stock's measured sensitivity. Reaction window
   longer than the release day and per announcement type (proposed: test
   1 / 2 / 3 / 5 / 10 days, pick per type on 2019-22, check 2023+).
   Regime horizon: user left it to Claude (2026-12-07) -> 3 months main,
   1 and 6 shown.
   STUDY DONE 2026-12-07 (`scanner/macro_study.py`, `python -m scanner
   macro-study`, tables macro_event_study / _summary / macro_regime_study,
   Hebrew report `docs/macro_study_he.md`; control only, nothing changed
   in values). 128 US series 2019-26; surprise = (actual - consensus) /
   robust size of the previous 36 surprises (`rolling_scale`), clipped
   +-3 (a fixed 2019-22 sd was blown up by 2020); reaction day = first
   close after the release (UTC -> ET). Findings: the week BEFORE a
   release moves neither with the consensus change nor with the coming
   surprise (chance level 5-6%) -> consensus priced earlier; in-line CPI
   days are CALMER than normal days (0.77-0.81x); surprises are priced ON
   the release day (2-y yield |t|>=2 in 21% of series vs 5% chance; SPY
   11%) and do not drift / reverse after (6%). Strong: CPI (2-y +4 bp per
   unit surprise; SPY -0.44% day on CPI yoy, t -3.5; tech / discretionary
   down, staples / health / energy up), ISM manufacturing / services
   (2-y +2.7-2.9 bp; utilities / REITs down), payrolls (2-y +2.1 bp);
   stocks' CPI reaction strong in 2019-22 (-0.59%) and weak 2023-26
   (-0.12%), bonds stable. Fed decisions: consensus almost always right ->
   no measurable surprise; day moves 1.2x (SPY) / 1.6x (2-y) normal.
   REGIME: 2 of 588 sector x state x horizon cells pass (|t| >= 2.5 and
   same sign in 2005-15 and 2016-26) = chance level -> the "direction
   from the state of the economy" has NO edge so far -> by the user's rule
   the macro score is INFORMATION ONLY unless something better is found.
   JUDGMENT (control list): FRED revised data (small look-ahead), monthly
   series lagged 1 month, state thresholds (Fed funds +-0.25 in 6 m, CPI
   > 3%, Sahm 0.5, VIX 25), window choice per series.
   BUG FIXED 2026-12-07: `eodhd_extra.econ` de-duplicated on (country,
   type, date, period) WITHOUT `comparison`, so CPI / retail sales mom and
   yoy (same date) lost one of the two -> half the rows; now the key has
   comparison; re-downloaded (69,903 -> 78,919 rows) and the download now
   also takes the next 45 days (upcoming releases for the macro board).
   Valuation score "probability the price reaches our fair value"
   APPROVED by the user 2026-12-07 (stage 3 add-on, free).
   USER REQUEST 2026-12-07 (plan proposed, waiting for OK): (a) "hot
   sectors / themes": scan world and market news and official statements
   (example: US government + many sources pushing quantum-safe security ->
   quantum theme), detect themes with an unusual rise in coverage, map
   them to sectors / sub-industries / stocks, show why (the news) with the
   stocks' valuation, short-interest data and technicals (stage 4);
   (b) "hot stocks" page ranked hottest first: hot theme + news about the
   stock + high short interest + technicals pointing up; less hot when
   signals are weaker or conflict.
   CLARIFIED by the user 2026-12-07 (the system's final output): "בחסר"
   means price BELOW our fair value (not short interest). Each stock gets
   THREE scores, then ONE combined score on a separate page (apart from
   the valuation pages): (1) valuation: probability the price reaches our
   fair value (accuracy of our value); (2) technical (stage 4, defined
   later): probability of a rise; (3) news / hot sectors: rank within the
   sector by the weight of the news (official US government / Department
   of Defense directive = very strong; an unofficial remark by an
   official = weak). Proposed (waiting for OK): combination weights from
   history (backtest) where the data exists, each part also shown alone.
   MORE (user, 2026-12-07): a SEPARATE PAGE per criterion (valuation page
   shows only the valuation score / probability; same for technical and
   for news / hot sectors) + the combined page; MACRO announcements are
   ALSO part of the combined score (stage 5 next); a MACRO PAGE: upcoming
   announcements, consensus where it exists, and a short note next to
   each on the expected effect. The user will ask for a precise handoff
   summary before starting a new conversation (write it then, in
   HANDOFF.md + docs/open_items_he.md, replacing the old summary).
6. **Combined score (NEW 2026-12-07)**: the four scores -> one score per
   stock, weights learned from history where data exists; combined page
   "hot stocks" ranked hottest first; each part also on its own page.
7. Website (was 6): pages per criterion (valuation, technical, news / hot
   sectors, macro), combined page, plus: value page (filters by sector, probability, cheap/expensive, a
   "show analysis" button with full reasoning and "why this could be wrong"),
   technical page, macro calendar, earnings calendar, sector ETF and index
   page (SPY, QQQ, DIA, IWM, XLK..., SMH, XBI, KRE), match flag when
   fundamental and technical agree, risk management (position size, exit).
8. Automation (was 7; GitHub Actions, several runs a day; site on GitHub
   Pages) and Telegram alerts.
9. Results tracking and paper trading before real money (was 8).

## How to run
```
pip install -r requirements.txt
python -m scanner all        # collect everything + fundamentals + analyze
python -m scanner analyze    # just re-run valuation
python -m scanner status
python -m pytest -q
```
