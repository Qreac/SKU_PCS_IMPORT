"""数据存储层（当前：本地 JSON 文件）。

后续换成真实数据库时，只改这个文件即可，保持下面几个函数的名字和参数不变：
    # SKU 清单
    load_skus() -> list[str]
    merge_skus(items) -> (added: list[str], skipped: int)
    # 单PCS尺寸
    get_all() -> dict[str, dict]
    get(sku) -> dict | None
    upsert(sku, length, width, height, unit) -> None
    delete(sku) -> None

例如改用 SQLite：
    import sqlite3
    conn = sqlite3.connect("data/sku.db")
    conn.execute("CREATE TABLE IF NOT EXISTS sku(sku TEXT PRIMARY KEY)")
    conn.execute("CREATE TABLE IF NOT EXISTS dims(sku TEXT PRIMARY KEY, length REAL, width REAL, height REAL, unit TEXT, updated_at TEXT)")
    ...
app.py 不需要任何改动。
"""

from __future__ import annotations

import csv
import json
import os
import threading
from datetime import datetime
from pathlib import Path

DATA_FILE = Path(__file__).parent / "data" / "sku_dimensions.json"
SKU_STORE = Path(__file__).parent / "data" / "skus.json"
SKU_SEED = Path(__file__).parent / "skus.csv"
_LOCK = threading.Lock()


def _ensure_file() -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not DATA_FILE.exists():
        DATA_FILE.write_text("{}", encoding="utf-8")


def _read() -> dict:
    _ensure_file()
    try:
        raw = DATA_FILE.read_text(encoding="utf-8").strip()
        data = json.loads(raw) if raw else {}
    except (json.JSONDecodeError, OSError):
        data = {}
    return data if isinstance(data, dict) else {}


def _write(data: dict) -> None:
    """原子写入，避免手机端同时保存时把文件写坏。"""
    _ensure_file()
    tmp = DATA_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, DATA_FILE)


def get_all() -> dict:
    with _LOCK:
        return _read()


def get(sku: str):
    return get_all().get(sku.strip())


def upsert(sku: str, length: float, width: float, height: float, unit: str) -> dict:
    sku = sku.strip()
    with _LOCK:
        data = _read()
        data[sku] = {
            "length": round(float(length), 2),
            "width": round(float(width), 2),
            "height": round(float(height), 2),
            "unit": unit,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        _write(data)
        return data[sku]


def delete(sku: str) -> None:
    sku = sku.strip()
    with _LOCK:
        data = _read()
        if sku in data:
            data.pop(sku)
            _write(data)


# ---------------- SKU 清单 ----------------
def _read_sku_list() -> list[str]:
    """读取 SKU 清单；首次运行时用 skus.csv 播种。"""
    SKU_STORE.parent.mkdir(parents=True, exist_ok=True)
    if SKU_STORE.exists():
        try:
            raw = json.loads(SKU_STORE.read_text(encoding="utf-8") or "[]")
            if isinstance(raw, list):
                return [str(x).strip() for x in raw if str(x).strip()]
        except (json.JSONDecodeError, OSError):
            pass

    seed: list[str] = []
    if SKU_SEED.exists():
        with SKU_SEED.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                value = (row.get("sku") or "").strip()
                if value:
                    seed.append(value)
    _write_sku_list(seed)
    return seed


def _write_sku_list(items: list[str]) -> None:
    SKU_STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = SKU_STORE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, SKU_STORE)


def load_skus() -> list[str]:
    with _LOCK:
        return _read_sku_list()


def merge_skus(items: list[str]) -> tuple[list[str], int]:
    """把新 SKU 并入清单，已存在的（忽略大小写）跳过。

    返回 (本次新增的 SKU 列表, 跳过的数量)。
    """
    with _LOCK:
        current = _read_sku_list()
        seen = {s.upper() for s in current}
        added: list[str] = []
        skipped = 0
        for raw in items:
            value = str(raw).strip()
            if not value:
                continue
            key = value.upper()
            if key in seen:
                skipped += 1
                continue
            seen.add(key)
            added.append(value)
        if added:
            _write_sku_list(current + added)
        return added, skipped

