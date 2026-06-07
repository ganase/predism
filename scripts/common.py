from __future__ import annotations

import csv
import hashlib
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable


ROOT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT_DIR / "data"
REPORTS_DIR = ROOT_DIR / "reports"
PROMPTS_DIR = ROOT_DIR / "prompts"

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"

CSV_TABLES: dict[str, tuple[Path, list[str]]] = {
    "targets": (
        DATA_DIR / "master" / "targets.csv",
        [
            "target_id",
            "target_type",
            "target_name",
            "ticker",
            "market",
            "region",
            "sector",
            "theme",
            "currency",
            "description",
            "is_active",
        ],
    ),
    "ai_agents": (
        DATA_DIR / "master" / "ai_agents.csv",
        [
            "ai_agent_id",
            "ai_agent_name",
            "strategy_profile_id",
            "model_name",
            "temperature",
            "is_active",
            "description",
        ],
    ),
    "ai_strategy_profiles": (
        DATA_DIR / "master" / "ai_strategy_profiles.csv",
        [
            "strategy_profile_id",
            "strategy_name",
            "strategy_type",
            "time_horizon",
            "risk_attitude",
            "primary_features",
            "ignore_features",
            "decision_rules",
            "prompt_template_path",
        ],
    ),
    "feature_catalog": (
        DATA_DIR / "master" / "feature_catalog.csv",
        [
            "feature_id",
            "feature_name",
            "feature_group",
            "data_type",
            "description",
        ],
    ),
    "market_data_sources": (
        DATA_DIR / "master" / "market_data_sources.csv",
        [
            "source_id",
            "target_id",
            "source_role",
            "provider",
            "symbol",
            "fallback_provider",
            "fallback_symbol",
            "market",
            "region",
            "currency",
            "output_path",
            "is_active",
            "notes",
        ],
    ),
    "prediction_events": (
        DATA_DIR / "events" / "prediction_events.csv",
        [
            "event_id",
            "created_at",
            "prediction_date",
            "target_date",
            "target_id",
            "target_type",
            "question_text",
            "prediction_horizon",
            "status",
        ],
    ),
    "world_events": (
        DATA_DIR / "events" / "world_events.csv",
        [
            "world_event_id",
            "event_datetime",
            "event_type",
            "region_scope",
            "headline",
            "summary",
            "severity_score",
            "market_direction_hint",
            "source_url",
        ],
    ),
    "market_regimes": (
        DATA_DIR / "events" / "market_regimes.csv",
        [
            "regime_id",
            "date",
            "risk_mode",
            "rate_mode",
            "volatility_mode",
            "sector_rotation",
            "macro_summary",
        ],
    ),
    "ai_predictions": (
        DATA_DIR / "predictions" / "ai_predictions.csv",
        [
            "prediction_id",
            "event_id",
            "ai_agent_id",
            "submitted_at",
            "direction",
            "expected_change_pct",
            "expected_range_low_pct",
            "expected_range_high_pct",
            "impact_scope_type",
            "impact_region_scope",
            "confidence_score",
            "scenario_label",
            "rationale_summary",
            "raw_response_path",
            "is_final",
        ],
    ),
    "prediction_feature_values": (
        DATA_DIR / "predictions" / "prediction_feature_values.csv",
        [
            "prediction_id",
            "feature_id",
            "feature_value_num",
            "feature_value_text",
            "feature_value_category",
            "as_of_datetime",
            "source_type",
            "visible_to_agent",
            "agent_importance_score",
        ],
    ),
    "actual_outcomes": (
        DATA_DIR / "outcomes" / "actual_outcomes.csv",
        [
            "outcome_id",
            "event_id",
            "actual_open",
            "actual_close",
            "actual_change_pct",
            "actual_direction",
            "sector_change_pct",
            "market_change_pct",
            "outcome_note",
        ],
    ),
    "ai_prediction_scores": (
        DATA_DIR / "outcomes" / "ai_prediction_scores.csv",
        [
            "prediction_id",
            "event_id",
            "ai_agent_id",
            "direction_score",
            "magnitude_score",
            "range_score",
            "scope_score",
            "confidence_penalty",
            "total_score",
            "scored_at",
        ],
    ),
    "ai_leaderboards": (
        DATA_DIR / "outcomes" / "ai_leaderboards.csv",
        [
            "leaderboard_id",
            "period_start",
            "period_end",
            "target_scope",
            "ai_agent_id",
            "prediction_count",
            "direction_hit_rate",
            "avg_magnitude_error",
            "avg_total_score",
            "rank",
        ],
    ),
    "team_support_points": (
        DATA_DIR / "game" / "team_support_points.csv",
        [
            "support_id",
            "user_id",
            "event_id",
            "ai_agent_id",
            "points_staked",
            "popularity_multiplier_snapshot",
            "result_points",
            "status",
        ],
    ),
    "latest_market_features": (
        DATA_DIR / "market" / "features" / "latest_market_features.csv",
        [
            "feature_id",
            "feature_name",
            "target_id",
            "feature_value_num",
            "feature_value_text",
            "feature_value_category",
            "as_of_date",
            "source_type",
            "source_file",
            "fetched_at",
        ],
    ),
}

