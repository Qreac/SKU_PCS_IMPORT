"""从上传的 Excel / CSV 中读取 SKU 清单（只读 A 列，第一行按数据读取）。"""

from __future__ import annotations

import csv
import io
from pathlib import Path


def _normalize(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, float):
        # Excel 里纯数字 SKU 会被读成 123.0
        return str(int(value)) if value.is_integer() else str(value)
    if isinstance(value, int):
        return str(value)
    return str(value).strip().replace("\u3000", " ").strip()


def _from_xlsx(data: bytes) -> list[str]:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        ws = wb.worksheets[0]
        out = []
        for row in ws.iter_rows(min_col=1, max_col=1, values_only=True):
            out.append(_normalize(row[0] if row else None))
        return out
    finally:
        wb.close()


def _from_xls(data: bytes) -> list[str]:
    import xlrd  # 只有老 .xls 才需要

    book = xlrd.open_workbook(file_contents=data)
    sheet = book.sheet_by_index(0)
    return [_normalize(sheet.cell_value(r, 0)) for r in range(sheet.nrows)]


def _from_csv(data: bytes) -> list[str]:
    for encoding in ("utf-8-sig", "gbk", "utf-8"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("CSV 编码无法识别，请另存为 UTF-8")

    out = []
    for row in csv.reader(io.StringIO(text)):
        out.append(_normalize(row[0] if row else None))
    return out


def parse_sku_file(data: bytes, suffix: str, skip_header: bool = False) -> list[str]:
    """解析文件，返回去重后的 SKU 列表（顺序按文件出现顺序）。

    suffix: ".xlsx" / ".xlsm" / ".xls" / ".csv"
    skip_header: 第一行是否按表头跳过（默认 False，按数据读取）
    """
    suffix = (suffix or "").lower()
    if suffix in (".xlsx", ".xlsm"):
        values = _from_xlsx(data)
    elif suffix == ".xls":
        values = _from_xls(data)
    elif suffix == ".csv":
        values = _from_csv(data)
    else:
        raise ValueError(f"不支持的文件类型：{suffix or '未知'}，请上传 .xlsx / .xls / .csv")

    if skip_header and values:
        values = values[1:]

    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if not value:
            continue
        key = value.upper()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def guess_suffix(filename: str) -> str:
    return Path(filename or "").suffix.lower()
