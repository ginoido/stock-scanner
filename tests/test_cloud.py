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
