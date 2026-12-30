# מדריך: עמודים, פקודות, טבלאות ומסמכים (מצב ב-23 בדצמבר 2026)

כל הנתונים נשמרים ב-`data/`, שלא נשמר ב-git. הבית הקבוע שלהם הוא R2:
`python -m scanner pull` מוריד אותם, ו-`push` מעלה.

## עמודים (`data/site/`)
| עמוד | מה יש בו | נבנה ב- |
|---|---|---|
| `macro_he.html` | מאקרו (עמוד 3, נבנה מחדש 17 בדצמבר): השבוע הקרוב, לוח חודשי (החודש + הבא, שעון ישראל, ימים מיוחדים, דוחות 20 הגדולות; לחיצה = פרטים ותרחישים לפי ענף), רגישות לפי ענף, השבוע האחרון, מצב הכלכלה | `macro-board` (בתוך `daily`) |
| `news_he.html` | חדשות (עמוד 4): החדשות החשובות וכוח ההשפעה, מה המניות עשו בפועל, כרטיסי דמויות, מניות וספקים, ורקע (סקטורים חמים, נושאים, חוזים) | `news-feed` (בתוך `daily`) |
| `value_he.html` | שווי (עמוד 1): כל המניות, סינון ולחיצה לניתוח מלא | `value-page` (בתוך `daily`) |
| `control_he.html` | בקרה ויומן תחזיות | `journal` (בתוך `daily`) |

עוד לא נבנו: עמוד 2 (טכני) ועמוד 5 (ראשי). המבנה: `docs/system_map_he.md`.

## פקודות (`python -m scanner <פקודה>`)
**ריצות ראשיות:**

| פקודה | מה | זמן | עלות |
|---|---|---|---|
| `all` | איסוף מלא, דוחות, שווי (פעם בחודש) | ~3.5 שעות | חינם |
| `daily [nopush]` | עדכון יומי: מחירים, דוחות חדשים, Claude על דוחות חדשים, שווי, מאקרו, חדשות, העלאה ל-R2 | ~40 דקות; כשעתיים כשהמקורות השבועיים בתור | Claude עד 50 סנט ביום |
| `analyze` | לחשב מחדש שווי, החלטות והסתברויות | דקות | חינם |
| `status` / `pull` / `push` / `snapshot` / `restore` | מצב הנתונים / הורדה מ-R2 / העלאה / שמירה וטעינה של תוצאות Claude | | חינם |
| `pull list` / `pull usage` | רשימת הגיבויים ב-R2 / כמה מקום הם תופסים (המכסה החינמית: 10 GB) | | חינם |
| `archive list` / `archive put <נתיב>` / `archive get <נתיב>` | ארכיון ב-R2 לקבצים שהוצאו מ-`data/` (נבדק לפני שהעותק המקומי יורד; לא נמחק לעולם) | | חינם |

**איסוף לפי מקור** (רובם רצים לבד בתוך `daily`):
`universe`, `sec`, `sec-instances`, `prices`, `benchmarks`, `yahoo`, `insider`, `13f`,
`short-interest`, `macro`, `fdic`, `trials`, `custom-da`, `extra-facts` (השקעות בזיכיון והכנסות מימון, שבועי), `country-risk` (סיכון מדינה, חלק מ-`macro`), `lease-rpages`, `listed-investments` (שווי השוק של השקעות סחירות, שבועי), `fundamentals`,
`eodhd econ|fundamentals|parse|all`, `eodhd-interim`.

**מאקרו וחדשות:**

