"""Command line entry point.

    python -m scanner universe        # build the stock list
    python -m scanner sec             # filings + financial facts for the list
    python -m scanner sec-instances   # XBRL of filings missing from companyfacts
    python -m scanner prices          # full daily price history (+ benchmarks)
    python -m scanner benchmarks      # SPY, QQQ, sector ETFs... only
    python -m scanner yahoo [--limit N]
    python -m scanner insider
    python -m scanner 13f
    python -m scanner short-interest
    python -m scanner macro           # FRED + EIA + Damodaran
    python -m scanner fdic
    python -m scanner trials
    python -m scanner lease-rpages    # IFRS lease payments from SEC's rendered cash-flow pages
    python -m scanner fundamentals    # clean financial statements (stage 2)
    python -m scanner analyze         # metrics + fair value ranges (stage 2)
    python -m scanner all             # everything above, in order (restores Claude results first)
    python -m scanner snapshot        # save Claude results to snapshots/ (commit them)
    python -m scanner restore         # copy Claude results from snapshots/ to data/
    python -m scanner status          # what has been collected
    python -m scanner daily           # incremental update + valuation + push (see daily.py)
    python -m scanner claude-daily [dry]  # paid Claude steps on new filings only
    python -m scanner push            # upload changed data/ files to the R2 bucket
    python -m scanner pull [NAME|list]  # download the latest (or a named) snapshot
    python -m scanner extract-test prepare|submit|collect   # Claude API test
    python -m scanner extract-debt prepare|submit|collect   # debt for debt-unknown companies
    python -m scanner captive prepare|run|build              # finance arms (Ford Credit...)
    python -m scanner oil xbrl|run|build                     # oil & gas reserves
    python -m scanner interim prepare|run|build              # foreign filers' 6-K results
    python -m scanner kpi test|run|build                     # operating KPIs from filing text
    python -m scanner backtest prices|map|sec|fundamentals|run|calibrate   # stage 3 (backtest.py)
    python -m scanner eodhd econ|fundamentals|parse|all   # keep EODHD data before the cancel
"""
from __future__ import annotations

import argparse
import logging
import time

import pandas as pd

from . import store
from .sources import macro, other, sec, yahoo
from .universe import build_universe

log = logging.getLogger("scanner")


def _universe() -> pd.DataFrame:
    if not store.has_table("universe"):
        return build_universe()
    return store.load_table("universe")


def cmd_universe(args):
    build_universe()


def cmd_sec(args):
    u = _universe()
    ciks = u["cik"].tolist()[: args.limit] if args.limit else u["cik"].tolist()
    sec.collect_companies(ciks)


def cmd_custom_da(args):
    """D&A from companies' own XBRL tags (Rayonier), 2026-12-07."""
    from .custom_da import collect
    collect()


def cmd_extra_facts(args):
    """Concession investments and finance income (v5.3), 2026-12-27."""
    from .extra_facts import collect
    collect()


def cmd_country_risk(args):
    """Damodaran's country risk premiums (v5.3)."""
    from .country_risk import collect
    collect()


def cmd_sec_instances(args):
    from .sources.xbrl_instance import collect_missing_instances
    collect_missing_instances()


def cmd_prices(args):
    u = _universe()
    tickers = u["ticker"].tolist()[: args.limit] if args.limit else u["ticker"].tolist()
    df = yahoo.download_prices(tickers, period="max")
    store.save_table(df, "prices_daily")
    log.info("Prices: %d rows, %d tickers", len(df), df["ticker"].nunique())
    cmd_benchmarks(args)


# Indices and sector ETFs: SPY is needed for beta; the rest for stage 4/6.
BENCHMARKS = ["SPY", "QQQ", "DIA", "IWM", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY",
              "XLP", "XLU", "XLB", "XLRE", "XLC", "SMH", "XBI", "KRE"]


def cmd_benchmarks(args):
    df = yahoo.download_prices(BENCHMARKS, period="max")
    if df.empty or "SPY" not in set(df["ticker"]):
        raise RuntimeError("Benchmark prices missing (SPY is needed for beta)")
    store.save_table(df, "prices_benchmarks")
    log.info("Benchmarks: %d rows, %d tickers", len(df), df["ticker"].nunique())


