# Stock Scanner

מערכת שסורקת מניות אמריקאיות, מנתחת אותן ומחפשת מניות שנסחרות בחסר או ביתר, עם הסתברות שהמסקנה נכונה.

> כלי ניתוח בלבד, לא ייעוץ השקעות.

## סטטוס

| עמוד | מצב |
|---|---|
| 1. שווי | ✅ |
| 2. טכני | ⏳ ממתין להגדרה |
| 3. מאקרו | ✅ |
| 4. חדשות | ✅ נבנה, מידע בלבד |
| 5. ראשי (שקלול) | ⏳ |
| בקרה ויומן תחזיות | ✅ נבנה, צובר תוצאות |
| אתר, אוטומציה, מסחר על נייר | ⏳ |

הפירוט: `docs/open_items_he.md`. כל הפקודות והמסמכים: `docs/reference_he.md`.

## מקורות נתונים (עיקריים)

| מקור | מה נאסף | טבלה |
|---|---|---|
| SEC EDGAR | רשימת חברות, דוחות, נתונים כספיים (XBRL) עם תאריך פרסום | `sec_profiles`, `sec_filings`, `sec_facts` |
| SEC Form 3/4/5 | קניות ומכירות של בעלי עניין מ-2009 | `sec_insider_transactions` |
| SEC 13F | אחזקות של גופים מוסדיים | `sec_13f_holdings` |
| Yahoo Finance | מחירים, אנליסטים, תאריכי דוחות, אופציות, חדשות | `prices_daily`, `yahoo_*` |
| FINRA | שורטים במניה, פעמיים בחודש מ-2018 | `finra_short_interest` |
| FRED | ריביות, אינפלציה, תעסוקה, VIX, נפט וגז | `fred` |
| Damodaran | פרמיית סיכון ונתוני ענפים | `damodaran_*` |
| FDIC | נתוני רגולציה של בנקים (NIM, הון, הלוואות בעייתיות) | `fdic_financials` |
| ClinicalTrials.gov | ניסויים קליניים לחברות בריאות | `clinical_trials` |
| EIA | נתוני אנרגיה (דורש מפתח חינמי) | `eia` |

## רשימת המניות

כל המניות הרגילות בנאסד"ק, NYSE ו-CBOE, עם:
- שווי שוק מעל 300 מיליון דולר
- מחזור יומי ממוצע מעל מיליון דולר
- בלי ETF, אופציות, יחידות, מניות בכורה ו-SPAC

הספים נמצאים ב-`config/settings.yaml`.

## הרצה

```bash
pip install -r requirements.txt
```

```bash
python -m scanner all
```

```bash
python -m scanner status
```

אפשר גם להריץ כל שלב בנפרד: `universe`, `sec`, `prices`, `yahoo`, `insider`, `13f`, `short-interest`, `macro`, `fdic`, `trials`. האפשרות `--limit N` מריצה רק על N המניות הראשונות.

## משתני סביבה

| משתנה | למה |
|---|---|
| `SEC_USER_AGENT` | SEC מבקש שכל פונה יזדהה בשם ובמייל, למשל `stock-scanner name@example.com` |
| `EIA_API_KEY` | מפתח חינמי מ-eia.gov/opendata, לא חובה |
| `SCANNER_DATA_DIR` | תיקיית נתונים אחרת (ברירת מחדל: `data/`) |

## מבנה

```
config/        הגדרות, ורשימת הנתונים הכספיים שנשמרים מ-SEC
scanner/
  sources/     איסוף מכל מקור
  universe.py  בניית רשימת המניות
  sectors.py   סיווג לסקטור ולתת-ענף לפי קוד SIC
tests/         בדיקות
data/          הנתונים (לא נשמרים ב-git)
```
