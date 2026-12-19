"""サイト共通のアダプタの型。

集計層（aggregate/）はサイト名を知らずに動く。サイトごとの差は、ここで決めた
共通の形（RankEntry と Work）に直してから渡す。
"""
from __future__ import annotations

import abc
import datetime as dt
from dataclasses import dataclass, field

# ランキングの種類。d=日間 w=週間 m=月間 q=四半期
KINDS = ("d", "w", "m", "q")


@dataclass(frozen=True)
class RankEntry:
    """ランキング1行。work_id はサイト内の作品ID（公開データには出さない）。"""

    site: str
    work_id: str
    rank: int
    pt: int


@dataclass
class Work:
    """作品情報をサイトに依らない項目にしたもの。"""

    site: str
    work_id: str
    big_genre: str  # 大ジャンルのラベル（例：「恋愛」）
    genre: str  # ジャンルのラベル（例：「恋愛〔異世界〕」）
    keywords: list[str] = field(default_factory=list)  # 正規化済み、必須キーワードを除いた自由キーワード
    flags: dict[str, bool] = field(default_factory=dict)  # tensei, tenni, r15, zankoku, bl, gl
    length: int | None = None  # 文字数
    kaiwaritu: int | None = None  # 会話率(%)
    first_up: str | None = None  # 初回掲載日 YYYY-MM-DD
    serial: bool | None = None  # 連載なら True、短編なら False
    ended: bool | None = None  # 完結済みなら True


class FetchError(RuntimeError):
    """再試行しても通信が失敗したとき（ネットワークやサーバーの不調）。"""


class SiteAdapter(abc.ABC):
    """サイトごとの取り込み処理が持つべきもの。"""

    #: sites.json のキーと同じ名前
    name: str

    @abc.abstractmethod
    def fetch_ranking(self, kind: str, date: dt.date) -> list[RankEntry] | None:
        """ランキング1回分を返す。その日付のランキングが提供されていなければ None。"""

    @abc.abstractmethod
    def fetch_works(self, work_ids: list[str]) -> dict[str, Work]:
        """作品IDから作品情報を引く。返らなかった作品は辞書に入らない。"""

    @abc.abstractmethod
    def period_dates(self, kind: str, start: dt.date, end: dt.date) -> list[dt.date]:
        """start〜end の間で、そのサイトがランキングを出している日付を古い順に返す。"""