def cmd_yahoo(args):
    u = _universe()
    tickers = u["ticker"].tolist()[: args.limit] if args.limit else u["ticker"].tolist()
    yahoo.collect_details(tickers)


def cmd_insider(args):
    sec.collect_insider_transactions(set(_universe()["cik"]))


def cmd_13f(args):
    sec.collect_13f()


def cmd_short_interest(args):
    u = _universe()
    symbols = set(",".join(u["all_tickers"]).split(","))
    other.collect_short_interest(symbols)


def cmd_macro(args):
    macro.collect_fred()
    macro.collect_eia()
    macro.collect_damodaran()
    cmd_country_risk(args)
    from .fx import collect_yahoo_fx
    collect_yahoo_fx()


def cmd_fdic(args):
    other.collect_fdic()


def cmd_trials(args):
    u = _universe()
    hc = u[u["sub_industry"].isin(["pharma_biotech", "medtech", "life_science_tools"])]
    if args.limit:
        hc = hc.head(args.limit)
    other.collect_clinical_trials(hc[["cik", "ticker", "name"]])


def cmd_kpi(args):
    """Claude API: operating KPIs (same-store sales, occupancy, backlog, NRR)."""
    from . import kpi
    action = args.action or "test"
    if action == "test":
        kpi.prepare("kpi_test", sample=50)
        kpi.submit("kpi_test")
        kpi.collect("kpi_test")
        kpi.build(["kpi_test"])
    elif action == "run":
        kpi.prepare("kpi_all")
        kpi.submit("kpi_all")
        kpi.collect("kpi_all")
        kpi.build(["kpi_test", "kpi_all"])
    elif action == "build":
        from .daily import load_state
        kpi.build(["kpi_test", "kpi_all"] + load_state().get("claude", {}).get("kpi_runs", []))


def cmd_lease_rpages(args):
    from .lease_rpages import collect, collect_presentation
    collect()
    collect_presentation()


def cmd_fundamentals(args):
    from .fundamentals import build_fundamentals
    import gc
    if not store.has_table("sec_facts_predecessors"):
        build_fundamentals()
        sec.collect_predecessor_facts()   # needs fundamentals to spot short histories
        gc.collect()
    build_fundamentals()
    from .bank_fdic import append_fdic_banks
    log.info("Banks added from FDIC data: %d", append_fdic_banks())


def cmd_analyze(args):
    from .analysis import analyze
    from .daily import mark_done
    analyze()
    mark_done("analyze")   # the freshness control sees a manual run too


def cmd_extract_test(args):
    """Claude API accuracy test on ~50 filings: prepare, submit, collect."""
    from . import extract
    action = args.action or "prepare"
    if action == "prepare":
        extract.prepare()
    elif action == "submit":
        extract.submit()
    elif action == "collect":
        extract.collect()
        summary, _ = extract.accuracy()
        print(summary.to_string(index=False))
    elif action == "report":
        summary, _ = extract.accuracy()
        print(summary.to_string(index=False))


def cmd_extract_debt(args):
    """Claude API: debt of all not_valued_debt_unknown companies."""
    from . import extract
    action = args.action or "prepare"
    if action == "prepare":
        extract.prepare_debt_missing()
    elif action == "submit":
        extract.submit("debt_missing", run="v1")
    elif action == "collect":
        extract.collect("debt_missing", run="v1")
        extract.apply_debt()
    elif action == "apply":
        extract.apply_debt()


def cmd_captive(args):
    """Claude API: finance-arm numbers of captive-finance companies."""
    from . import captive
    action = args.action or "prepare"
    {"prepare": captive.prepare, "run": captive.run_all, "build": captive.build}[action]()


def cmd_oil(args):
    """Oil reserves: XBRL standardized measure (free), then Claude."""
    from . import oil
    action = args.action or "xbrl"
    if action == "xbrl":
        oil.collect_xbrl()
    elif action == "run":
        oil.submit("oil_all")
        oil.collect("oil_all")
        oil.build(["oil_test", "oil_all"])
    elif action == "build":
        oil.build(["oil_test", "oil_all"])


