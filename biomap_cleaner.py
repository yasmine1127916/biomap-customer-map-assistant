import io
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable

import folium
import pandas as pd

try:
    from thefuzz import fuzz, process
except ImportError:  # Keeps small smoke tests usable before dependencies are installed.
    fuzz = None
    process = None


COMPANY_SUFFIXES = [
    "incorporated",
    "corporation",
    "corp",
    "company",
    "limited",
    "biotechnology",
    "biotech",
    "scientific",
    "science",
    "technology",
    "inc",
    "llc",
    "ltd",
    "co",
]

SYNONYMS = {
    "corporation": "corp",
    "company": "co",
    "limited": "ltd",
    "univ": "university",
    "thermofisher": "thermo fisher",
}

FOCUS_CITIES = {
    "shanghai",
    "上海",
    "nanjing",
    "南京",
    "shenzhen",
    "深圳",
    "beijing",
    "北京",
    "suzhou",
    "苏州",
    "hangzhou",
    "杭州",
    "san diego",
    "boston",
    "cambridge",
    "piscataway",
    "basel",
}


@dataclass(frozen=True)
class MatchCandidate:
    display_name: str
    canonical_name: str
    normalized_name: str


def normalize_name(value: object) -> str:
    """Normalize names for matching while preserving Chinese characters."""
    text = "" if pd.isna(value) else str(value)
    text = text.lower().strip()
    for source, target in SYNONYMS.items():
        text = re.sub(rf"\b{re.escape(source)}\b", target, text)
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text)
    tokens = [token for token in text.split() if token not in COMPANY_SUFFIXES]
    return "".join(tokens)


def _fallback_ratio(query: str, candidates: list[str]) -> tuple[str, int]:
    best = max(candidates, key=lambda item: SequenceMatcher(None, query, item).ratio())
    score = int(round(SequenceMatcher(None, query, best).ratio() * 100))
    return best, score


def load_standard_names(path: str = "data/standard_names.csv") -> pd.DataFrame:
    return pd.read_csv(path)


def build_candidates(standards_df: pd.DataFrame) -> list[MatchCandidate]:
    candidates: list[MatchCandidate] = []
    for _, row in standards_df.iterrows():
        standard = str(row["standard_name"]).strip()
        alias_text = "" if pd.isna(row.get("aliases")) else str(row.get("aliases"))
        names = [standard] + [item.strip() for item in alias_text.split(";") if item.strip()]
        for name in names:
            candidates.append(
                MatchCandidate(
                    display_name=name,
                    canonical_name=standard,
                    normalized_name=normalize_name(name),
                )
            )
    return candidates


def clean_customer_names(
    df: pd.DataFrame,
    name_column: str,
    standards_df: pd.DataFrame,
    threshold: int = 85,
) -> pd.DataFrame:
    source_df = df.reset_index(drop=True).copy()
    source_df["original_name"] = source_df[name_column]
    candidates = build_candidates(standards_df)
    normalized_to_candidate = {item.normalized_name: item for item in candidates}
    choices = list(normalized_to_candidate.keys())

    rows = []
    for raw_name in source_df[name_column].fillna(""):
        normalized = normalize_name(raw_name)
        if not normalized:
            matched_choice, score = "", 0
        elif process is not None:
            matched_choice, score = process.extractOne(normalized, choices, scorer=fuzz.WRatio)
        else:
            matched_choice, score = _fallback_ratio(normalized, choices)

        candidate = normalized_to_candidate.get(matched_choice)
        suggested = candidate.canonical_name if candidate else str(raw_name)
        rows.append(
            {
                "suggested_cleaned_name": suggested,
                "cleaned_name": suggested,
                "similarity_score": int(score),
                "needs_review": int(score) < int(threshold),
                "was_manual_corrected": False,
            }
        )

    result = pd.concat([source_df, pd.DataFrame(rows)], axis=1)
    return apply_institution_scores(result, standards_df)


def _standard_profiles(standards_df: pd.DataFrame) -> dict[str, dict[str, object]]:
    profiles: dict[str, dict[str, object]] = {}
    for _, row in standards_df.iterrows():
        standard = str(row.get("standard_name", "")).strip()
        if not standard:
            continue
        profiles[standard] = {
            "institution_type": str(row.get("institution_type", "Known institution")).strip()
            if not pd.isna(row.get("institution_type", ""))
            else "Known institution",
            "base_score": int(row.get("base_score", 25))
            if not pd.isna(row.get("base_score", ""))
            else 25,
        }
    return profiles