COMMON_VISIBLE_FEATURES = {
    "feat_target_return_1d",
    "feat_target_return_5d",
    "feat_volume_ratio_20d",
    "feat_nasdaq_return_1d",
    "feat_vix_change",
}


def ensure_directories() -> None:
    for path in {
        DATA_DIR / "master",
        DATA_DIR / "events",
        DATA_DIR / "predictions",
        DATA_DIR / "outcomes",
        DATA_DIR / "game",
        DATA_DIR / "market",
        DATA_DIR / "market" / "features",
        DATA_DIR / "market" / "prices",
        PROMPTS_DIR,
        REPORTS_DIR,
    }:
        path.mkdir(parents=True, exist_ok=True)


def table_path(table_name: str) -> Path:
    return CSV_TABLES[table_name][0]


def table_columns(table_name: str) -> list[str]:
    return CSV_TABLES[table_name][1]


def ensure_csv(table_name: str) -> None:
    ensure_directories()
    path, columns = CSV_TABLES[table_name]
    if not path.exists():
        write_rows(table_name, [])
        return

    with path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        current_columns = reader.fieldnames or []
        rows = list(reader)

    if current_columns != columns:
        fixed_rows = [{column: row.get(column, "") for column in columns} for row in rows]
        write_rows(table_name, fixed_rows)


def ensure_all_csvs() -> None:
    for table_name in CSV_TABLES:
        ensure_csv(table_name)


def normalize_row(table_name: str, row: dict[str, object]) -> dict[str, str]:
    columns = table_columns(table_name)
    return {column: csv_value(row.get(column, "")) for column in columns}


