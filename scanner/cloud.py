"""Permanent home for data/: a private Cloudflare R2 bucket.

    python -m scanner push   # upload what changed in data/ (new snapshot)
    python -m scanner pull   # download the latest snapshot into data/

Layout in the bucket (content-addressed, so an unchanged file is never
uploaded twice and every snapshot is complete):
    objects/<sha256>[.partNN]        file contents (big files in parts)
    manifests/<UTC time>.json        {relative path: {sha, size, parts}}
    manifests/latest.json            copy of the newest manifest
    history/valuation/<date>.parquet one valuation_latest per day, kept forever

Snapshots from the last KEEP_DAYS days (and at least the last KEEP_MIN) are
kept; objects no kept snapshot uses are deleted, so a bad run can be undone
by pulling an older manifest (`pull --manifest <name>`).

Uses Cloudflare's REST API with a bearer token: CLOUDFLARE_API_TOKEN if set
(GitHub Actions), otherwise the session's network proxy adds it.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import tarfile
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from .settings import CLEAN_DIR, DATA_DIR

log = logging.getLogger(__name__)

API = "https://api.cloudflare.com/client/v4"
BUCKET = os.environ.get("SCANNER_R2_BUCKET", "stock-scanner-data")
PART = 90_000_000      # bytes per uploaded part (the REST API takes ~300 MB max)
KEEP_DAYS = 7
KEEP_MIN = 3
WORKERS = 8
PACK_MIN = 200       # a directory with this many files is uploaded as one archive
PACK_SUFFIX = "_packed.tar.gz"
SKIP_SUFFIXES = (".tmp", ".lock", ".partial")


# ---------------------------------------------------------------- HTTP

_session = requests.Session()
if os.environ.get("CLOUDFLARE_API_TOKEN"):
    _session.headers["Authorization"] = f"Bearer {os.environ['CLOUDFLARE_API_TOKEN']}"
_account: str | None = None


def _account_id() -> str:
    global _account
    if _account is None:
        _account = os.environ.get("SCANNER_R2_ACCOUNT_ID") or \
            _call("GET", f"{API}/accounts").json()["result"][0]["id"]
    return _account


def _objects_url(key: str = "") -> str:
    base = f"{API}/accounts/{_account_id()}/r2/buckets/{BUCKET}/objects"
    return f"{base}/{key}" if key else base


def _call(method: str, url: str, tries: int = 5, **kw) -> requests.Response:
    """One API request with retries. The API allows 1200 requests per 5
    minutes: on HTTP 429 wait until the window resets (does not count as a
    try)."""
    i, waits = 0, 0
    while i < tries:
        try:
            r = _session.request(method, url, timeout=600, **kw)
            if r.status_code == 404 and method == "GET":
                return r
            if r.status_code == 429 and waits < 30:
                waits += 1
                wait = _reset_seconds(r)
                log.warning("R2 rate limit reached, waiting %ds", wait)
                time.sleep(wait)
                continue
            if r.status_code < 500 and r.status_code != 429:
                r.raise_for_status()
                return r
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:  # network error: retry
            if isinstance(e, requests.HTTPError):
                raise
            err = str(e)
        wait = 2 ** i
        i += 1
        log.warning("R2 %s %s failed (%s), retry in %ds", method, url.rsplit("/objects", 1)[-1], err, wait)
        time.sleep(wait)
    raise RuntimeError(f"R2 {method} failed after {tries} tries: {url}")


def _reset_seconds(r: requests.Response) -> int:
    """Seconds until the rate-limit window resets (header `Ratelimit: ...;t=N`)."""
    for part in r.headers.get("Ratelimit", "").split(";"):
        if part.strip().startswith("t="):
            try:
                return min(int(part.strip()[2:]) + 2, 310)
            except ValueError:
                break
    return int(r.headers.get("Retry-After", 60))


def put_bytes(key: str, data: bytes) -> None:
    _call("PUT", _objects_url(key), data=data,
          headers={"Content-Type": "application/octet-stream"})


def get_bytes(key: str) -> bytes | None:
    r = _call("GET", _objects_url(key))
    return None if r.status_code == 404 else r.content


def delete(key: str) -> None:
    _call("DELETE", _objects_url(key))


def list_keys(prefix: str) -> list[str]:
    keys, cursor = [], None
    while True:
        params = {"prefix": prefix, "per_page": 1000}
        if cursor:
            params["cursor"] = cursor
        d = _call("GET", _objects_url(), params=params).json()
        keys += [o["key"] for o in d.get("result") or []]
        info = d.get("result_info") or {}
        cursor = info.get("cursor")
        if not info.get("is_truncated") or not cursor:
            return keys


# ---------------------------------------------------------------- files

def _pack_dirs() -> list[Path]:
    """Directories with many small files (e.g. raw/sec/submissions, ~3,200
    JSON files) are stored as one archive: one request instead of thousands."""
    counts: dict[Path, int] = {}
    for p in DATA_DIR.rglob("*"):
        if p.is_file():
            counts[p.parent] = counts.get(p.parent, 0) + 1
    return sorted(d for d, n in counts.items() if n >= PACK_MIN)


def _make_pack(d: Path, out: Path) -> None:
    """Byte-for-byte reproducible .tar.gz of a directory (sorted names, no
    times or owners), so an unchanged directory gives the same checksum."""
    with open(out, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for p in sorted(d.rglob("*")):
            if not p.is_file() or p.name.endswith(SKIP_SUFFIXES):
                continue
            info = tarfile.TarInfo(p.relative_to(d).as_posix())
            info.size, info.mode = p.stat().st_size, 0o644
            with open(p, "rb") as f:
                tar.addfile(info, f)


def _local_files(tmp: Path | None = None) -> dict[str, Path]:
    """Relative path -> file. With `tmp`, directories of many small files are
    replaced by an archive '<dir>/' + PACK_SUFFIX built in `tmp`."""
    packs = _pack_dirs() if tmp is not None else []
    out = {}
    for p in sorted(DATA_DIR.rglob("*")):
        if p.is_file() and not p.name.endswith(SKIP_SUFFIXES) and \
                not any(d in p.parents for d in packs):
            out[p.relative_to(DATA_DIR).as_posix()] = p
    for d in packs:
        rel = d.relative_to(DATA_DIR).as_posix()
        archive = tmp / (rel.replace("/", "__") + PACK_SUFFIX)
        _make_pack(d, archive)
        out[rel + "/" + PACK_SUFFIX] = archive
    return out


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _object_keys(entry: dict) -> list[str]:
    base = f"objects/{entry['sha']}"
    return [base] if entry["parts"] == 1 else [f"{base}.part{i:02d}" for i in range(entry["parts"])]


def _upload(path: Path, entry: dict) -> None:
    keys = _object_keys(entry)
    with open(path, "rb") as f:
        for key in keys:
            put_bytes(key, f.read(PART))


def _download(rel: str, entry: dict) -> None:
    target = DATA_DIR / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".partial")
    h = hashlib.sha256()
    with open(tmp, "wb") as f:
        for key in _object_keys(entry):
            data = get_bytes(key)
            if data is None:
                raise RuntimeError(f"missing object {key} for {rel}")
            h.update(data)
            f.write(data)
    if h.hexdigest() != entry["sha"]:
        tmp.unlink()
        raise RuntimeError(f"checksum mismatch for {rel}")
    if rel.endswith("/" + PACK_SUFFIX):
        with tarfile.open(tmp, "r:gz") as tar:
            tar.extractall(target.parent, filter="data")
        tmp.unlink()
    else:
        tmp.replace(target)


def _manifest(name: str = "latest.json") -> dict | None:
    data = get_bytes(f"manifests/{name}")
    return None if data is None else json.loads(data)


# ---------------------------------------------------------------- commands

def push() -> None:
    t0 = time.time()
    old = (_manifest() or {}).get("files", {})
    old_by_sha = {e["sha"]: e for e in old.values()}
    tmpdir = tempfile.TemporaryDirectory()
    files = _local_files(Path(tmpdir.name))
    with ThreadPoolExecutor(WORKERS) as ex:
        shas = dict(zip(files, ex.map(_sha, files.values())))
    entries, todo = {}, []
    for rel, path in files.items():
        size = path.stat().st_size
        entry = {"sha": shas[rel], "size": size, "parts": max(1, -(-size // PART))}
        entries[rel] = entry
        if entry["sha"] not in old_by_sha:
            todo.append((path, entry))
    # same content under two paths: upload once
    todo = list({e["sha"]: (p, e) for p, e in todo}.values())
    size = sum(e["size"] for _, e in todo)
    log.info("Push: %d files, %d new or changed (%.0f MB)", len(files), len(todo), size / 1e6)
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(lambda pe: _upload(*pe), todo))
    tmpdir.cleanup()

    now = datetime.now(timezone.utc)
    manifest = {"created": now.isoformat(timespec="seconds"), "files": entries}
    body = json.dumps(manifest).encode()
    put_bytes(f"manifests/{now:%Y%m%dT%H%M%S%fZ}.json", body)
    put_bytes("manifests/latest.json", body)

    val = CLEAN_DIR / "valuation_latest.parquet"
    if val.exists():
        put_bytes(f"history/valuation/{now:%Y-%m-%d}.parquet", val.read_bytes())
    _prune(now)
    log.info("Push done in %.0fs (manifest %s)", time.time() - t0, f"{now:%Y%m%dT%H%M%S%fZ}")


def _prune(now: datetime) -> None:
    names = sorted(k.split("/", 1)[1] for k in list_keys("manifests/") if k != "manifests/latest.json")
    cutoff = f"{now - timedelta(days=KEEP_DAYS):%Y%m%dT%H%M%S%fZ}"
    keep = [n for n in names if n >= cutoff] or []
    keep = sorted(set(keep) | set(names[-KEEP_MIN:]))
    drop = [n for n in names if n not in keep]
    used = set()
    for n in keep:
        m = _manifest(n)
        for e in (m or {}).get("files", {}).values():
            used.update(_object_keys(e))
    stale = [k for k in list_keys("objects/") if k not in used]
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(delete, stale + [f"manifests/{n}" for n in drop]))
    if stale or drop:
        log.info("Pruned %d old snapshots and %d unused objects", len(drop), len(stale))


def pull(manifest_name: str | None = None) -> None:
    t0 = time.time()
    m = _manifest(manifest_name or "latest.json")
    if m is None:
        raise RuntimeError("No snapshot in the bucket yet (run `python -m scanner push` first)")
    files = m["files"]
    local = _local_files()
    todo = [(rel, e) for rel, e in files.items()
            if rel.endswith("/" + PACK_SUFFIX) or rel not in local or local[rel].stat().st_size != e["size"] or _sha(local[rel]) != e["sha"]]
    size = sum(e["size"] for _, e in todo)
    log.info("Pull snapshot %s: %d files, %d to download (%.0f MB)",
             m["created"], len(files), len(todo), size / 1e6)
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(lambda re: _download(*re), todo))
    log.info("Pull done in %.0fs", time.time() - t0)


def snapshots() -> list[str]:
    return sorted(k.split("/", 1)[1] for k in list_keys("manifests/") if k != "manifests/latest.json")
