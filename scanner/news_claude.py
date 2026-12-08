"""Stage 5b: understand the articles that may quote a senior person (user,
2026-12-07: "a quote of a senior person, e.g. NVIDIA's CEO, on something
critical that will happen or happened, is very strong; the article must be
understood"). PAID (Claude Haiku 5.5, Batch): test on 50 first (approved
2026-12-08), full use only with the user's OK.

1. `prefilter` (free): title / start of text names a senior role or a
   well-known speaker AND a speech verb or a quotation.
2. Claude reads title + first 400 characters and answers in a fixed JSON:
   who speaks, role, official or not, about what, critical or not, which
   stocks / sectors and in which direction.

Run: python -m scanner news-claude test
"""
from __future__ import annotations

import json
import logging
import random
import re
import time

import pandas as pd

from . import store
from .extract import _anthropic

log = logging.getLogger("scanner")

MODEL = "claude-haiku-5-5"
PRICE_IN, PRICE_OUT = 0.05, 0.25     # $ per 1M tokens, Batch (half of $0.10 / $0.50)

ROLE = (r"\b(?:CEO|chief executive|CFO|chief financial|COO|CTO|chair(?:man|woman)?|founder|"
        r"president|vice president|executive|boss|"
        r"secretary|minister|senator|congress(?:man|woman)|governor|official|"
        r"Fed(?:eral Reserve)? (?:chair|governor|president)|central bank|regulator|"
        r"FDA|SEC chair|Pentagon|White House|Trump|Powell|Musk|Huang|Altman|Dimon|Buffett|Bezos|"
        r"Zuckerberg|Cook|Nadella|Pichai)\b")
SPEECH = (r"\b(?:says?|said|told|tells|warns?|warned|predicts?|expects?|sees|believes?|"
          r"announce[sd]?|confirm(?:s|ed)?|reveal(?:s|ed)?|plans?|vows?|pledges?|calls? for|"
          r"according to|interview|remarks?|comments?|statement)\b|[\"“”]")


def prefilter(d: pd.DataFrame) -> pd.Series:
    text = d["title"].fillna("") + " " + d["content"].fillna("").str[:250]
    return text.str.contains(ROLE, case=False, regex=True) & text.str.contains(SPEECH, case=False, regex=True)


SYSTEM = """You read the headline and the first lines of a financial news \
article and decide whether it reports a STATEMENT by a SENIOR person that \
can move stocks. Senior = CEO, CFO, chair, founder, or a top government \
official (President, cabinet secretary, Fed chair or governor, regulator \
head, Pentagon / Department of War leadership), or a famous investor.
Rules:
- senior_statement = true only if the article is mainly about what such a \
person SAID (a quote, a warning, a forecast, a plan, a decision) AND the \
person speaks about THEIR OWN company or, for officials, about their own \
area of power. An article that only mentions a CEO is false. Analysts, \
strategists, fund managers, journalists, and CEOs of research, advisory or \
media firms giving an opinion on OTHER companies are NOT senior speakers: \
false.
- official = true if the statement is a formal act or announcement (an \
executive order, a signed contract, a company press release, earnings \
guidance, a Fed decision); false for an interview, a remark, a post or a \
leak ("unofficial").
- importance: 3 = critical (a decision or event that clearly changes a \
company's or sector's business: big order, ban, tariff, guidance cut, \
supply deal, regulation); 2 = significant; 1 = minor; 0 = noise.
- timing: "happened" (already decided / done), "will_happen" (announced \
for the future), "opinion" (a view or forecast only).
- affected: up to 5 items, each a US stock ticker WITHOUT exchange suffix \
(e.g. NVDA, not NVDA.US), if clearly named, or a \
sector ("none" when a ticker is given and no sector applies), with direction +1 (good for it), -1 (bad), 0 (unclear). Use the \
tickers listed with the article when they are the ones affected.
- about: one short English sentence on what was said.
- Use only what the text says. If unsure, choose the lower importance."""

SECTORS = ["Information Technology", "Communication Services", "Consumer Discretionary", "Consumer Staples",
           "Energy", "Financials", "Health Care", "Industrials", "Materials", "Real Estate", "Utilities"]
