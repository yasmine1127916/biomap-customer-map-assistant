import pandas as pd
import streamlit as st

from biomap_cleaner import (
    apply_institution_scores,
    available_name_columns,
    clean_customer_names,
    load_standard_names,
    make_map_html,
    output_columns,
    to_csv_bytes,
    to_xlsx_bytes,
)


st.set_page_config(page_title="BioMap", page_icon="BM", layout="wide")

st.title("BioMap 智能客户地图制作助手")
st.caption("上传客户名单，智能归并机构名称，人工校对后导出清洗结果，并生成演示地图。")


@st.cache_data
def read_uploaded_file(uploaded_file):
    if uploaded_file.name.lower().endswith(".csv"):
        return pd.read_csv(uploaded_file)
    if uploaded_file.name.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(uploaded_file)
    raise ValueError("仅支持 CSV 或 Excel 文件。")


@st.cache_data
def read_sample_data():
    return pd.read_csv("data/raw_customers.csv")


@st.cache_data
def read_standards():
    return load_standard_names("data/standard_names.csv")


with st.sidebar:
    st.header("清洗设置")
    threshold = st.slider("可疑匹配阈值", min_value=60, max_value=98, value=85, step=1)
    use_sample = st.toggle("使用内置演示数据", value=True)
    st.divider()
    st.write("标准名词典")
    standards_df = st.data_editor(
        read_standards(),
        num_rows="dynamic",
        use_container_width=True,
        key="standards_editor",
    )

uploaded = st.file_uploader("上传 CSV 或 Excel 文件", type=["csv", "xlsx", "xls"])

try:
    if uploaded is not None:
        raw_df = read_uploaded_file(uploaded)
    elif use_sample:
        raw_df = read_sample_data()
    else:
        raw_df = pd.DataFrame()
except Exception as exc:
    st.error(f"文件读取失败：{exc}")
    raw_df = pd.DataFrame()

if raw_df.empty:
    st.info("请上传客户名单，或在侧边栏启用内置演示数据。")
    st.stop()

if len(raw_df) > 5000:
    st.error("当前 MVP 限制最多处理 5000 行。请拆分文件后重试。")
    st.stop()

name_options = available_name_columns(raw_df.columns)
name_column = st.selectbox("选择原始机构名称列", options=name_options)

preview_tab, clean_tab, map_tab = st.tabs(["数据预览", "清洗校对", "地图导出"])

with preview_tab:
    st.dataframe(raw_df.head(50), use_container_width=True)
    st.caption(f"共 {len(raw_df)} 行，{len(raw_df.columns)} 列。")

with clean_tab:
    if st.button("开始智能清洗", type="primary"):
        cleaned_df = clean_customer_names(raw_df, name_column, standards_df, threshold)
        st.session_state["cleaned_df"] = cleaned_df

    if "cleaned_df" not in st.session_state:
        st.info("点击“开始智能清洗”后进入校对。")
    else:
        cleaned_df = st.session_state["cleaned_df"].copy()
        suspicious = int(cleaned_df["needs_review"].sum())
        c1, c2, c3 = st.columns(3)
        c1.metric("总记录数", len(cleaned_df))
        c2.metric("可疑匹配", suspicious)
        c3.metric("自动通过", len(cleaned_df) - suspicious)

        standard_names = sorted(set(standards_df["standard_name"].dropna().astype(str)))
        edited_rows = []
        for idx, row in cleaned_df.iterrows():
            container = st.container(border=True)
            with container:
                cols = st.columns([2.1, 2.0, 0.9, 1.0, 2.0])
                cols[0].markdown(f"**原始名称**  \n{row['original_name']}")
                cols[1].markdown(f"**建议标准名**  \n{row['suggested_cleaned_name']}")
                score_text = f"{int(row['similarity_score'])}"
                if row["needs_review"]:
                    cols[2].error(score_text)
                else:
                    cols[2].success(score_text)
                cols[3].metric("优先级", row.get("priority_level", "C"), int(row.get("institution_score", 0)))
                mode = cols[4].selectbox(
                    "处理方式",
                    ["接受建议", "选择标准名", "手动输入"],
                    key=f"mode_{idx}",
                    label_visibility="collapsed",
                )

                if mode == "接受建议":
                    final_name = row["suggested_cleaned_name"]
                elif mode == "选择标准名":
                    default_index = standard_names.index(row["suggested_cleaned_name"]) if row["suggested_cleaned_name"] in standard_names else 0
                    final_name = st.selectbox("选择标准名", standard_names, index=default_index, key=f"pick_{idx}")
                else:
                    final_name = st.text_input("输入新标准名", value=row["suggested_cleaned_name"], key=f"manual_{idx}")

                was_manual = final_name != row["suggested_cleaned_name"]
                updated = row.to_dict()
                updated["cleaned_name"] = final_name
                updated["was_manual_corrected"] = bool(was_manual)
                edited_rows.append(updated)

        reviewed_df = apply_institution_scores(pd.DataFrame(edited_rows), standards_df)
        st.session_state["reviewed_df"] = reviewed_df
        export_df = output_columns(reviewed_df)

        level_counts = reviewed_df["priority_level"].value_counts().to_dict()
        st.subheader("机构评分概览")
        score_a, score_b, score_c = st.columns(3)
        score_a.metric("A 级优先客户", level_counts.get("A", 0))
        score_b.metric("B 级跟进客户", level_counts.get("B", 0))
        score_c.metric("C 级待确认客户", level_counts.get("C", 0))
        st.dataframe(
            reviewed_df[
                [
                    "original_name",
                    "cleaned_name",
                    "similarity_score",
                    "institution_score",
                    "priority_level",
                    "score_reason",
                ]
            ],
            use_container_width=True,
        )

        st.subheader("导出清洗结果")
        col_a, col_b = st.columns(2)
        col_a.download_button(
            "下载 CSV",
            data=to_csv_bytes(export_df),
            file_name="cleaned_customers.csv",
            mime="text/csv",
        )
        col_b.download_button(
            "下载 Excel",
            data=to_xlsx_bytes(export_df),
            file_name="cleaned_customers.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

with map_tab:
    map_source = st.session_state.get("reviewed_df")
    if map_source is None:
        map_source = st.session_state.get("cleaned_df")
    if map_source is None:
        st.info("请先完成清洗，再生成地图。")
    else:
        lat_col = st.selectbox("纬度列", options=list(map_source.columns), index=list(map_source.columns).index("latitude") if "latitude" in map_source.columns else 0)
        lon_col = st.selectbox("经度列", options=list(map_source.columns), index=list(map_source.columns).index("longitude") if "longitude" in map_source.columns else 0)
        if st.button("生成地图 HTML"):
            try:
                map_html = make_map_html(map_source, "original_name", "cleaned_name", lat_col, lon_col)
                st.components.v1.html(map_html, height=520)
                st.download_button(
                    "下载地图 HTML",
                    data=map_html.encode("utf-8"),
                    file_name="biomap_customer_map.html",
                    mime="text/html",
                )
            except Exception as exc:
                st.error(f"地图生成失败：{exc}")
