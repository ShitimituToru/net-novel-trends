"""なろうデベロッパーの API から取る取り込み処理。

- ランキング: https://api.syosetu.com/rank/rankget/
- 作品情報:   https://api.syosetu.com/novelapi/api/
R18 の作品は対象外（一般向けの API だけを使う）。
"""
from __future__ import annotations

import datetime as dt
import json
import unicodedata

from .base import RankEntry, SiteAdapter, Work
from .http import PoliteClient

RANK_URL = "https://api.syosetu.com/rank/rankget/?rtype={rtype}&out=json&gzip=5"
NOVEL_URL = "https://api.syosetu.com/novelapi/api/?ncode={ncodes}&of={of}&lim=500&out=json&gzip=5"
# 必要な項目だけを取る
NOVEL_OF = "n-bg-g-k-gf-nt-e-l-ka-its-iti-ir-ibl-igl-izk"
BATCH = 100
START = dt.date(2013, 5, 1)

BIG_GENRES = {0: "未選択", 1: "恋愛", 2: "ファンタジー", 3: "文芸", 4: "SF", 98: "ノンジャンル", 99: "その他"}
GENRES = {
    0: "未選択",
    101: "恋愛〔異世界〕", 102: "恋愛〔現実世界〕",
    201: "ハイファンタジー", 202: "ローファンタジー",
    301: "純文学", 302: "ヒューマンドラマ", 303: "歴史", 304: "推理", 305: "ホラー", 306: "アクション", 307: "コメディー",
    401: "VRゲーム", 402: "宇宙", 403: "空想科学", 404: "パニック",
    9801: "ノンジャンル",
    9901: "童話", 9902: "詩", 9903: "エッセイ", 9904: "リプレイ", 9999: "その他",
}
# 必須キーワード（自由キーワードの集計からは外し、フラグとして別に数える）
REQUIRED_KEYWORDS = {"R15", "残酷な描写あり", "ボーイズラブ", "ガールズラブ", "異世界転生", "異世界転移"}


def normalize_keywords(raw: str | None) -> list[str]:
    """NFKC で正規化し、空白で分け、必須キーワードと重複を除く。"""
    if not raw:
        return []
    seen: list[str] = []
    for kw in unicodedata.normalize("NFKC", raw).split():
        kw = kw.strip()
        if kw and kw not in REQUIRED_KEYWORDS and kw not in seen:
            seen.append(kw)
    return seen


def _flag(v) -> bool:
    try:
        return int(v) > 0
    except (TypeError, ValueError):
        return False


class NarouAdapter(SiteAdapter):
    name = "narou"

    def __init__(self, client: PoliteClient | None = None):
        self.client = client or PoliteClient()

    # ---- ランキング ----
    def fetch_ranking(self, kind: str, date: dt.date) -> list[RankEntry] | None:
        rtype = f"{date:%Y%m%d}-{kind}"
        body = self.client.get(RANK_URL.format(rtype=rtype))
        try:
            data = json.loads(body)
        except ValueError:
            # 「DATE ERROR」などの文字列が返るのは、その日付のランキングがないとき
            return None
        if not isinstance(data, list) or not data:
            return None
        out = []
        for row in data:
            try:
                out.append(RankEntry(self.name, str(row["ncode"]).upper(), int(row["rank"]), int(row.get("pt") or 0)))
            except (KeyError, TypeError, ValueError):
                continue
        return out or None

    # ---- 作品情報 ----
    def fetch_works(self, work_ids: list[str]) -> dict[str, Work]:
        ids = sorted({w.upper() for w in work_ids})
        works: dict[str, Work] = {}
        for i in range(0, len(ids), BATCH):
            chunk = ids[i:i + BATCH]
            url = NOVEL_URL.format(ncodes="-".join(c.lower() for c in chunk), of=NOVEL_OF)
            assert len(url) < 4000, "URL が長すぎます"
            data = json.loads(self.client.get(url))
            for row in data[1:] if isinstance(data, list) else []:
                w = self._to_work(row)
                if w:
                    works[w.work_id] = w
        return works

    def _to_work(self, row: dict) -> Work | None:
        if not isinstance(row, dict) or "ncode" not in row:
            return None
        bg = int(row.get("biggenre") or 0)
        g = int(row.get("genre") or 0)
        nt = row.get("noveltype")
        end = row.get("end")
        first_up = row.get("general_firstup")
        return Work(
            site=self.name,
            work_id=str(row["ncode"]).upper(),
            big_genre=BIG_GENRES.get(bg, f"不明({bg})"),
            genre=GENRES.get(g, f"不明({g})"),
            keywords=normalize_keywords(row.get("keyword")),
            flags={
                "tensei": _flag(row.get("istensei")),
                "tenni": _flag(row.get("istenni")),
                "r15": _flag(row.get("isr15")),
                "zankoku": _flag(row.get("iszankoku")),
                "bl": _flag(row.get("isbl")),
                "gl": _flag(row.get("isgl")),
            },
            length=row.get("length"),
            kaiwaritu=row.get("kaiwaritu"),
            first_up=str(first_up)[:10] if first_up else None,
            serial=(int(nt) == 1) if nt is not None else None,
            # end: 0=短編 or 完結済の連載, 1=連載中
            ended=(int(end) == 0) if end is not None else None,
        )

    # ---- 日付 ----
    def period_dates(self, kind: str, start: dt.date, end: dt.date) -> list[dt.date]:
        start = max(start, START)
        days = []
        d = start
        if kind in ("m", "q"):
            d = start if start.day == 1 else (start.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
            while d <= end:
                days.append(d)
                d = (d + dt.timedelta(days=32)).replace(day=1)
        elif kind == "w":
            d = start + dt.timedelta(days=(1 - start.weekday()) % 7)  # 火曜日
            while d <= end:
                days.append(d)
                d += dt.timedelta(days=7)
        elif kind == "d":
            while d <= end:
                days.append(d)
                d += dt.timedelta(days=1)
        else:
            raise ValueError(kind)
        return days
