# Handoff: how to start a session (updated 2026-12-14)

This file holds ONLY how to start and where things are. **The one summary
of where we stand and what is open is `docs/open_items_he.md`** (Hebrew;
since 2026-12-13 there is no second summary here).

Read, in this order:
1. `CLAUDE.md`: rules with the user, decisions, state of every stage.
2. `docs/open_items_he.md`: the summary and the open items.
3. `docs/system_map_he.md`: the user's vision (4 scores + "hot stocks").
4. `docs/reference_he.md`: every page, command, table and document.
4b. `docs/valuation_walkthrough_he.md`: the valuation walkthrough in
   progress (example companies, open questions, loosening proposal).
5. Before touching valuation code: `docs/valuation_method.md` ("the Torah",
   v4.4, approved). Change the method = update the document + the user's OK
   first, then code. Plain-Hebrew rules per score: `docs/rules_*_he.md`.

Rules with the user (full list in CLAUDE.md): Hebrew only, short and simple;
end every message with a bullet summary; "הערה כנה" for limits; never
made-up data; every problem fixed or written down; plan + OK before work of
size; never write the user's email or API keys anywhere.

## How to start
```bash
git fetch origin stage-1-data-collection && git checkout stage-1-data-collection && git pull
pip install -r requirements.txt            # now includes scikit-learn
python -m scanner pull                     # data from R2 (~3.6 GB + ~1.2 GB news; a few minutes)
python -m scanner status
python -m pytest -q                        # 121 tests pass
python -m scanner analyze                  # "Valued ~2490 of 3080" + decisions / probabilities
```
- Long jobs detached: `setsid nohup python -m scanner <cmd> > x.log 2>&1 &`.
- After any data change: `python -m scanner push`.
- EODHD key is in the env (`SCANNER_EODHD_API_KEY`); `scanner/sources/eodhd.py`
  masks the token in every error; limiter 800 calls/min.

## Paid services
| Service | Status | Cost |
|---|---|---|
| EODHD EOD All World | bought 2026-12-02, keep | ~$20/month |
| EODHD Fundamentals | bought 2026-12-02, **cancel ~2027-01-02 (remind the user)** | ~$60 once |
| Claude API (Haiku 5.5) | cap $10/month; ~$2.1 left for December (2026-12-07 run ~$0.015) | small |
| Cloudflare R2 | free plan | $0 expected |