SCHEMA = {
    "type": "object",
    "properties": {
        "senior_statement": {"type": "boolean"},
        "speaker": {"type": ["string", "null"]},
        "speaker_role": {"type": ["string", "null"]},
        "organization": {"type": ["string", "null"]},
        "official": {"type": "boolean"},
        "importance": {"type": "integer", "enum": [0, 1, 2, 3]},
        "timing": {"type": "string", "enum": ["happened", "will_happen", "opinion"]},
        "about": {"type": "string"},
        "affected": {"type": "array", "items": {
            "type": "object",
            "properties": {"ticker": {"type": ["string", "null"]},
                           "sector": {"type": "string", "enum": SECTORS + ["none"]},
                           "direction": {"type": "integer", "enum": [-1, 0, 1]}},
            "required": ["ticker", "sector", "direction"], "additionalProperties": False}},
    },
    "required": ["senior_statement", "speaker", "speaker_role", "organization", "official", "importance",
                 "timing", "about", "affected"],
    "additionalProperties": False,
}


def _prompt(r) -> str:
    syms = ", ".join(s for s in str(r.symbols).split(",") if s.endswith(".US"))
    return (f"Date: {r.date:%Y-%m-%d}\nTickers listed with the article: {syms or '-'}\n"
            f"Headline: {r.title}\nText: {r.content}")


def sample_test(n: int = 50, n_control: int = 10, seed: int = 3) -> pd.DataFrame:
    """Recent articles: n - n_control that pass the prefilter + n_control that
    do not (to see what the prefilter misses)."""
    from . import news
    end = pd.Timestamp.today()
    d = news.load((end - pd.Timedelta(days=40)).strftime("%Y-%m-%d"))
    if len(d) < 500:        # history not downloaded yet: fetch a fresh sample
        syms = news._symbols()
        random.Random(seed).shuffle(syms)
        rows = []
        for s in ["NVDA.US", "TSLA.US", "LMT.US", "AAPL.US", "XOM.US", "JPM.US"] + syms[:150]:
            rows += news.fetch_symbol(s, (end - pd.Timedelta(days=5)).strftime("%Y-%m-%d"),
                                      (end + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))
        d = news._frame(rows)
    d = d.assign(passes=prefilter(d))
    log.info("prefilter: %d of %d recent articles pass (%.0f%%)", int(d.passes.sum()), len(d), 100 * d.passes.mean())
    s = pd.concat([d[d.passes].sample(n - n_control, random_state=seed),
                   d[~d.passes].sample(n_control, random_state=seed)], ignore_index=True)
    s["custom_id"] = [f"a{i:04d}" for i in range(len(s))]
    store.save_table(s, "news_claude_test_set")
    store.save_json({"pass_share": float(d.passes.mean()), "articles": int(len(d))}, "claude", "news_prefilter.json")
    return s