| פקודה | מה |
|---|---|
| `macro-study` | מחקר התגובה להודעות (בקרה) |
| `macro-board` | לוח ההודעות, ציון המאקרו והעמוד |
| `news history\|daily\|fedreg\|contracts` | איסוף כתבות, מסמכים רשמיים וחוזים |
| `news-gdelt` | כותרות GDELT |
| `news-contracts match\|study` | התאמה של חוזים לחברות, ומחקר |
| `news-speakers extract\|test` | אמירות של אנשים ומוסדות חשובים בכותרות (2021+): תנועה ביום 0, האם ממשיכה, והמניות הזולות או ההוגנות באותו ענף. טבלאות `news_speaker_articles`, `news_speaker_events` |
| `statements truth\|presdocs\|interviews\|prices\|test` | אמירות מהמקור עצמו: פוסטים של טראמפ (2022+) ומסמכים נשיאותיים (2009+), האם הסקטור ממשיך לזוז אחרי אמירה. טבלאות `stmt_truth`, `stmt_presdocs`, `stmt_etf_prices`, `stmt_events`; דוח `data/raw/checks/statements_test.json` |
| `news-feed collect\|classify\|weights\|outcomes\|page\|all` | עמוד 4: חדשות היום מהמקורות הישירים, סיווג לפי כללים (חשיבות גבוהה / בינונית / נמוכה), מניות זולות והוגנות בסקטור ואצל הספקים (`config/supply_chains.csv`), כרטיסי דמויות, יומן. `weights` = טבלת כוח ההשפעה מהבדיקה על העבר (רק אחרי `statement-impact` חדש); `outcomes` = מה המניות עשו בפועל. `all` רץ ב-`daily`. טבלאות `news_feed`, `news_feed_classified`, `news_feed_journal`, `statement_weights`, `news_feed_outcomes`; עמוד `data/site/news_he.html` |
| `statement-impact extract\|measure\|report\|all` | מה באמת מזיז מניות: כל אמירה של דמות או גוף משפיע (כותרות 2021+, פוסטים של טראמפ, מסמכים נשיאותיים, Federal Register) מול התנועה של המניות שהיא עליהן ביום עצמו, לעומת יום רגיל. טבלאות `stmt_impact_statements`, `stmt_impact_events`; דוח `data/raw/checks/statement_impact.json` |
| `sec-themes fetch\|build\|test` | נושאים בדוחות של החברות (חיפוש בטקסט המלא של SEC, חינם): כמה חברות כותבות על כל נושא בכל חודש, נושאים עולים, בדיקה על העבר. טבלאות `sec_theme_hits`, `sec_theme_counts`, `sec_theme_monthly` |
| `news-themes build\|study` | סקטורים חמים, נושאים, ציון, העמוד, ומחקר |
| `news-claude test\|on\|off\|daily` | קריאה של Claude (**בתשלום**; כרגע כבויה) |

