"""PostgreSQL 连接模板：把每个 SKU 的单PCS长宽高写入 "SKU单PCS规格" 表。

═══════════════════ 使用步骤 ═══════════════════
1. 填好下面 CONFIG 里的 6 个参数（也可以不改代码，用同名环境变量注入，见【方式二】）
2. 单独跑一次，验证能连上、表能建出来：
       python db_pg.py
   成功会打印建表结果、写入一条测试数据再删掉。
3. 接到页面上：把 app.py 里的
       import storage
   改成
       import db_pg as storage
   （db_pg 提供了和 storage.py 完全相同的 6 个函数，页面代码不用动）

═══════════════════ 说明 ═══════════════════
- 表名是中文，PostgreSQL 里必须用双引号包住：SELECT * FROM "SKU单PCS规格";
- psycopg 只支持 PostgreSQL 协议。如果连接报 "invalid response" / 协议错误，
  说明你连的其实是 MySQL 协议的 TiDB（默认端口 4000），要改用 pymysql，
  表名改用反引号 `SKU单PCS规格`，SQL 里 ON CONFLICT 换成 ON DUPLICATE KEY UPDATE。
- 云数据库一般强制 TLS：sslmode 用 "require"；若是 verify-ca/verify-full 需另配 sslrootcert。
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import datetime
from typing import Iterable

import psycopg
from psycopg import sql

# ═══════════════════════════════════════════════════════
#  ↓↓↓ 只改这一段：填你自己的连接信息 ↓↓↓
# ═══════════════════════════════════════════════════════
CONFIG = {
    "host": "",             # 例：gateway01.ap-southeast-1.prod.aws.tidbcloud.com
    "port": 5432,           # PostgreSQL 默认 5432；TiDB Cloud 常见 4000
    "dbname": "",           # 例：test（或你自己的库名）
    "user": "",             # 例：xxxxxxxx.root
    "password": "",         # 数据库密码
    "sslmode": "require",   # 云数据库一般 require；本地开发可改 disable
}
# ═══════════════════════════════════════════════════════

DIM_TABLE = "SKU单PCS规格"   # 尺寸表：sku / length / width / height / unit / updated_at
SKU_TABLE = "SKU清单"        # SKU 清单表：sku / seq / created_at

# 【方式二】不改代码，改用环境变量（Railway 上直接配 Variables 更安全）
_ENV_MAP = {
    "host": "PGHOST",
    "port": "PGPORT",
    "dbname": "PGDATABASE",
    "user": "PGUSER",
    "password": "PGPASSWORD",
    "sslmode": "PGSSLMODE",
}


def _settings() -> dict:
    conf = dict(CONFIG)
    for key, env in _ENV_MAP.items():
        value = os.getenv(env)
        if value:
            conf[key] = int(value) if key == "port" else value
    return conf


@contextmanager
def get_conn():
    """每次操作开一个连接，用完自动提交/关闭。"""
    conf = _settings()
    if not conf["host"] or not conf["user"]:
        raise RuntimeError("还没填数据库连接信息：请编辑 db_pg.py 顶部的 CONFIG，或设置 PGHOST / PGUSER 等环境变量")

    with psycopg.connect(connect_timeout=10, **conf) as conn:
        yield conn


def ensure_schema() -> None:
    """建表（幂等，已存在就跳过）。"""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            sql.SQL(
                """
                CREATE TABLE IF NOT EXISTS {} (
                    sku        TEXT PRIMARY KEY,
                    length     NUMERIC(10,2) NOT NULL,
                    width      NUMERIC(10,2) NOT NULL,
                    height     NUMERIC(10,2) NOT NULL,
                    unit       VARCHAR(8)   NOT NULL DEFAULT 'cm',
                    updated_at TIMESTAMPTZ  NOT NULL DEFAULT now()
                )
                """
            ).format(sql.Identifier(DIM_TABLE))
        )
        cur.execute(
            sql.SQL(
                """
                CREATE TABLE IF NOT EXISTS {} (
                    sku        TEXT PRIMARY KEY,
                    seq        BIGSERIAL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            ).format(sql.Identifier(SKU_TABLE))
        )


