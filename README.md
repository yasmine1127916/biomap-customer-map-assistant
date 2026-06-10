# BioMap - 智能客户地图制作助手

BioMap 是一个面向生物医药市场分析实习生的轻量级 Streamlit MVP。它可以上传客户名单，自动归并相似机构名称，标出低置信度匹配，支持人工校对，并导出清洗结果和基础客户地图。

本项目为求职作品演示，非商业部署版本。

## 功能

- 支持 CSV / Excel 上传
- 使用 `thefuzz` 做机构名 fuzzy 匹配
- 内置生物医药机构标准名和中英文别名字典
- 可调相似度阈值，低于阈值的记录会被标为可疑
- 支持接受建议、选择标准名、手动输入新标准名
- 导出 CSV / Excel，字段符合 PRD：`original_name`, `cleaned_name`, `similarity_score`, `was_manual_corrected`
- 对含经纬度的数据生成 folium HTML 地图

## 快速开始

Windows 用户可以直接双击：

```text
start_biomap.bat
```

也可以双击 `启动BioMap.bat`。脚本会自动创建虚拟环境、安装依赖、启动 Streamlit，并打开 `http://localhost:8501`。

也可以手动运行：

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

打开浏览器中的本地地址后，默认会加载 `data/raw_customers.csv` 作为演示数据。

## 项目结构

```text
.
├── app.py
├── biomap_cleaner.py
├── requirements.txt
├── README.md
├── data
│   ├── raw_customers.csv
│   └── standard_names.csv
└── docs
    ├── BioMap_PRD_v1.0.md
    ├── BioMap_PRD_v1.0.html
    └── BioMap_PRD_v1.0.pdf
```

## 演示流程建议

1. 启动应用，使用内置演示数据。
2. 选择 `original_name` 列，阈值保持 85。
3. 点击“开始智能清洗”，展示金斯瑞、赛默飞、药明康德等名称归并结果。
4. 对可疑项进行手动修改。
5. 下载清洗后的 CSV 或 Excel。
6. 进入“地图导出”，选择 `latitude` / `longitude`，生成并下载 HTML 地图。

## MVP 说明

当前版本聚焦“客户名智能清洗与去重”。中文名到英文标准名的归并主要依赖 `data/standard_names.csv` 中的别名配置；未来可接入更大的行业机构词库、CRM 数据或人工审核历史记录来持续提升准确率。