def _row_city_value(row: pd.Series) -> str:
    for column in ("city", "城市", "location", "所在地"):
        if column in row.index and not pd.isna(row.get(column)):
            return str(row.get(column)).strip()
    return ""


def score_institution(row: pd.Series, profiles: dict[str, dict[str, object]]) -> dict[str, object]:
    cleaned_name = str(row.get("cleaned_name", "")).strip()
    profile = profiles.get(cleaned_name)
    score = 10
    reasons: list[str] = []

    if profile:
        base_score = int(profile["base_score"])
        institution_type = str(profile["institution_type"])
        score += base_score
        reasons.append(f"标准词典命中：{institution_type} +{base_score}")
    else:
        score += 8
        reasons.append("未命中内置标准词典 +8")

    city = _row_city_value(row)
    if city and city.lower() in FOCUS_CITIES:
        score += 15
        reasons.append(f"重点城市/区域：{city} +15")

    similarity = int(row.get("similarity_score", 0) or 0)
    if similarity >= 95:
        score += 25
        reasons.append("名称匹配置信度很高 +25")
    elif similarity >= 85:
        score += 20
        reasons.append("名称匹配置信度较高 +20")
    elif similarity >= 70:
        score += 10
        reasons.append("名称匹配置信度一般 +10")
    else:
        reasons.append("名称匹配置信度较低 +0")

    if bool(row.get("needs_review", False)):
        score -= 10
        reasons.append("需要人工校对 -10")

    if bool(row.get("was_manual_corrected", False)):
        score += 5
        reasons.append("已人工确认/修正 +5")

    score = max(0, min(100, int(score)))
    if score >= 80:
        level = "A"
    elif score >= 60:
        level = "B"
    else:
        level = "C"

    return {
        "institution_score": score,
        "priority_level": level,
        "score_reason": "；".join(reasons),
    }


def apply_institution_scores(df: pd.DataFrame, standards_df: pd.DataFrame) -> pd.DataFrame:
    profiles = _standard_profiles(standards_df)
    scored_rows = [score_institution(row, profiles) for _, row in df.iterrows()]
    score_df = pd.DataFrame(scored_rows)
    result = df.copy()
    for column in score_df.columns:
        result[column] = score_df[column]
    return result


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


def to_xlsx_bytes(df: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="cleaned_customers")
    return output.getvalue()


def make_map_html(
    df: pd.DataFrame,
    name_column: str = "original_name",
    cleaned_column: str = "cleaned_name",
    lat_column: str = "latitude",
    lon_column: str = "longitude",
) -> str:
    if lat_column not in df.columns or lon_column not in df.columns:
        raise ValueError("Map generation requires latitude and longitude columns.")

    map_df = df.dropna(subset=[lat_column, lon_column]).copy()
    if map_df.empty:
        raise ValueError("No rows contain usable latitude and longitude values.")

    center = [map_df[lat_column].astype(float).mean(), map_df[lon_column].astype(float).mean()]
    customer_map = folium.Map(location=center, zoom_start=3, tiles="CartoDB positron")

    for _, row in map_df.iterrows():
        original = row.get(name_column, "")
        cleaned = row.get(cleaned_column, original)
        score = row.get("similarity_score", "")
        institution_score = row.get("institution_score", "")
        priority_level = row.get("priority_level", "")
        tooltip = f"{cleaned}"
        popup = folium.Popup(
            (
                f"<b>{cleaned}</b><br>"
                f"Original: {original}<br>"
                f"Similarity: {score}<br>"
                f"Priority: {priority_level}<br>"
                f"Institution score: {institution_score}"
            ),
            max_width=320,
        )
        folium.Marker(
            location=[float(row[lat_column]), float(row[lon_column])],
            tooltip=tooltip,
            popup=popup,
        ).add_to(customer_map)

    return customer_map.get_root().render()


def output_columns(df: pd.DataFrame) -> pd.DataFrame:
    required = [
        "original_name",
        "cleaned_name",
        "similarity_score",
        "was_manual_corrected",
        "institution_score",
        "priority_level",
        "score_reason",
    ]
    return df.loc[:, required]


def available_name_columns(columns: Iterable[str]) -> list[str]:
    preferred = ["original_name", "原始机构名称", "institution", "company", "name"]
    existing = list(columns)
    ordered = [item for item in preferred if item in existing]
    ordered.extend([item for item in existing if item not in ordered])
    return ordered