def csv_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def read_rows(table_name: str) -> list[dict[str, str]]:
    ensure_csv(table_name)
    path = table_path(table_name)
    with path.open("r", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def write_rows(table_name: str, rows: Iterable[dict[str, object]]) -> None:
    ensure_directories()
    path = table_path(table_name)
    columns = table_columns(table_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(normalize_row(table_name, row))


def upsert_rows(
    table_name: str,
    new_rows: Iterable[dict[str, object]],
    key_fields: list[str],
    *,
    replace: bool = True,
) -> tuple[int, int]:
    rows = read_rows(table_name)
    index = {row_key(row, key_fields): position for position, row in enumerate(rows)}
    inserted = 0
    updated = 0

    for raw_row in new_rows:
        row = normalize_row(table_name, raw_row)
        key = row_key(row, key_fields)
        if key in index:
            if replace:
                rows[index[key]] = row
                updated += 1
            continue
        index[key] = len(rows)
        rows.append(row)
        inserted += 1

    write_rows(table_name, rows)
    return inserted, updated


def row_key(row: dict[str, object], key_fields: list[str]) -> tuple[str, ...]:
    return tuple(str(row.get(field, "")) for field in key_fields)


def active_rows(table_name: str) -> list[dict[str, str]]:
    return [row for row in read_rows(table_name) if is_truthy(row.get("is_active", ""))]


def by_id(rows: Iterable[dict[str, str]], key_name: str) -> dict[str, dict[str, str]]:
    return {row[key_name]: row for row in rows if row.get(key_name)}


def is_truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def now_ts() -> str:
    return datetime.now().strftime(DATETIME_FORMAT)


def today_iso() -> str:
    return date.today().isoformat()


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def next_business_day(base_date: date) -> date:
    candidate = base_date + timedelta(days=1)
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)
    return candidate


def stable_random(seed_text: str) -> random.Random:
    digest = hashlib.sha256(seed_text.encode("utf-8")).hexdigest()
    return random.Random(int(digest[:16], 16))


def to_float(value: str, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def direction_from_change(change_pct: float) -> str:
    if change_pct >= 0.3:
        return "up"
    if change_pct <= -0.3:
        return "down"
    return "flat"


def feature_value(event_id: str, feature_name: str) -> tuple[str, str, str]:
    num, text, category, _ = feature_value_with_source(event_id, feature_name)
    return num, text, category


def feature_value_with_source(event_id: str, feature_name: str) -> tuple[str, str, str, str]:
    market_value = latest_market_feature_value(event_id, feature_name)
    if market_value:
        return market_value
    num, text, category = dummy_feature_value(event_id, feature_name)
    return num, text, category, "dummy"


def latest_market_feature_value(event_id: str, feature_name: str) -> tuple[str, str, str, str] | None:
    target_id = target_id_from_event_id(event_id)
    rows = read_rows("latest_market_features")
    if not rows:
        return None

    matching = [row for row in rows if row.get("feature_name") == feature_name]
    exact = [row for row in matching if target_id and row.get("target_id") == target_id]
    global_rows = [row for row in matching if not row.get("target_id")]
    candidates = exact or global_rows
    if not candidates:
        return None

    row = sorted(candidates, key=lambda item: item.get("fetched_at", ""), reverse=True)[0]
    num = row.get("feature_value_num", "")
    text = row.get("feature_value_text", "")
    category = row.get("feature_value_category", "")
    if not any((num, text, category)):
        return None
    return num, text, category, row.get("source_type", "market") or "market"


def target_id_from_event_id(event_id: str) -> str:
    try:
        target_ids = [row["target_id"] for row in read_rows("targets") if row.get("target_id")]
    except Exception:
        return ""
    for target_id in sorted(target_ids, key=len, reverse=True):
        if event_id.endswith(f"_{target_id}"):
            return target_id
    return ""


def dummy_feature_value(event_id: str, feature_name: str) -> tuple[str, str, str]:
    rng = stable_random(f"feature::{event_id}::{feature_name}")

    if feature_name == "target_return_1d":
        return number(rng.uniform(-2.5, 2.5)), "", ""
    if feature_name == "target_return_5d":
        return number(rng.uniform(-6.0, 6.0)), "", ""
    if feature_name == "volume_ratio_20d":
        return number(rng.uniform(0.6, 2.4)), "", ""
    if feature_name in {"us10y_change", "jp10y_change"}:
        return number(rng.uniform(-0.12, 0.12)), "", ""
    if feature_name == "usd_jpy_change":
        return number(rng.uniform(-1.2, 1.2)), "", ""
    if feature_name == "vix_change":
        return number(rng.uniform(-4.0, 4.0)), "", ""
    if feature_name in {"nasdaq_return_1d", "sox_return_1d", "nikkei_return_1d"}:
        return number(rng.uniform(-2.2, 2.2)), "", ""
    if feature_name == "news_count_24h":
        return str(rng.randint(0, 30)), "", ""
    if feature_name == "positive_news_ratio":
        return number(rng.uniform(0.15, 0.9)), "", ""
    if feature_name in {"x_mentions_24h", "reddit_mentions_24h"}:
        return str(rng.randint(0, 5000)), "", ""
    if feature_name == "geopolitical_risk_score":
        return number(rng.uniform(0, 100)), "", ""
    if feature_name == "earnings_nearby_flag":
        flag = rng.random() >= 0.7
        return "1" if flag else "0", "", "true" if flag else "false"
    if feature_name == "sector_rotation_score":
        return number(rng.uniform(-100, 100)), "", ""
    if feature_name == "theme_heat_score":
        return number(rng.uniform(0, 100)), "", ""
    return "", "dummy", ""


def feature_snapshot(event_id: str, feature_catalog: list[dict[str, str]]) -> dict[str, float]:
    values: dict[str, float] = {}
    for feature in feature_catalog:
        num, _, category = feature_value(event_id, feature["feature_name"])
        if feature["data_type"] == "boolean":
            values[feature["feature_name"]] = 1.0 if category == "true" else 0.0
        else:
            values[feature["feature_name"]] = to_float(num)
    return values


def prediction_feature_rows(
    prediction_id: str,
    event_id: str,
    profile: dict[str, str],
    feature_catalog: list[dict[str, str]],
    as_of_datetime: str,
) -> list[dict[str, object]]:
    primary_features = split_pipe(profile.get("primary_features", ""))
    ignored_features = split_pipe(profile.get("ignore_features", ""))
    visible_features = (set(primary_features) | COMMON_VISIBLE_FEATURES) - set(ignored_features)
    rows: list[dict[str, object]] = []

    for feature in feature_catalog:
        feature_id = feature["feature_id"]
        visible = feature_id in visible_features
        if feature_id in primary_features:
            importance = 85 + stable_random(f"importance::{prediction_id}::{feature_id}").randint(0, 15)
        elif visible:
            importance = 35 + stable_random(f"importance::{prediction_id}::{feature_id}").randint(0, 25)
        else:
            importance = 0

        num, text, category, source_type = feature_value_with_source(event_id, feature["feature_name"])
        rows.append(
            {
                "prediction_id": prediction_id,
                "feature_id": feature_id,
                "feature_value_num": num,
                "feature_value_text": text,
                "feature_value_category": category,
                "as_of_datetime": as_of_datetime,
                "source_type": source_type,
                "visible_to_agent": visible,
                "agent_importance_score": importance,
            }
        )
    return rows


def split_pipe(value: str) -> list[str]:
    return [part.strip() for part in value.split("|") if part.strip()]


def number(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".rstrip("0").rstrip(".")


def markdown_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(escape_markdown_cell(csv_value(value)) for value in row) + " |")
    return "\n".join(lines)


def escape_markdown_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")
