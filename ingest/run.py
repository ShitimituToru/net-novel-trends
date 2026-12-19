"""取り込みから期間ごとの集計までを行う入口。

  python -m ingest.run --site narou --year 2015 --kinds m,w   # 履歴（年ごと）
  python -m ingest.run --site narou --recent                  # 毎日の更新

取得した生データ（ランキングと作品情報）はメモリ上だけで使い、ファイルには書かない。
書き出すのは data/<site>/periods/<kind>/<year>.json の集計値（件数）だけ。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from aggregate.period import aggregate_period

from .registry import ROOT, load_sites, make_adapter

JST = dt.timezone(dt.timedelta(hours=9))


def period_file(site: str, kind: str, year: int, root: Path = ROOT) -> Path:
    return root / "data" / site / "periods" / kind / f"{year}.json"


def load_periods(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save_periods(path: Path, site: str, kind: str, year: int, periods: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"site": site, "kind": kind, "year": year, "periods": [periods[k] for k in sorted(periods)]}
    path.write_text(json.dumps(body, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def existing_dates(site: str, kind: str, year: int, root: Path = ROOT) -> dict:
    data = load_periods(period_file(site, kind, year, root))
    return {p["date"]: p for p in data.get("periods", [])}


def collect(adapter, targets: list[tuple[str, dt.date]], root: Path = ROOT, log=print) -> int:
    """targets の各ランキングを取り、作品情報をまとめて引き、集計して保存する。保存した回数を返す。"""
    rankings = {}
    for kind, date in targets:
        entries = adapter.fetch_ranking(kind, date)
        if entries is None:
            log(f"  {date} {kind}: ランキングなし（未提供）")
            continue
        rankings[(kind, date)] = entries
        log(f"  {date} {kind}: {len(entries)}件")
    if not rankings:
        return 0

    ids = sorted({e.work_id for es in rankings.values() for e in es})
    log(f"作品情報を取得: {len(ids)}作品")
    works = adapter.fetch_works(ids)
    log(f"  返ってきた作品: {len(works)} / {len(ids)}")

    by_file: dict[tuple[str, int], dict] = {}
    for (kind, date), entries in rankings.items():
        key = (kind, date.year)
        if key not in by_file:
            by_file[key] = existing_dates(adapter.name, kind, date.year, root)
        by_file[key][date.isoformat()] = aggregate_period(date.isoformat(), entries, works)
    for (kind, year), periods in by_file.items():
        save_periods(period_file(adapter.name, kind, year, root), adapter.name, kind, year, periods)
    return len(rankings)


def backfill_targets(adapter, conf: dict, year: int, kinds: list[str], today: dt.date, root: Path = ROOT,
                     force: bool = False):
    start = max(dt.date(year, 1, 1), dt.date.fromisoformat(conf["start"]))
    end = min(dt.date(year, 12, 31), today)
    targets = []
    for kind in kinds:
        have = {} if force else existing_dates(adapter.name, kind, year, root)
        for d in adapter.period_dates(kind, start, end):
            if d.isoformat() not in have:
                targets.append((kind, d))
    return targets


def recent_targets(adapter, conf: dict, today: dt.date, root: Path = ROOT):
    """直近で、まだ集計にない回を探す（取りこぼしがあれば次の日に埋まる）。"""
    lookback = {"d": 3, "w": 15, "m": 40, "q": 40}
    targets = []
    for kind in conf.get("daily_kinds", []):
        start = today - dt.timedelta(days=lookback[kind])
        for d in adapter.period_dates(kind, start, today):
            if d.isoformat() not in existing_dates(adapter.name, kind, d.year, root):
                targets.append((kind, d))
    return targets


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--year", type=int)
    ap.add_argument("--kinds")
    ap.add_argument("--recent", action="store_true")
    ap.add_argument("--force", action="store_true", help="集計済みの回も取り直す")
    args = ap.parse_args(argv)

    conf = load_sites()[args.site]
    adapter = make_adapter(args.site)
    today = dt.datetime.now(JST).date()

    if args.recent:
        targets = recent_targets(adapter, conf, today)
    elif args.year:
        kinds = args.kinds.split(",") if args.kinds else conf.get("backfill_kinds", ["m", "w"])
        targets = backfill_targets(adapter, conf, args.year, kinds, today, force=args.force)
    else:
        ap.error("--year か --recent を指定してください")

    print(f"{args.site}: 取得する回 {len(targets)}")
    saved = collect(adapter, targets)
    print(f"保存した回: {saved} / リクエスト数: {getattr(adapter.client, 'count', '?')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
