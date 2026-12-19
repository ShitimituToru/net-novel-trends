"""通信をしない単体テスト。値はすべて架空。"""
import datetime as dt
import gzip
import io
import json
import urllib.error

import pytest

from aggregate import build
from aggregate.period import aggregate_period
from ingest import run
from ingest.base import FetchError
from ingest.http import PoliteClient
from ingest.narou import NarouAdapter, normalize_keywords


class FakeRes(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def gz(obj):
    return gzip.compress(json.dumps(obj).encode() if not isinstance(obj, (bytes, str)) else
                         (obj.encode() if isinstance(obj, str) else obj))


class FakeApi:
    """URL を見て架空の応答を返す。"""

    def __init__(self):
        self.urls = []
        self.sleeps = []

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.urls.append(url)
        assert "net-novel-trends" in req.headers["User-agent"]
        assert "gzip=5" in url
        if "rankget" in url:
            if "20130502-w" in url:
                return FakeRes(b"DATE ERROR[2]")
            return FakeRes(gz([{"ncode": f"N{i:04d}AA", "pt": 1000 - i, "rank": i} for i in range(1, 11)]))
        assert "of=" in url
        codes = url.split("ncode=")[1].split("&")[0].split("-")
        rows = [{"allcount": len(codes)}]
        for c in codes:
            i = int(c[1:5])
            if i == 10:  # 10番は削除済み扱いで返さない
                continue
            rows.append({"ncode": c.upper(), "biggenre": 2 if i % 2 else 1, "genre": 201 if i % 2 else 101,
                         "keyword": "ＶＲＭＭＯ　チート 異世界転生 R15" if i <= 5 else "日常 チート",
                         "istensei": 1 if i <= 5 else 0, "istenni": 0, "isr15": 1, "iszankoku": 0,
                         "isbl": 0, "isgl": 0, "noveltype": 1, "end": 1, "length": 1000, "kaiwaritu": 30,
                         "general_firstup": "2013-01-01 00:00:00"})
        return FakeRes(gz(rows))


def client(api):
    return PoliteClient(opener=api, sleep=api.sleeps.append, clock=lambda: 0.0)


def test_normalize_keywords():
    assert normalize_keywords("ＶＲＭＭＯ　チート 異世界転生 R15 チート") == ["VRMMO", "チート"]
    assert normalize_keywords(None) == []


def test_interval_between_requests():
    api = FakeApi()
    a = NarouAdapter(client(api))
    a.fetch_ranking("m", dt.date(2013, 5, 1))
    a.fetch_ranking("m", dt.date(2013, 6, 1))
    assert api.sleeps and all(s >= 1.0 for s in api.sleeps)


def test_retry_then_fail():
    calls = []

    def boom(req, timeout=None):
        calls.append(1)
        raise urllib.error.URLError("down")

    sleeps = []
    c = PoliteClient(opener=boom, sleep=sleeps.append, clock=lambda: 0.0)
    with pytest.raises(FetchError):
        c.get("https://example.invalid/")
    assert len(calls) == 4  # 1回 + 再試行3回


def test_ranking_missing_date():
    a = NarouAdapter(client(FakeApi()))
    assert a.fetch_ranking("w", dt.date(2013, 5, 2)) is None


def test_period_dates():
    a = NarouAdapter(client(FakeApi()))
    w = a.period_dates("w", dt.date(2013, 1, 1), dt.date(2013, 5, 31))
    assert w[0] == dt.date(2013, 5, 7) and all(d.weekday() == 1 for d in w)
    m = a.period_dates("m", dt.date(2013, 5, 2), dt.date(2013, 8, 1))
    assert m == [dt.date(2013, 6, 1), dt.date(2013, 7, 1), dt.date(2013, 8, 1)]


def test_collect_and_build(tmp_path, monkeypatch):
    api = FakeApi()
    a = NarouAdapter(client(api))
    targets = [("m", dt.date(2013, 5, 1)), ("m", dt.date(2013, 6, 1)), ("w", dt.date(2013, 5, 7))]
    assert run.collect(a, targets, root=tmp_path, log=lambda *_: None) == 3
    # 作品情報はまとめて1回で引く
    assert sum("novelapi" in u for u in api.urls) == 1

    p = json.loads((tmp_path / "data/narou/periods/m/2013.json").read_text())
    first = p["periods"][0]
    assert first["n"] == 10 and first["found"] == 9
    assert first["kw"]["チート"] == 9 and first["kw"]["VRMMO"] == 5
    assert "異世界転生" not in first["kw"] and first["flags"]["tensei"] == 5

    # 生データ（Nコード）がファイルに残っていないこと
    for f in tmp_path.rglob("*.json"):
        assert "N0001AA" not in f.read_text()

    monkeypatch.setattr(build, "load_sites", lambda: {"narou": {"enabled": True, "label": "x", "source_note": "s"}})
    build.main(tmp_path / "data")
    meta = json.loads((tmp_path / "data/narou/meta.json").read_text())
    assert meta["kinds"]["m"]["missing_rate"] == 0.1
    kw = json.loads((tmp_path / "data/narou/keywords_m.json").read_text())
    assert kw["top"][0]["keyword"] == "チート"
    g = json.loads((tmp_path / "data/narou/genre_m.json").read_text())
    assert abs(sum(v[0] for v in g["big_genre"].values()) - 1) < 1e-3
    for f in tmp_path.rglob("*.json"):
        assert "N0001AA" not in f.read_text()


def test_recent_skips_existing(tmp_path):
    a = NarouAdapter(client(FakeApi()))
    conf = {"daily_kinds": ["d", "w", "m", "q"]}
    today = dt.date(2026, 12, 1)  # 火曜日かつ1日
    t = run.recent_targets(a, conf, today, root=tmp_path)
    assert ("d", today) in t and ("w", today) in t and ("m", today) in t and ("q", today) in t
    run.collect(a, [("d", today)], root=tmp_path, log=lambda *_: None)
    assert ("d", today) not in run.recent_targets(a, conf, today, root=tmp_path)


def test_kw_threshold():
    from ingest.base import RankEntry, Work
    es = [RankEntry("x", f"a{i}", i, 0) for i in range(4)]
    ws = {f"a{i}": Work("x", f"a{i}", "g", "g", keywords=["多"] + (["少"] if i < 2 else [])) for i in range(4)}
    r = aggregate_period("2020-01-01", es, ws)
    assert r["kw"] == {"多": 4}