def cmd_analogs(args):
    """Similar past situations: build | test | apply | all (free)."""
    from . import analogs
    analogs.run(args.action or "all")


def cmd_yahoo_statements(args):
    """Yahoo financial statements (free): all | stale | TICKER ... (default all)."""
    from . import store, yahoo_statements as ys
    a = ([args.action] if getattr(args, "action", None) else []) + list(getattr(args, "rest", None) or [])
    if not a or a == ["all"]:
        st = ys.stale_tickers()
        u = store.load_table("universe", columns=["ticker"])["ticker"].dropna().astype(str).tolist()
        ys.collect(st + [t for t in u if t not in st])
    elif a == ["stale"]:
        ys.collect(ys.stale_tickers())
    else:
        ys.collect(a)


def cmd_yahoo_interim(args):
    """Stale foreign filers' newer statements from Yahoo (free; replaces EODHD)."""
    from . import eodhd_interim
    eodhd_interim.build(source="yahoo")


def cmd_check_yahoo(args):
    """Standing control of our numbers against Yahoo's recent quarters."""
    from . import eodhd_check
    eodhd_check.run(source="yahoo")


def cmd_econ(args):
    """Economic calendar without EODHD (Nasdaq consensus, Forex Factory,
    Yahoo dates, FRED official dates, FOMC). econ [nasdaq|nasdaq-history|ff|yahoo|fred|fomc|map|compare|build|all]."""
    from . import econ_calendar
    econ_calendar.run(args.action)


def cmd_journal(args):
    """Prediction journal (every day what the system said) and the control
    page data/site/control_he.html. journal [record|score|page|all]."""
    from . import journal
    journal.run(args.action)


def cmd_value_page(args):
    """Page 1: the value page data/site/value_he.html."""
    from . import value_page
    value_page.build()


def cmd_events(args):
    """Company events from 2010 (free): SEC 8-K items + FDA approvals, each
    with the 2-day move vs the S&P 500. events [all|bt|fda|build|update]."""
    from . import events
    from .daily import mark_done
    events.run(args.action)
    if args.action in (None, "all", "update", "build"):
        mark_done("events")   # the freshness control sees a manual run too


def cmd_sec_themes(args):
    """Page 4: themes in company filings (SEC full-text search, free):
    companies writing about each theme per month, rising themes, test on
    the past. sec-themes [fetch|build|test|all]."""
    from . import sec_themes
    sec_themes.run(args.action)


def cmd_statement_impact(args):
    """Which statements (any influential person / body, any subject) moved the
    stocks they were about on the day itself, vs ordinary days.
    statement-impact [extract|measure|report|all]."""
    from . import statement_impact
    statement_impact.run(args.action)


def cmd_news_feed(args):
    """Page 4: the daily news feed (government, influential people, companies,
    trade sites), classified by rules, linked to cheap / fair stocks, journaled
    (weight zero), with past impact power, outcomes at the end of the day, key
    figures and suppliers. news-feed [collect|classify|weights|outcomes|page|all]."""
    from . import news_feed
    news_feed.run(args.action)


def cmd_statements(args):
    """Page 4: statements from the source itself (Trump's Truth Social posts,
    presidential documents 2009+, YouTube interviews of influential people):
    after a statement on a sector, does the sector ETF go on moving?
    statements [truth|presdocs|interviews|prices|test|all|
    claude-sample|claude-all|claude-test] (claude-* are PAID)."""
    from . import statements_history
    statements_history.run(args.action)


def cmd_news_speakers(args):
    """Page 4: statements by influential people / institutions in the news
    titles (2021+): reaction on day 0 and whether the move goes on, and the
    cheap / fair stocks of the same industry. news-speakers [extract|test|all]."""
    from . import news_speakers
    news_speakers.run(args.action)