def submit(name: str) -> str:
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request
    s = store.load_table(f"{name}_set")
    reqs = []
    for r in s.itertuples():
        params = {"model": MODEL, "max_tokens": 4000,
                  "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                  "system": SYSTEM, "messages": [{"role": "user", "content": _prompt(r)}]}
        reqs.append(Request(custom_id=r.custom_id, params=MessageCreateParamsNonStreaming(**params)))
    batch = _anthropic().messages.batches.create(requests=reqs)
    store.save_json({"batch_id": batch.id}, "claude", f"{name}_batch.json")
    log.info("news batch %s: %d requests", batch.id, len(reqs))
    return batch.id


def collect(name: str) -> pd.DataFrame:
    c = _anthropic()
    batch_id = json.loads(store.raw_path("claude", f"{name}_batch.json").read_text())["batch_id"]
    while c.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(20)
    rows, tok = [], [0, 0]
    for res in c.messages.batches.results(batch_id):
        base = {"custom_id": res.custom_id, "status": res.result.type}
        if res.result.type == "succeeded":
            m = res.result.message
            tok[0] += m.usage.input_tokens
            tok[1] += m.usage.output_tokens
            txt = next((b.text for b in m.content if b.type == "text"), "")
            try:
                base.update(json.loads(txt))
            except json.JSONDecodeError:
                base["status"] = "bad_json"
        rows.append(base)
    out = pd.DataFrame(rows)
    out["affected"] = out["affected"].apply(json.dumps) if "affected" in out else None
    cost = tok[0] / 1e6 * PRICE_IN + tok[1] / 1e6 * PRICE_OUT
    log.info("news claude %s: %d results, tokens %d in / %d out, cost ~$%.4f", name, len(out), *tok, cost)
    store.save_json({"input_tokens": tok[0], "output_tokens": tok[1], "cost": cost}, "claude", f"{name}_usage.json")
    store.save_table(out, f"{name}_results")
    return out


# ---------------------------------------------------------------- daily use
# Approved by the user (2026-12-08) for when the system runs every day
# (~$0.05/day). OFF until switched on: `python -m scanner news-claude on`.
DAILY_TABLE = "news_claude_daily"
DAILY_MAX = 3000          # articles per day at most


def enabled() -> bool:
    from .daily import load_state
    return bool(load_state().get("news_claude", {}).get("enabled"))


def set_enabled(on: bool) -> None:
    from .daily import mark_done
    mark_done("news_claude", enabled=on)
    log.info("news Claude reading: %s", "ON" if on else "OFF")


def daily_candidates(days: int = 3) -> pd.DataFrame:
    from . import news
    d = news.load((pd.Timestamp.today() - pd.Timedelta(days=days)).strftime("%Y-%m-%d"))
    d = d[d["date"] >= pd.Timestamp.today().normalize() - pd.Timedelta(days=days)].drop_duplicates("link")
    d = d[prefilter(d)]
    if store.has_table(DAILY_TABLE):
        d = d[~d["link"].isin(store.load_table(DAILY_TABLE, columns=["link"])["link"])]
    return d.sort_values("date", ascending=False).head(DAILY_MAX).reset_index(drop=True)


def estimate(d: pd.DataFrame) -> float:
    """Dollar estimate (doubled for safety like the other paid steps)."""
    chars = len(SYSTEM) * len(d) + sum(len(_prompt(r)) for r in d.itertuples())
    return 2 * (chars / 3.2 / 1e6 * PRICE_IN + len(d) * 300 / 1e6 * PRICE_OUT)


def run_daily(budget=None, dry: bool = False) -> None:
    """Read the new prefiltered articles. Skipped when switched off or when the
    estimate passes the Claude budget of the daily run."""
    if not enabled():
        log.info("news Claude reading is OFF (python -m scanner news-claude on)")
        return
    d = daily_candidates()
    cost = estimate(d) if len(d) else 0.0
    log.info("news Claude: %d new prefiltered articles, estimate $%.3f", len(d), cost)
    if d.empty or dry:
        return
    if budget is None:
        from .claude_daily import Budget
        budget = Budget()
    if not budget.allows(cost, f"news ({len(d)} articles)"):
        return
    name = f"news_claude_d{pd.Timestamp.today():%Y%m%d%H%M}"
    d["custom_id"] = [f"a{i:05d}" for i in range(len(d))]
    store.save_table(d, f"{name}_set")
    submit(name)
    res = collect(name)
    budget.spend(cost)
    out = d[["custom_id", "link", "date", "title", "symbols"]].merge(res, on="custom_id", how="left")
    out["read_at"] = pd.Timestamp.today().normalize()
    if store.has_table(DAILY_TABLE):
        out = pd.concat([store.load_table(DAILY_TABLE), out], ignore_index=True).drop_duplicates("link", keep="last")
    store.save_table(out.drop(columns=["custom_id"]), DAILY_TABLE)


def run(action: str | None) -> None:
    if action == "test":
        if not store.has_table("news_claude_test_set"):
            sample_test()
        submit("news_claude_test")
        collect("news_claude_test")
    elif action in ("on", "off"):
        set_enabled(action == "on")
    elif action == "daily":
        run_daily()
    elif action == "collect":
        collect("news_claude_test")
    else:
        raise SystemExit("news-claude test|collect|on|off|daily")
