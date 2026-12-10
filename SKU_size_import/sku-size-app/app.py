"""SKU 单PCS长宽高录入工具（Streamlit，移动端优先）

启动：
    pip install -r requirements.txt
    streamlit run app.py

本地存储：
    data/skus.json            SKU 清单（首次用 skus.csv 播种，上传后追加去重）
    data/sku_dimensions.json  单PCS长宽高
换数据库只改 storage.py。
"""

from __future__ import annotations

import csv
import html
import io

import streamlit as st

import sku_import
import storage

UNITS = {"cm": 1.0, "mm": 0.1, "inch": 2.54}

st.set_page_config(
    page_title="SKU 单PCS尺寸录入",
    page_icon="📦",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# ---------- 移动端适配 ----------
st.markdown(
    """
    <style>
      .block-container { padding-top: 1rem; padding-bottom: 3rem; max-width: 760px; }
      .stTextInput input, .stNumberInput input { font-size: 17px; }
      div[data-testid="stButton"] > button { min-height: 44px; font-size: 16px; }
      h1 { font-size: 1.55rem !important; }
      h2 { font-size: 1.3rem !important; }
      h3 { font-size: 1.15rem !important; }

      .listbox {
        max-height: 320px; overflow-y: auto; background: #fff;
        border: 1px solid #E3E6EA; border-radius: 12px;
      }
      .listrow {
        padding: 10px 14px; font-size: 15px; color: #25303B;
        border-bottom: 1px solid #F2F4F6; letter-spacing: .02em;
      }
      .listrow:last-child { border-bottom: none; }

      .card {
        background: #fff; border: 1px solid #E3E6EA; border-radius: 12px;
        padding: 12px 14px; margin-bottom: 10px;
      }
      .card .sku { font-weight: 600; font-size: 16px; color: #1F2937; }
      .card .dim { font-size: 15px; color: #334155; margin-top: 6px; }
      .card .meta { font-size: 12px; color: #8A94A6; margin-top: 4px; }

      @media (max-width: 640px) {
        .block-container { padding-left: .8rem; padding-right: .8rem; }
      }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False, max_entries=8)
def parse_upload(data: bytes, suffix: str, skip_header: bool) -> list[str]:
    return sku_import.parse_sku_file(data, suffix, skip_header)


def volume_cm3(rec: dict) -> float:
    factor = UNITS.get(rec.get("unit", "cm"), 1.0)
    return round(
        float(rec["length"]) * factor * float(rec["width"]) * factor * float(rec["height"]) * factor, 2
    )


def render_list(items: list[str]) -> None:
    rows = "".join(f'<div class="listrow">{html.escape(s)}</div>' for s in items)
    st.markdown(f'<div class="listbox">{rows}</div>', unsafe_allow_html=True)


def render_cards(items: list[str], records: dict) -> None:
    blocks = []
    for s in items:
        rec = records[s]
        blocks.append(
            f'<div class="card">'
            f'<div class="sku">{html.escape(s)}</div>'
            f'<div class="dim">{rec["length"]:g} × {rec["width"]:g} × {rec["height"]:g} {rec["unit"]}</div>'
            f'<div class="meta">体积 {volume_cm3(rec):,.2f} cm³ · {html.escape(rec.get("updated_at", "-"))}</div>'
            f"</div>"
        )
    st.markdown("".join(blocks), unsafe_allow_html=True)


# ---------- 弹窗：填写单PCS尺寸 ----------
@st.dialog("填写单PCS尺寸")
def dimension_dialog(sku: str, record: dict | None = None):
    st.markdown(f"**SKU：{sku}**")
    unit_keys = list(UNITS)
    default_unit = record.get("unit") if record and record.get("unit") in UNITS else "cm"

    unit = st.selectbox("单位", unit_keys, index=unit_keys.index(default_unit))
    length = st.number_input(
        "长 L", min_value=0.0, value=float(record["length"]) if record else 0.0,
        step=0.1, format="%.2f",
    )
    width = st.number_input(
        "宽 W", min_value=0.0, value=float(record["width"]) if record else 0.0,
        step=0.1, format="%.2f",
    )
    height = st.number_input(
        "高 H", min_value=0.0, value=float(record["height"]) if record else 0.0,
        step=0.1, format="%.2f",
    )

    if min(length, width, height) > 0:
        v = (length * UNITS[unit]) * (width * UNITS[unit]) * (height * UNITS[unit])
        st.caption(f"单PCS体积：{v:,.2f} cm³")

    if st.button("保存", type="primary", width="stretch"):
        if min(length, width, height) <= 0:
            st.error("长、宽、高都需要大于 0")
        else:
            storage.upsert(sku, length, width, height, unit)
            st.session_state["flash"] = f"已保存：{sku}"
            st.rerun()


# ---------- 数据 ----------
skus = storage.load_skus()

records = storage.get_all()
filled_skus = [s for s in skus if s in records]
pending_skus = [s for s in skus if s not in records]

st.title("📦 SKU 单PCS尺寸录入")
if msg := st.session_state.pop("flash", None):
    st.success(msg)

if skus:
    st.progress(len(filled_skus) / len(skus), text=f"已完成 {len(filled_skus)} / {len(skus)}")
else:
    st.info("还没有 SKU，先在下面上传 SKU 清单。")

# ---------- 上传 SKU 清单 ----------
with st.expander(f"📥 上传 SKU 清单（当前共 {len(skus)} 个）", expanded=not skus):
    st.caption("支持 .xlsx / .xls / .csv，只读取 A 列，第一行按数据读取；已存在的 SKU 会自动跳过。")
    upload = st.file_uploader(
        "选择文件",
        type=["xlsx", "xls", "csv"],
        key=f"sku_upload_{st.session_state.get('upload_round', 0)}",
        label_visibility="collapsed",
    )
    skip_header = st.checkbox("首行是表头，跳过首行", value=False)

    if upload is not None:
        try:
            items = parse_upload(upload.getvalue(), sku_import.guess_suffix(upload.name), skip_header)
            existing = {s.upper() for s in skus}
            new_items = [x for x in items if x.upper() not in existing]
            st.info(
                f"文件内共 {len(items)} 个 SKU：新增 {len(new_items)} 个，"
                f"已存在跳过 {len(items) - len(new_items)} 个"
            )
            if new_items:
                st.caption("新增示例：" + "、".join(new_items[:5]) + ("…" if len(new_items) > 5 else ""))
            if st.button("确认导入", type="primary", width="stretch", disabled=not new_items):
                added, skipped = storage.merge_skus(items)
                st.session_state["upload_round"] = st.session_state.get("upload_round", 0) + 1
                st.session_state["flash"] = f"导入完成：新增 {len(added)} 个，跳过已存在 {skipped} 个"
                st.rerun()
        except Exception as exc:  # 文件损坏、列格式异常等
            st.error(f"读取失败：{exc}")

tab_pending, tab_done = st.tabs(
    [f"待填写 ({len(pending_skus)})", f"已填写完成 ({len(filled_skus)})"]
)

# ============ 待填写 ============
with tab_pending:
    with st.form("search_form", border=False):
        typed = st.text_input(
            "搜索 SKU",
            placeholder="输入或粘贴 SKU，例如 RCK06WS-POT",
            key="search_input",
        )
        col_search, col_clear = st.columns([2, 1])
        if col_search.form_submit_button("搜索", type="primary", width="stretch"):
            st.session_state["query"] = typed.strip()
        if col_clear.form_submit_button("清除", width="stretch"):
            st.session_state["query"] = ""

    query = st.session_state.get("query", "")
    target = None
    if query:
        q = query.upper()
        exact = [s for s in skus if s.upper() == q]
        if exact:
            target = exact[0]
        else:
            matches = [s for s in skus if q in s.upper()]
            if len(matches) == 1:
                target = matches[0]
            elif len(matches) > 1:
                target = st.selectbox(f"匹配到 {len(matches)} 个 SKU，请选择", matches)
            else:
                st.warning("没有找到这个 SKU，请检查拼写")
    else:
        st.caption("输入 SKU 后即可填写单PCS长宽高")

    if target:
        rec = records.get(target)
        with st.container(border=True):
            st.markdown(f"#### {target}")
            if rec:
                st.markdown(
                    f"**{rec['length']:g} × {rec['width']:g} × {rec['height']:g} {rec['unit']}**"
                    f"　｜　体积 {volume_cm3(rec):,.2f} cm³"
                )
                st.caption(f"已填写过（更新于 {rec.get('updated_at', '-')}），可在「已填写完成」页修改")
            else:
                st.caption("尚未填写单PCS尺寸")
                if st.button("填写单PCS尺寸", type="primary", width="stretch", key=f"open_{target}"):
                    dimension_dialog(target)

    st.divider()
    st.subheader("待填写 SKU")
    if not skus:
        st.info("还没有 SKU，请先在上方上传 SKU 清单。")
    elif pending_skus:
        render_list(pending_skus)
        st.caption(f"共 {len(pending_skus)} 个 SKU 待填写")
    else:
        st.success("全部 SKU 都已填写完成 🎉")

# ============ 已填写完成 ============
with tab_done:
    if not filled_skus:
        st.info("还没有已填写的 SKU。")
    else:
        with st.form("filter_form", border=False):
            typed_kw = st.text_input("在已填写记录中搜索", placeholder="输入 SKU 关键字", key="filter_input")
            if st.form_submit_button("筛选", width="stretch"):
                st.session_state["kw"] = typed_kw.strip().upper()

        kw = st.session_state.get("kw", "")
        view = [s for s in filled_skus if kw in s.upper()] if kw else filled_skus

        st.caption(f"共 {len(view)} 条")
        render_cards(view, records)

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["SKU", "长", "宽", "高", "单位", "体积(cm³)", "更新时间"])
        for s in filled_skus:
            rec = records[s]
            writer.writerow(
                [s, rec["length"], rec["width"], rec["height"], rec["unit"], volume_cm3(rec), rec.get("updated_at", "")]
            )
        st.download_button(
            "导出 CSV",
            data=buf.getvalue().encode("utf-8-sig"),
            file_name="SKU单PCS尺寸.csv",
            mime="text/csv",
            width="stretch",
        )

        st.divider()
        st.subheader("修改 / 删除")
        edit_sku = st.selectbox("选择 SKU", filled_skus, key="edit_sku")
        rec = records[edit_sku]

        c1, c2 = st.columns(2)
        if c1.button("修改尺寸", width="stretch"):
            dimension_dialog(edit_sku, rec)
        if c2.button("删除记录", width="stretch"):
            st.session_state["confirm_delete"] = edit_sku

        if st.session_state.get("confirm_delete") == edit_sku:
            st.warning(f"确认删除 {edit_sku} 的尺寸？删除后它会回到「待填写」。")
            cc1, cc2 = st.columns(2)
            if cc1.button("确认删除", type="primary", width="stretch"):
                storage.delete(edit_sku)
                st.session_state.pop("confirm_delete", None)
                st.session_state["flash"] = f"已删除：{edit_sku}"
                st.rerun()
            if cc2.button("取消", width="stretch"):
                st.session_state.pop("confirm_delete", None)
                st.rerun()
