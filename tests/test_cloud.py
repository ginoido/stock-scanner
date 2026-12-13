from scanner import cloud


def _fake_bucket(monkeypatch, tmp_path):
    bucket: dict[str, bytes] = {}
    monkeypatch.setattr(cloud, "put_bytes", lambda k, d: bucket.__setitem__(k, bytes(d)))
    monkeypatch.setattr(cloud, "get_bytes", lambda k: bucket.get(k))
    monkeypatch.setattr(cloud, "delete", lambda k: bucket.pop(k, None))
    monkeypatch.setattr(cloud, "list_keys", lambda p: sorted(k for k in bucket if k.startswith(p)))
    monkeypatch.setattr(cloud, "PART", 10)  # force multi-part files
    return bucket


def _use_dir(monkeypatch, d):
    monkeypatch.setattr(cloud, "DATA_DIR", d)
    monkeypatch.setattr(cloud, "CLEAN_DIR", d / "clean")


def test_push_pull_roundtrip(monkeypatch, tmp_path):
    bucket = _fake_bucket(monkeypatch, tmp_path)
    src, dst = tmp_path / "src", tmp_path / "dst"
    (src / "clean").mkdir(parents=True)
    (src / "raw" / "sec").mkdir(parents=True)
    (src / "clean" / "big.parquet").write_bytes(b"x" * 35)          # 4 parts
    (src / "raw" / "sec" / "a.json").write_text("{}")
    (src / "clean" / "skip.tmp").write_text("ignored")
    _use_dir(monkeypatch, src)
    cloud.push()
    assert sum(k.startswith("objects/") for k in bucket) == 5

    # second push with one change uploads only the changed file
    (src / "raw" / "sec" / "a.json").write_text('{"b": 1}')
    before = set(bucket)
    cloud.push()
    new_objects = {k for k in set(bucket) - before if k.startswith("objects/")}
    assert len(new_objects) == 1

    _use_dir(monkeypatch, dst)
    cloud.pull()
    assert (dst / "clean" / "big.parquet").read_bytes() == b"x" * 35
    assert (dst / "raw" / "sec" / "a.json").read_text() == '{"b": 1}'
    assert not (dst / "clean" / "skip.tmp").exists()

    # an older snapshot can still be restored
    first = cloud.snapshots()[0]
    cloud.pull(first)
    assert (dst / "raw" / "sec" / "a.json").read_text() == "{}"


def test_many_small_files_are_packed(monkeypatch, tmp_path):
    bucket = _fake_bucket(monkeypatch, tmp_path)
    monkeypatch.setattr(cloud, "PART", 10**9)
    monkeypatch.setattr(cloud, "PACK_MIN", 3)
    src, dst = tmp_path / "src", tmp_path / "dst"
    sub = src / "raw" / "sec" / "submissions"
    sub.mkdir(parents=True)
    for i in range(5):
        (sub / f"CIK{i}.json").write_text(f'{{"i": {i}}}')
    _use_dir(monkeypatch, src)
    cloud.push()
    first = {k for k in bucket if k.startswith("objects/")}
    assert len(first) == 1                      # one archive, not 5 files
    cloud.push()                                # unchanged -> same checksum
    assert {k for k in bucket if k.startswith("objects/")} == first
    _use_dir(monkeypatch, dst)
    cloud.pull()
    got = sorted(p.name for p in (dst / "raw" / "sec" / "submissions").iterdir())
    assert got == [f"CIK{i}.json" for i in range(5)]
    assert (dst / "raw" / "sec" / "submissions" / "CIK3.json").read_text() == '{"i": 3}'