def cmd_freshness(args):
    """When was each company's last report, when is the next due, which are
    late (company late, or filed at SEC and not in our numbers); and how
    fresh every data source is. `freshness retry` re-reads the companies
    whose newer SEC filing is missing in our numbers."""
    from . import freshness
    if args.action == "retry":
        freshness.retry_missing()
    freshness.run()


def cmd_eodhd_interim(args):
    """Stale foreign filers' newer statements from EODHD (free, method v3.4)."""
    from . import eodhd_interim
    eodhd_interim.build()


def cmd_threshold_check(args):
    """Control: do the judgement thresholds look clearly wrong? (not tuning)"""
    from . import threshold_check
    threshold_check.run()


def cmd_macro_study(args):
    """Stage 5a study: macro announcements / state of the economy vs sectors."""
    from . import macro_study
    macro_study.run()


def cmd_macro_board(args):
    """Stage 5a: macro board, macro page, macro score (info only)."""
    from . import macro_board
    macro_board.run()


def cmd_news(args):
    """Stage 5b: news collection (history | daily | fedreg | dod)."""
    from . import news
    news.run(args.action)


def cmd_news_claude(args):
    """Stage 5b: Claude reads articles that may quote a senior person (PAID)."""
    from . import news_claude
    news_claude.run(args.action)


def cmd_news_themes(args):
    """Stage 5b: hot sectors, rising themes, news score per stock (build | study | page)."""
    from . import news_themes
    news_themes.run(args.action)


def cmd_news_contracts(args):
    """Stage 5b: DoD contracts -> stocks, size vs revenue, control study (match | study)."""
    from . import news_contracts
    news_contracts.run(args.action)


def cmd_news_gdelt(args):
    """Stage 5b: GDELT headlines from thousands of sites (raw 15-minute files)."""
    from . import news_gdelt
    news_gdelt.run(args.action)


def cmd_overpriced_study(args):
    """Control study: expensive + known weak-return signals (no method change)"""
    from . import overpriced_study
    overpriced_study.run()


def cmd_interim(args):
    """Claude API: interim results of foreign filers from 6-K text."""
    from . import interim
    action = args.action or "prepare"
    # build with EVERY run (a bare build() keeps only the first run)
    from .daily import load_state
    names = ["interim"] + load_state().get("claude", {}).get("interim_runs", [])
    {"prepare": interim.prepare, "build": lambda: interim.build(names),
     "run": lambda: (interim.submit(), interim.collect(), interim.build(names))}[action]()


def cmd_snapshot(args):
    from .snapshot import save
    save()


def cmd_restore(args):
    from .snapshot import restore
    restore()


def cmd_daily(args):
    from . import daily
    daily.run(push=args.action != "nopush")


def cmd_claude_daily(args):
    from . import claude_daily
    claude_daily.run(dry=args.action == "dry")


def cmd_backtest(args):
    from . import backtest
    backtest.run(args.action)


def cmd_equity_income(args):
    """Free: is investee income inside operating income (XBRL calc tree)?"""
    from . import equity_income
    equity_income.collect()


def cmd_listed_investments(args):
    """Free: quoted market value of listed equity-method investees (SEC)."""
    from . import listed_investments
    listed_investments.collect()


def cmd_contingent(args):
    """Claude API: contingent liabilities from the filing notes."""
    from . import contingent
    contingent.run(args.action)


def cmd_eodhd(args):
    from . import eodhd_extra
    eodhd_extra.run(args.action)


def cmd_push(args):
    from . import cloud
    cloud.push()


def cmd_pull(args):
    from . import cloud
    if args.action == "list":
        print("\n".join(cloud.snapshots()))
    elif args.action == "usage":
        print(cloud.usage())
    else:
        cloud.pull(args.action)


def cmd_archive(args):
    """archive list | put <path in data/>... | get <path>: files taken out of
    data/ for good, kept in R2 under archive/ (never pruned)."""
    from . import cloud
    if args.action == "put":
        cloud.archive_put(args.rest)
    elif args.action == "get":
        for rel in args.rest:
            cloud.archive_get(rel)
    else:
        print("\n".join(cloud.archive_list()))


