"""間隔をあけて1本ずつ取りに行く HTTP クライアント。"""
from __future__ import annotations

import gzip
import time
import urllib.error
import urllib.request

from .base import FetchError

USER_AGENT = "net-novel-trends/1.0 (non-commercial statistics; +https://github.com/ShitimituToru/net-novel-trends)"


class PoliteClient:
    """前のリクエストから min_interval 秒以上あけてから送る。並列には送らない。

    失敗したら retries 回まで、待ち時間を倍にしながら再試行する。
    """

    def __init__(self, min_interval: float = 1.2, retries: int = 3, backoff: float = 3.0, timeout: float = 60.0,
                 opener=None, sleep=time.sleep, clock=time.monotonic):
        self.min_interval = min_interval
        self.retries = retries
        self.backoff = backoff
        self.timeout = timeout
        self._open = opener or urllib.request.urlopen
        self._sleep = sleep
        self._clock = clock
        self._last = None
        self.count = 0

    def _wait_turn(self) -> None:
        if self._last is not None:
            rest = self.min_interval - (self._clock() - self._last)
            if rest > 0:
                self._sleep(rest)

    def get(self, url: str) -> bytes:
        """URL を取り、gzip なら展開した中身を返す。"""
        delay = self.backoff
        last_err: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait_turn()
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
            try:
                self.count += 1
                with self._open(req, timeout=self.timeout) as res:
                    body = res.read()
                self._last = self._clock()
                if body[:2] == b"\x1f\x8b":
                    body = gzip.decompress(body)
                return body
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                self._last = self._clock()
                last_err = e
                if attempt < self.retries:
                    self._sleep(delay)
                    delay *= 2
        raise FetchError(f"{self.retries}回再試行しても失敗しました: {last_err}")
