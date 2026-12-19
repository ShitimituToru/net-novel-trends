"""ランキング1回分を、公開してよい集計値（件数）にする。

作品ID・題名などは出力に残さない。キーワードは、その回に MIN_KW_COUNT 作品以上が
持っていた語だけ件数を残す（1作品だけの語から作品が特定されないようにするため）。
"""
from __future__ import annotations

from collections import Counter

MIN_KW_COUNT = 3
FLAG_KEYS = ("tensei", "tenni", "r15", "zankoku", "bl", "gl")


def aggregate_period(date: str, entries, works: dict) -> dict:
    """entries: RankEntry の並び、works: work_id → Work。返り値は件数だけの辞書。"""
    ids = []
    for e in entries:
        if e.work_id not in ids:
            ids.append(e.work_id)
    found = [works[i] for i in ids if i in works]

    big = Counter(w.big_genre for w in found)
    genre = Counter(w.genre for w in found)
    flags = {k: sum(1 for w in found if w.flags.get(k)) for k in FLAG_KEYS}
    kw = Counter()
    for w in found:
        kw.update(set(w.keywords))
    kw = {k: c for k, c in kw.items() if c >= MIN_KW_COUNT}

    return {
        "date": date,
        "n": len(ids),
        "found": len(found),
        "big_genre": dict(sorted(big.items())),
        "genre": dict(sorted(genre.items())),
        "flags": flags,
        "kw": dict(sorted(kw.items(), key=lambda x: (-x[1], x[0]))),
    }