def cmd_check_eodhd(args):
    """Standing control: our statements vs EODHD's (same company, period,
    currency); `check-eodhd rebuild` re-parses the raw EODHD files."""
    from . import eodhd_check
    if args.action == "rebuild":
        eodhd_check.quarters(rebuild=True)
    eodhd_check.run()


def cmd_status(args):
    from .settings import CLEAN_DIR
    for path in sorted(CLEAN_DIR.glob("*.parquet")):
        df = pd.read_parquet(path)
        size = path.stat().st_size / 1e6
        print(f"{path.stem:45s} {len(df):>12,d} rows  {size:8.1f} MB")


STEPS = ["restore", "universe", "sec", "sec-instances", "lease-rpages", "custom-da", "extra-facts", "prices", "macro", "fdic", "short-interest",
         "insider", "13f", "trials", "yahoo", "eodhd-interim", "yahoo-statements", "yahoo-interim", "fundamentals", "listed-investments", "analyze",
         "check-eodhd", "check-yahoo", "freshness", "journal"]
COMMANDS = {
    "value-page": cmd_value_page, "journal": cmd_journal, "econ": cmd_econ, "events": cmd_events, "sec-themes": cmd_sec_themes, "news-speakers": cmd_news_speakers, "statements": cmd_statements, "news-feed": cmd_news_feed, "statement-impact": cmd_statement_impact, "freshness": cmd_freshness, "analogs": cmd_analogs, "yahoo-statements": cmd_yahoo_statements, "yahoo-interim": cmd_yahoo_interim, "check-yahoo": cmd_check_yahoo,
    "universe": cmd_universe, "sec": cmd_sec, "sec-instances": cmd_sec_instances, "custom-da": cmd_custom_da, "extra-facts": cmd_extra_facts, "country-risk": cmd_country_risk,
    "prices": cmd_prices, "lease-rpages": cmd_lease_rpages,
    "benchmarks": cmd_benchmarks, "yahoo": cmd_yahoo,
    "insider": cmd_insider, "13f": cmd_13f, "short-interest": cmd_short_interest,
    "macro": cmd_macro, "fdic": cmd_fdic, "trials": cmd_trials, "status": cmd_status,
    "fundamentals": cmd_fundamentals, "analyze": cmd_analyze, "check-eodhd": cmd_check_eodhd,
    "extract-test": cmd_extract_test, "extract-debt": cmd_extract_debt,
    "captive": cmd_captive, "oil": cmd_oil, "interim": cmd_interim, "eodhd-interim": cmd_eodhd_interim, "threshold-check": cmd_threshold_check, "overpriced-study": cmd_overpriced_study, "macro-study": cmd_macro_study, "macro-board": cmd_macro_board, "news": cmd_news, "news-claude": cmd_news_claude, "news-themes": cmd_news_themes, "news-contracts": cmd_news_contracts, "news-gdelt": cmd_news_gdelt,
    "snapshot": cmd_snapshot, "restore": cmd_restore,
    "push": cmd_push, "pull": cmd_pull, "archive": cmd_archive, "daily": cmd_daily, "kpi": cmd_kpi, "claude-daily": cmd_claude_daily,
    "backtest": cmd_backtest, "eodhd": cmd_eodhd, "contingent": cmd_contingent, "equity-income": cmd_equity_income, "listed-investments": cmd_listed_investments,
}


def main():
    parser = argparse.ArgumentParser(prog="scanner")
    parser.add_argument("command", choices=list(COMMANDS) + ["all"])
    parser.add_argument("action", nargs="?", default=None,
                        help="extract-test / extract-debt: prepare | submit | collect | report | apply")
    parser.add_argument("rest", nargs="*", help="archive put / get: paths inside data/")
    parser.add_argument("--limit", type=int, default=None, help="only the first N stocks")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)

    names = STEPS if args.command == "all" else [args.command]
    for name in names:
        t0 = time.time()
        log.info("=== %s ===", name)
        try:
            COMMANDS[name](args)
        except Exception:
            log.exception("Step %s failed", name)
            if args.command != "all":
                raise
        log.info("=== %s done in %.0fs ===", name, time.time() - t0)


if __name__ == "__main__":
    main()
