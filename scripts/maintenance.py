"""Actions の中で使う保守用の処理（gh コマンドを使う）。

  python scripts/maintenance.py purge-caches --days 14
      作られてから14日を超えた actions/cache を消す。
  python scripts/maintenance.py guard --workflow daily.yml --limit 7
      失敗したときに呼ぶ。今回を含めて limit 回続けて失敗していたら、
      workflow を無効にし、README の「保守状況」を書き換えてコミットする。
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START = "<!-- maintenance:start -->"
END = "<!-- maintenance:end -->"


def gh(*args: str) -> str:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True).stdout


def repo() -> str:
    return os.environ["GITHUB_REPOSITORY"]


def purge_caches(days: int) -> None:
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    caches = json.loads(gh(f"repos/{repo()}/actions/caches?per_page=100")).get("actions_caches", [])
    old = [c for c in caches if dt.datetime.fromisoformat(c["created_at"].replace("Z", "+00:00")) < cutoff]
    for c in old:
        gh("-X", "DELETE", f"repos/{repo()}/actions/caches/{c['id']}")
    print(f"キャッシュ {len(caches)}件のうち {len(old)}件を削除")


def consecutive_failures(runs: list[dict], current_id: int) -> int:
    """新しい順の実行履歴から、今回（失敗）を含めて続けて失敗した回数を数える。"""
    n = 1
    for r in runs:
        if r["id"] == current_id or r.get("status") != "completed":
            continue
        if r.get("conclusion") in ("failure", "timed_out"):
            n += 1
        else:
            break
    return n


def set_status(readme: Path, text: str) -> None:
    body = readme.read_text(encoding="utf-8")
    new = re.sub(re.escape(START) + r".*?" + re.escape(END), f"{START}\n{text}\n{END}", body, flags=re.S)
    readme.write_text(new, encoding="utf-8")


def guard(workflow: str, limit: int) -> None:
    runs = json.loads(gh(f"repos/{repo()}/actions/workflows/{workflow}/runs?per_page=30"))["workflow_runs"]
    n = consecutive_failures(runs, int(os.environ.get("GITHUB_RUN_ID", 0)))
    print(f"続けて失敗した回数: {n}")
    if n < limit:
        return
    gh("-X", "PUT", f"repos/{repo()}/actions/workflows/{workflow}/disable")
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    set_status(ROOT / "README.md",
               f"**停止中**（{today}）：毎日の自動更新が{n}日続けて失敗したため、自動で止めました。"
               f"ダッシュボードの数値は最後に成功した日のままです。原因を直してから `{workflow}` を有効に戻します。")
    for cmd in (["git", "add", "README.md"],
                ["git", "commit", "-m", f"README: {workflow} を停止（{n}回連続失敗）"],
                ["git", "push"]):
        subprocess.run(cmd, cwd=ROOT, check=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("purge-caches")
    p.add_argument("--days", type=int, default=14)
    g = sub.add_parser("guard")
    g.add_argument("--workflow", required=True)
    g.add_argument("--limit", type=int, default=7)
    a = ap.parse_args()
    if a.cmd == "purge-caches":
        purge_caches(a.days)
    else:
        guard(a.workflow, a.limit)


if __name__ == "__main__":
    main()
