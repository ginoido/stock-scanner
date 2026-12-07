# Handoff for the next session (written 2026-12-07) — the ONLY current summary

Read this first, then **`docs/system_map_he.md` — THE SYSTEM MAP (the
user's vision of the final output, 2026-12-07)**, then CLAUDE.md (full
project memory), then **`docs/valuation_method.md` — THE VALUATION METHOD
("the Torah")**.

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
- Every problem found: fixed, or written into CLAUDE.md ("Open issues").
- Explain a plan and get the user's OK before work of size.
- No automatic scheduled runs yet (stage 8, automation; renumbered 2026-12-07).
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
python -m pytest -q                        # 101 tests pass
python -m scanner analyze                  # "Valued ~2550 of 3100" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## 2. Where we stand (2026-12-07, end of session) — the ONE summary, START HERE

Hebrew version for the user: `docs/open_items_he.md`. Dated open items and
reminders: CLAUDE.md "פתוח לעתיד הקרוב" (check the dates, remind the user).

### 2a. The user's vision — decided 2026-12-07 (follow exactly)
Map: `docs/system_map_he.md` (+ visual `docs/system_map_he.html`; the user
asked that the next session show the diagram). In the user's words:
- Goal: a system that gives, for every stock, an indication of the chance
  that an investment succeeds — as accurate as possible (nothing is 100%),
  taking everything into account, and also spotting opportunities (hot
  sectors).
- FOUR scores per stock, each with its OWN page that shows only that score:
  1. **Valuation** (Buffett method): company value, value per share, and
     a score / probability that the PRICE REACHES OUR FAIR VALUE ("accuracy
     of our value"). Today only "beat the median stock" exists; "reach
     fair value" (within 12 / 24 m, maybe also "closed half the gap") is
     PROPOSED, free, waiting for the user's OK.
  2. **Technical** (stage 4, the user is still thinking about ideas):
     score / probability of a rise.
  3. **News / hot sectors** (stage 5b): scan world / market news and
     official statements; detect themes with an unusual rise in coverage;
     map theme -> sector -> stocks; weight by source importance (example:
     official US government / Department of Defense directive to start
     quantum-safe security = very strong; an unofficial remark by a
     minister = weak); rank stocks within the sector. Page: which sectors
     are hot and WHY (the news).
  4. **Macro** (stage 5a, NEXT): page with upcoming announcements,
     consensus where it exists, and a short note on the expected effect
     (from history 2019+: how SPY / sector ETFs reacted to beats / misses).
     Macro is ALSO part of the combined score.
- ONE combined score (stage 6) on a separate "hot stocks" page, ranked
  hottest first: very hot = hot sector + technicals point up + price below
  fair value; less hot = weaker or conflicting signals. Proposed: weights
  learned from history where data exists (not guessed).
- "נסחרת בחסר" = price BELOW our fair value (NOT short interest).
- Valuation stays strict (Buffett) for now; maybe loosen a little in the
  system's control step (docs/control_checklist.md item 1).

### 2b. Stages (renumbered 2026-12-07)
1 data (done) · 2 fundamentals / valuation v4.3 (done) · 3 backtest +
probabilities (done; + proposed valuation score "reach fair value") ·
4 technical (after 5) · **5 NEXT: 5a macro, 5b news / hot sectors** ·
6 combined score + hot-stocks page (new) · 7 website (was 6) · 8 automation
+ Telegram (was 7) · 9 tracking / paper trading (was 8).

### 2c. Done today (short)
- v4.3 and data fixes (docs/control_checklist.md item 37): issuance + asset growth warning
  (backtest: flagged 45.8% / 43.7% vs 52.6% / 53.1%, stable); P&C combined
  ratio only for pure P&C insurers (> 103%); D&A missing 205 -> 34 (custom
  tags, `custom-da`); IFRS minority deducted; liabilities missing 48 -> 4;
  revenue partial-tag rule; foreign annualized YTD; stale foreign 20 -> 11.
- Backtest control (old run `bt_valuations_v42b`): cheap 57.0% / 58.8%
  (12 / 24 m), cheap A 59.8 / 62.5, banks 69%, insurers 73%, expensive
  51.1%, too_hard 48.1% — same picture. Tests 96. Data pushed to R2.
- Today: valued 2,508; cheap 82, fair 894, expensive 795, too_hard 737,
  no_value 592.

### 2d. NEXT
1. Show the user the diagram (`docs/system_map_he.html`).
2. Stage 5a macro: present the plan in Hebrew, get the OK, then build.
   Data in hand: `eodhd_econ_events` (9 countries, consensus from 2019),
   FINRA short interest, EODHD news (history depth not checked yet).
3. Valuation score "reach fair value": APPROVED 2026-12-07. Stage 5a: US only, board + surprise + macro page + score (info only without edge) + "state of the economy" approved; effect defined and STUDIED (docs/macro_study_he.md, CLAUDE.md stage 5): surprises priced on the release day, consensus priced before, regime direction has no edge (info only). BUILT 2026-12-07: board, macro page (data/site/macro_he.html), macro score (info only) — see CLAUDE.md stage 5. CLAUDE.md was shortened to the current state (history in docs/archive/, control checklist in docs/control_checklist.md). Next: user's review of the macro page, then plan 5b. Rule: end every message with a short bullet summary.
4. Then 5b news / hot sectors; stage 4 when the user is ready; then 6.

## 4. Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.1 left for December (2026-12-07 run ~$0.015) | small |
| Cloudflare R2 | free plan | $0 expected |
