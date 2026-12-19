"""sites.json を読み、サイト名からアダプタを作る。"""
from __future__ import annotations

import importlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_sites() -> dict:
    data = json.loads((ROOT / "sites.json").read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def enabled_sites() -> dict:
    return {k: v for k, v in load_sites().items() if v.get("enabled")}


def make_adapter(site: str):
    conf = load_sites()[site]
    if not conf.get("enabled") or not conf.get("adapter"):
        raise SystemExit(f"{site} は有効になっていません（sites.json）")
    mod, cls = conf["adapter"].split(":")
    return getattr(importlib.import_module(mod), cls)()
