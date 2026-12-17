# Handoff: how to start a session (updated 2026-12-17)

This file holds ONLY how to start and where things are. **The one summary
of where we stand and what is open is `docs/open_items_he.md`** (Hebrew;
since 2026-12-13 there is no second summary here).

Read, in this order:
1. `CLAUDE.md`: rules with the user, decisions, state of every stage.
2. `docs/open_items_he.md`: the summary and the open items.
3. `docs/system_map_he.md`: the vision and structure (5 pages + control page: value, technical,
   macro, news, main page; layered filters; decisions; stages).
4. `docs/reference_he.md`: every page, command, table and document.
5. Before touching valuation code: `docs/valuation_method.md` ("the Torah",
   v5.2, approved). Change the method = update the document + the user's OK
   first, then code. Plain-Hebrew rules per score: `docs/rules_*_he.md`.

Rules with the user (full list in CLAUDE.md): Hebrew only, short and simple;
end every message with a bullet summary; "הערה כנה" for limits; never
made-up data; every problem fixed or written down; plan + OK before work of
size; never write the user's email or API keys anywhere.

## How to start
```bash
git fetch origin stage-1-data-collection && git checkout stage-1-data-collection && git pull
pip install -r requirements.txt            # now includes scikit-learn
python -m scanner pull                     # data from R2 (~5 GB, ~1.5 min)
python -m scanner status
python -m pytest -q                        # 141 tests pass
python -m scanner analyze                  # "Valued ~2500 of 3080" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- FRED key in the env (`SCANNER_FRED_API_KEY`, query param `api_key`, saved 2026-12-17; never print or log it).
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2 left for December | small |
| Cloudflare R2 | free plan | $0 expected |