def test_generation_packs_upload_only_new_files(monkeypatch, tmp_path):
    bucket = _fake_bucket(monkeypatch, tmp_path)
    monkeypatch.setattr(cloud, "PART", 10**9)
    monkeypatch.setattr(cloud, "PACK_MIN", 3)
    src, dst = tmp_path / "src", tmp_path / "dst"
    sub = src / "raw" / "text"
    sub.mkdir(parents=True)
    for i in range(10):
        (sub / f"f{i}.txt").write_text(f"v1 {i}")
    _use_dir(monkeypatch, src)
    cloud.push()
    assert sum(k.startswith("objects/") for k in bucket) == 1
    # one new file and one changed file: a small new archive, the old one kept
    (sub / "f10.txt").write_text("new")
    (sub / "f3.txt").write_text("v2 3")
    cloud.push()
    m = cloud._manifest()["files"]
    packs = sorted(k for k in m if cloud._is_pack(k))
    assert len(packs) == 2
    assert sorted(m[packs[1]]["members"]) == ["f10.txt", "f3.txt"]
    # f3 changes back to its first version: it must still win on pull
    (sub / "f3.txt").write_text("v1 3")
    cloud.push()
    _use_dir(monkeypatch, dst)
    cloud.pull()
    d = dst / "raw" / "text"
    assert (d / "f3.txt").read_text() == "v1 3"
    assert (d / "f10.txt").read_text() == "new"
    assert sorted(p.name for p in d.iterdir()) == sorted(f"f{i}.txt" for i in range(11))
    # most files changed -> the old archives are repacked into one
    _use_dir(monkeypatch, src)
    for i in range(11):
        (sub / f"f{i}.txt").write_text(f"v3 {i}")
    cloud.push()
    m = cloud._manifest()["files"]
    assert len([k for k in m if cloud._is_pack(k)]) == 1


def test_legacy_single_pack_is_still_read(monkeypatch, tmp_path):
    bucket = _fake_bucket(monkeypatch, tmp_path)
    monkeypatch.setattr(cloud, "PART", 10**9)
    src, dst = tmp_path / "src", tmp_path / "dst"
    sub = src / "raw" / "sub"
    sub.mkdir(parents=True)
    (sub / "a.json").write_text("A")
    _use_dir(monkeypatch, src)
    cloud._make_pack(sub, tmp_path / "legacy.tgz")
    import hashlib, json
    data = (tmp_path / "legacy.tgz").read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    bucket[f"objects/{sha}"] = data
    man = {"created": "x", "files": {"raw/sub/_packed.tar.gz": {"sha": sha, "size": len(data), "parts": 1}}}
    bucket["manifests/latest.json"] = json.dumps(man).encode()
    _use_dir(monkeypatch, dst)
    cloud.pull()
    assert (dst / "raw" / "sub" / "a.json").read_text() == "A"


def test_one_snapshot_per_day_is_kept(monkeypatch, tmp_path):
    from datetime import datetime, timezone
    bucket = _fake_bucket(monkeypatch, tmp_path)
    for n in ["20261210T080000Z", "20261210T090000Z", "20261211T080000Z", "20261212T080000Z",
              "20261212T090000Z", "20261212T100000Z", "20261201T080000Z"]:
        bucket[f"manifests/{n}.json"] = b'{"files": {}}'
    cloud._prune(datetime(2026, 12, 12, 12, tzinfo=timezone.utc))
    left = sorted(k for k in bucket if k.startswith("manifests/"))
    assert left == ["manifests/20261210T090000Z.json", "manifests/20261211T080000Z.json",
                    "manifests/20261212T080000Z.json", "manifests/20261212T090000Z.json",
                    "manifests/20261212T100000Z.json"]


def test_archive_put_and_get(monkeypatch, tmp_path):
    bucket = _fake_bucket(monkeypatch, tmp_path)
    _use_dir(monkeypatch, tmp_path)
    (tmp_path / "clean").mkdir()
    (tmp_path / "clean" / "old.parquet").write_bytes(b"old data")
    cloud.archive_put(["clean/old.parquet"])
    assert not (tmp_path / "clean" / "old.parquet").exists()
    assert cloud.archive_list() == ["clean/old.parquet"]
    cloud._prune(__import__("datetime").datetime.now(__import__("datetime").timezone.utc))
    assert "archive/clean/old.parquet" in bucket          # never pruned
    cloud.archive_get("clean/old.parquet")
    assert (tmp_path / "clean" / "old.parquet").read_bytes() == b"old data"