# ---------------- 尺寸：写入 / 读取 ----------------
def upsert(sku: str, length: float, width: float, height: float, unit: str = "cm") -> dict:
    """写入或更新一个 SKU 的长宽高（主键冲突就覆盖）。"""
    sku = str(sku).strip()
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            sql.SQL(
                """
                INSERT INTO {} (sku, length, width, height, unit, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (sku) DO UPDATE SET
                    length = EXCLUDED.length,
                    width  = EXCLUDED.width,
                    height = EXCLUDED.height,
                    unit   = EXCLUDED.unit,
                    updated_at = EXCLUDED.updated_at
                """
            ).format(sql.Identifier(DIM_TABLE)),
            (sku, round(float(length), 2), round(float(width), 2), round(float(height), 2),
             unit, datetime.now().astimezone()),
        )
    return {"length": float(length), "width": float(width), "height": float(height),
            "unit": unit, "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}


def get_all() -> dict:
    """读出全部尺寸，格式和 storage.py 一致：{sku: {length, width, height, unit, updated_at}}"""
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            sql.SQL("SELECT sku, length, width, height, unit, updated_at FROM {}").format(
                sql.Identifier(DIM_TABLE)
            )
        )
        rows = cur.fetchall()
    return {
        r[0]: {
            "length": float(r[1]),
            "width": float(r[2]),
            "height": float(r[3]),
            "unit": r[4],
            "updated_at": r[5].strftime("%Y-%m-%d %H:%M:%S"),
        }
        for r in rows
    }


def get(sku: str):
    sku = str(sku).strip()
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            sql.SQL(
                "SELECT sku, length, width, height, unit, updated_at FROM {} WHERE sku = %s"
            ).format(sql.Identifier(DIM_TABLE)),
            (sku,),
        )
        row = cur.fetchone()
    if not row:
        return None
    return {
        "length": float(row[1]),
        "width": float(row[2]),
        "height": float(row[3]),
        "unit": row[4],
        "updated_at": row[5].strftime("%Y-%m-%d %H:%M:%S"),
    }


def delete(sku: str) -> None:
    sku = str(sku).strip()
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            sql.SQL("DELETE FROM {} WHERE sku = %s").format(sql.Identifier(DIM_TABLE)), (sku,)
        )


# ---------------- SKU 清单 ----------------
def load_skus() -> list[str]:
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(sql.SQL("SELECT sku FROM {} ORDER BY seq").format(sql.Identifier(SKU_TABLE)))
        return [r[0] for r in cur.fetchall()]


def merge_skus(items: Iterable[str]) -> tuple[list[str], int]:
    """批量并入 SKU，已存在（忽略大小写）跳过。返回 (新增列表, 跳过数量)。"""
    added: list[str] = []
    skipped = 0
    with get_conn() as conn, conn.cursor() as cur:
        for raw in items:
            value = str(raw).strip()
            if not value:
                continue
            cur.execute(
                sql.SQL("INSERT INTO {} (sku) VALUES (%s) ON CONFLICT (sku) DO NOTHING RETURNING sku").format(
                    sql.Identifier(SKU_TABLE)
                ),
                (value.upper(),),
            )
            if cur.fetchone():
                added.append(value)
            else:
                skipped += 1
    return added, skipped


# ---------------- 自检 ----------------
def import_local_json() -> None:
    """把本地 data/*.json 里已有的 SKU 清单和尺寸一次性搬到数据库。"""
    import json
    from pathlib import Path

    base = Path(__file__).parent
    sku_file = base / "data" / "skus.json"
    dim_file = base / "data" / "sku_dimensions.json"

    if sku_file.exists():
        items = json.loads(sku_file.read_text(encoding="utf-8") or "[]")
        added, skipped = merge_skus(items)
        print(f"SKU 清单：新增 {len(added)}，跳过已存在 {skipped}")
    else:
        print("没找到 data/skus.json，跳过 SKU 清单迁移（页面首次上传时会自动入库）")

    if dim_file.exists():
        data = json.loads(dim_file.read_text(encoding="utf-8") or "{}")
        for sku, rec in data.items():
            upsert(sku, rec["length"], rec["width"], rec["height"], rec.get("unit", "cm"))
        print(f"单PCS尺寸：写入 {len(data)} 条")
    else:
        print("没找到 data/sku_dimensions.json，跳过尺寸迁移")


if __name__ == "__main__":
    import sys

    conf = _settings()
    print(f"连接 {conf['host']}:{conf['port']} / {conf['dbname']} ...")
    ensure_schema()
    print(f'建表完成："{DIM_TABLE}"')

    test_sku = "__SELF_TEST__"
    upsert(test_sku, 10, 5, 3, "cm")
    print("写入测试行：", get(test_sku))
    print("表内总行数：", len(get_all()))
    delete(test_sku)
    print("已删除测试行，连接与表结构正常 ✅")

    if "--from-local" in sys.argv:
        import_local_json()