`econ [nasdaq|nasdaq-history|ff|yahoo|fred|fomc|map|compare|fred-check|yahoo-check|build|all]` = לוח ההודעות הכלכליות בלי EODHD (עמוד 3): Nasdaq (צפי, מ-2019), Forex Factory (צפי לשבוע), Yahoo (תאריכים), FRED (תאריכים רשמיים, `econ_schedule.py`, טבלה `econ_fred_dates`, מיפוי `config/econ_fred_map.csv`), הפד (`fomc`, קובץ `config/fomc_dates.csv`; `fed` = לוח הפד: נאומים, עדויות, פרוטוקול, טבלה `econ_fed_calendar`, `econ_others.py`, כולל מכרזי אג"ח מ-Nasdaq), ותאריכים משוערים לפי הדפוס של כל הודעה. טבלאות `econ_nasdaq`, `econ_ff`, `econ_yahoo`, המשולבת `econ_events` (עמודות `source`, `date_hit`); מיפוי שמות `config/econ_name_map.csv`; בקרה `data/raw/checks/econ_consensus_vs_eodhd.json`. רץ ב-`daily`.

**בדיקה על העבר ומחקרים** (בקרה בלבד):
`backtest <prices|map|sec|sec-missing|fundamentals|splits|panel|run|calibrate|eodhd-ciks|manual-ciks|selection-tables>`,
`threshold-check`, `overpriced-study`, `equity-income`.
`check-eodhd [rebuild]` = **בקרה קבועה:** משווה את הדוחות שלנו לנתונים של EODHD (אותה חברה, אותה תקופה, אותו מטבע, מ-2019). רצה בכל `daily` ובכל `all`, בערך חצי דקה. מתריעה כשהדיוק יורד, או כשמניה "זולה" רחוקה מ-EODHD בהכנסות, ברווח או בתזרים. הדוח נשמר ב-`data/raw/checks/eodhd_compare.json`, והפערים בטבלה `check_eodhd`. פער שנבדק ונמצא תקין נרשם ב-`config/eodhd_check_accepted.csv`, ולא מתריעים עליו שוב.
`backtest reach` = ציון השווי (הסיכוי להגיע לשווי): חישוב מחדש של היעדים, המודלים, והסיכויים של היום.
`analogs build|test|apply` = **מצבים דומים מהעבר** (`scanner/analogs.py`, חינם): `build` מחשב לכל מקרה בעבר מתחת לשווי (77,626 מקרים) אם וכמה מהר הגיע לשווי, ולמה (טבלה `bt_analog_cases`, דקה). להריץ שוב אחרי כל `backtest`. `test` = בדיקה על 2019-2024 (`data/raw/backtest/report_analogs.json`). `apply` רץ בתוך `analyze`, ומוסיף לכל מניה מתחת לשווי עמודות `analog_*` ו-`p_reach_final_12m / 24m`.
`yahoo-statements [all|stale|TICKER...]` = דוחות כספיים מ-Yahoo (חינם, בערך 5 רבעונים ו-4 שנים לכל חברה; טבלה `yahoo_statements`). ב-`daily`: אותן מניות של פרטי Yahoo (חמישית מהרשימה ביום, וסביב תאריכי דוחות), ועוד כל החברות הזרות עם דוחות ישנים.
`yahoo-interim` = דוחות חדשים לחברות זרות בלי דוח ביניים ב-SEC, מ-Yahoo (טבלה `sec_facts_yahoo`, אזהרה `statements_from_yahoo`). מחליף את EODHD אחרי הביטול.
`journal [record|score|page|all]` = יומן התחזיות ועמוד הבקרה `data/site/control_he.html`: כל יום נרשם מה המערכת אמרה על כל מניה עם שווי (טבלה `journal`, לא משנים אחר כך), המעקב אחרי המחירים (טבלה `journal_followed`: תשואה, S&P 500, ניצחה את המניה החציונית, הגיעה לשווי ומתי), וכל מניה שסומנה "זולה"; סימנים נוספים כמידע (טבלה `journal_signals`: קניות בעלי עניין ב-90 יום, הפתעת הרווח האחרונה, שינויי תחזיות אנליסטים ב-30 יום). רץ ב-`daily` וב-`all`. היומן מתחיל ב-16 בדצמבר 2026 (שיטה 5.2).

`value-page` = עמוד השווי `data/site/value_he.html`: כל המניות, סינון לפי החלטה / ענף / ודאות / סיכוי / חיפוש, מיון, ולחיצה על שורה פותחת את הניתוח המלא (שווי רע / בסיס / טוב, למה, למה זה יכול להיות שגוי, אזהרות, סיכוי וזמן, למה מניות דומות עלו, 3 מקרים דומים, מועדי דוחות). רץ ב-`daily`.

`events [all|bt|fda|build|update]` = אירועי חברה מ-2010: דוחות 8-K ב-SEC (`sec_filings`, ושל חברות שנמחקו: `sec_8k_bt`) ואישורי FDA (`fda_approvals`), עם תזוזת המחיר ביומיים מול השוק (טבלה `company_events`). `update` רץ פעם בשבוע ב-`daily`.

`freshness [retry]` = בקרת עדכניות: לכל חברה הדוח האחרון, הבא, המועד האחרון ומי מאחר; לכל מקור מתי עודכן (טבלאות `freshness_companies`, `freshness_sources`, `data/raw/checks/freshness.json`). `retry` קורא מחדש מ-SEC חברות שהדוח שלהן חסר אצלנו. רץ ב-`daily`.

`check-yahoo` = הבקרה הקבועה מול Yahoo, מקור שני במקום EODHD (`data/raw/checks/yahoo_compare.json`, טבלה `check_yahoo`). רצה ב-`daily`.

**בתשלום (Claude), רק באישור:**
`extract-debt`, `captive`, `oil`, `interim`, `kpi`, `contingent`, `claude-daily [dry]`, `news-claude`.
אחרי כל ריצה בתשלום: `snapshot`, ואז commit ל-`snapshots/`.

**בדיקות קוד:** `python -m pytest -q` (174 בדיקות).

## טבלאות עיקריות (`data/clean/`)
| נושא | טבלאות |
|---|---|
| יקום ומחירים | `universe`, `prices_daily` (קובץ לכל שנה, בתיקייה `prices_daily/`), `prices_recent`, `prices_benchmarks` |
| דוחות | `fundamentals_latest`, `fundamentals_pit`, `sec_facts_*`, `eodhd_*` |
| **שווי (התוצאה)** | **`valuation_latest`**: שווי, תרחישים, ודאות, החלטה, הסתברויות, ציון השווי (`p_reach_value_*`, `p_half_gap_*`); מגרסה 5.0: השיטות (`value_dcf`, `value_epv`, `value_peers`, משקלים `w_*`, סוג `value_type`), שווי למניה (`value_per_share_*`), סיבות וסיכונים (`value_reasons`, `value_risks`) |
| השקעות סחירות | `listed_investments` |
| תוצאות Claude | `debt_extracted`, `captive_*`, `oil_reserves`, `interim_checks`, `kpi_latest`, `contingent_*` |
| בדיקה על העבר | `bt_*` (ריצות ישנות `bt_valuations_v*` / `_prev` בארכיון של R2), `fundamentals_pit_bt`, `industry_mortality`, `growth_base_rates` |
| מאקרו | `eodhd_econ_events`, `econ_events`, `econ_fred_dates`, `econ_fred_actuals` (תוצאות מ-FRED ומ-Yahoo), `econ_fred_check`, `econ_yahoo_check`, `macro_event_*`, `macro_regime_study`, `macro_effects`, `macro_board`, `macro_scores` |
| חדשות | `news_fedreg`, `news_gov_contracts`, `news_contracts_matched`, `news_contract_news`, `news_sector_heat`, `news_themes`, `news_scores`, `news_official_recent`, `news_study_*` |

כתבות: `data/clean/news/eodhd/YYYY-MM.parquet`. כותרות GDELT: `data/clean/news/gdelt/`.

## מסמכים (`docs/`)
| מסמך | מה |
|---|---|
| `open_items_he.md` | **הסיכום היחיד: איפה אנחנו, מה הוחלט ומה פתוח** |
| `system_map_he.md` | **החזון והמבנה:** 5 עמודים, מסננים בשכבות, ההחלטות, השלבים |
| `valuation_method.md` | "התורה": שיטת השווי המלאה (הרשמית, גרסה 5.4) |
| `rules_valuation_he.md` | חוקי השווי בעמוד אחד |
| `rules_macro_he.md` | חוקי המאקרו בעמוד אחד |
| `rules_news_he.md` | חוקי החדשות בעמוד אחד |
| `main_page_ideas_he.md` | רעיונות לעמוד הראשי: מה מחקרים מראים, תוך כמה זמן מגיעים לשווי |
| `macro_study_he.md` | תוצאות מחקר המאקרו |
| `technical_research_he.md` | עמוד 2 (טכני): מחקר, ממצאים והצעה |
| `data_schedule_he.md` | כל נתון: מאיפה ומתי |
| `control_checklist.md` | כל ההחלטות לבדוק בשלב הבקרה |
| `archive/` | היסטוריה, לא לעבודה שוטפת: גרסאות מלאות קודמות של כל המסמכים (האחרונות מ-23 בדצמבר), חומר המחקר של התורה, סקר מקורות החדשות, הטיוטה הטכנית הראשונה |
