"""期間ごとの件数（data/<site>/periods/）から、ダッシュボード用の JSON を作る。

  python -m aggregate.build

出力（data/<site>/）:
  meta.json            期間の範囲、取得できない作品の割合
  genre_<kind>.json    大ジャンル・ジャンルの構成比の推移
  keywords_<kind>.json 自由キーワードの出現率（全期間の上位50語、直近12か月の急上昇語）
  flags_<kind>.json    異世界転生・転移と、必須キーワード（R15など）の割合
出力は割合と件数だけで、作品を特定できる値は入れない。
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from ingest.base import KINDS
from ingest.registry import ROOT, load_sites

TOP_N = 50
RISING_N = 20
RISING_MIN_RATE = 0.01
KIND_LABELS = {"d": "日間", "w": "週間", "m": "月間", "q": "四半期"}


def _r(x):
    return None if x is None else round(x, 4)


def load_kind(site_dir: Path, kind: str) -> list[dict]:
    periods = []
    for f in sorted((site_dir / "periods" / kind).glob("*.json")):
        periods.extend(json.loads(f.read_text(encoding="utf-8"))["periods"])
    return sorted(periods, key=lambda p: p["date"])


def rate_series(periods: list[dict], getter) -> list:
    return [_r(getter(p) / p["found"]) if p["found"] else None for p in periods]


def build_genre(periods):
    dates = [p["date"] for p in periods]
    out = {"dates": dates, "big_genre": {}, "genre": {}}
    for field in ("big_genre", "genre"):
        labels = sorted({k for p in periods for k in p[field]},
                        key=lambda k: -sum(p[field].get(k, 0) for p in periods))
        for lab in labels:
            out[field][lab] = rate_series(periods, lambda p, lab=lab, f=field: p[f].get(lab, 0))
    return out


def build_flags(periods):
    keys = ("tensei", "tenni", "r15", "zankoku", "bl", "gl")
    return {
        "dates": [p["date"] for p in periods],
        "labels": {"tensei": "異世界転生", "tenni": "異世界転移", "r15": "R15", "zankoku": "残酷な描写あり",
                   "bl": "ボーイズラブ", "gl": "ガールズラブ"},
        "flags": {k: rate_series(periods, lambda p, k=k: p["flags"].get(k, 0)) for k in keys},
    }


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def build_keywords(periods):
    dates = [p["date"] for p in periods]
    words = sorted({k for p in periods for k in p["kw"]})
    series = {w: [(p["kw"].get(w, 0) / p["found"]) if p["found"] else None for p in periods] for w in words}

    means = {w: _mean(s) or 0 for w, s in series.items()}
    top = sorted(words, key=lambda w: (-means[w], w))[:TOP_N]

    rising = []
    if dates:
        last = dt.date.fromisoformat(dates[-1])
        y1, y2 = last - dt.timedelta(days=365), last - dt.timedelta(days=730)
        recent_idx = [i for i, d in enumerate(dates) if dt.date.fromisoformat(d) > y1]
        prev_idx = [i for i, d in enumerate(dates) if y2 < dt.date.fromisoformat(d) <= y1]
        if recent_idx and prev_idx:
            for w in words:
                rc = _mean([series[w][i] for i in recent_idx]) or 0
                pv = _mean([series[w][i] for i in prev_idx]) or 0
                if rc >= RISING_MIN_RATE and rc > pv:
                    rising.append({"keyword": w, "recent": _r(rc), "prev": _r(pv), "diff": _r(rc - pv)})
            rising.sort(key=lambda x: (-x["diff"], x["keyword"]))
            rising = rising[:RISING_N]
            window = {"recent": [dates[recent_idx[0]], dates[recent_idx[-1]]],
                      "prev": [dates[prev_idx[0]], dates[prev_idx[-1]]]}
        else:
            window = None
    else:
        window = None

    keep = list(dict.fromkeys(top + [r["keyword"] for r in rising]))
    return {
        "dates": dates,
        "top": [{"keyword": w, "mean": _r(means[w])} for w in top],
        "rising": rising,
        "rising_window": window,
        "series": {w: [_r(x) for x in series[w]] for w in keep},
    }


def write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def build_site(site: str, conf: dict, data_root: Path) -> dict | None:
    site_dir = data_root / site
    meta = {"site": site, "label": conf.get("label", site), "source": conf.get("source_note", ""), "kinds": {}}
    for kind in KINDS:
        periods = load_kind(site_dir, kind)
        if not periods:
            continue
        write_json(site_dir / f"genre_{kind}.json", build_genre(periods))
        write_json(site_dir / f"flags_{kind}.json", build_flags(periods))
        write_json(site_dir / f"keywords_{kind}.json", build_keywords(periods))
        n = sum(p["n"] for p in periods)
        found = sum(p["found"] for p in periods)
        meta["kinds"][kind] = {
            "label": KIND_LABELS[kind],
            "periods": len(periods),
            "first": periods[0]["date"],
            "last": periods[-1]["date"],
            "works_total": n,
            "missing_rate": _r(1 - found / n) if n else None,
            "dates": [p["date"] for p in periods],
            "missing_by_period": [_r(1 - p["found"] / p["n"]) if p["n"] else None for p in periods],
        }
    if not meta["kinds"]:
        return None
    meta["latest"] = max(k["last"] for k in meta["kinds"].values())
    write_json(site_dir / "meta.json", meta)
    return {"site": site, "label": meta["label"], "kinds": list(meta["kinds"]), "latest": meta["latest"]}


def main(data_root: Path = ROOT / "data") -> int:
    index = []
    for site, conf in load_sites().items():
        if not conf.get("enabled"):
            continue
        entry = build_site(site, conf, data_root)
        if entry:
            index.append(entry)
            print(f"{site}: {', '.join(entry['kinds'])}（最新 {entry['latest']}）")
    write_json(data_root / "index.json", {"sites": index})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
