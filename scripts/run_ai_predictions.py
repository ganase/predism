from __future__ import annotations

from collections import Counter

from common import (
    PROMPTS_DIR,
    ROOT_DIR,
    active_rows,
    by_id,
    clamp,
    feature_snapshot,
    now_ts,
    prediction_feature_rows,
    read_rows,
    stable_random,
    to_float,
    upsert_rows,
)


def direction_from_signal(signal: float) -> str:
    if signal >= 0.35:
        return "up"
    if signal <= -0.35:
        return "down"
    return "flat"


def expected_change_from_signal(signal: float, event_id: str, agent_id: str) -> float:
    rng = stable_random(f"expected::{event_id}::{agent_id}")
    base = signal * 1.05 + rng.uniform(-0.35, 0.35)
    return round(clamp(base, -4.5, 4.5), 2)


def confidence_from_signal(signal: float, event_id: str, agent_id: str) -> int:
    rng = stable_random(f"confidence::{event_id}::{agent_id}")
    confidence = 52 + abs(signal) * 18 + rng.randint(0, 12)
    return int(clamp(confidence, 35, 92))


def scope_for_event(event: dict[str, str], strategy_type: str) -> str:
    if strategy_type in {"macro", "risk"}:
        return "market"
    if event["target_type"] == "stock":
        return "single"
    if event["target_type"] == "index":
        return "market"
    if event["target_type"] == "theme":
        return "theme"
    return "sector"


def region_for_target(target: dict[str, str] | None) -> str:
    if not target:
        return "Global"
    region = target.get("region", "Global")
    if region in {"JP", "US", "China", "Global"}:
        return region
    return "Global"


def prediction_signal(
    strategy_type: str,
    values: dict[str, float],
    peer_directions: list[str],
    event_id: str,
) -> tuple[float, str]:
    if strategy_type == "macro":
        signal = 0.0
        signal += -values.get("us10y_change", 0.0) * 7
        signal += -values.get("vix_change", 0.0) * 0.22
        signal += values.get("nasdaq_return_1d", 0.0) * 0.25
        signal += values.get("sox_return_1d", 0.0) * 0.18
        return signal, "金利、VIX、主要指数のリスクオン/オフを重視。"

    if strategy_type == "theme":
        signal = 0.0
        signal += (values.get("theme_heat_score", 50.0) - 50.0) / 32
        signal += (values.get("news_count_24h", 10.0) - 10.0) / 22
        signal += values.get("sector_rotation_score", 0.0) / 120
        signal += (values.get("volume_ratio_20d", 1.0) - 1.0) * 0.45
        return signal, "テーマ熱量、ニュース量、資金回転、出来高増加を重視。"

    if strategy_type == "news":
        signal = 0.0
        signal += (values.get("positive_news_ratio", 0.5) - 0.5) * 3.0
        signal += (values.get("news_count_24h", 10.0) - 10.0) / 28
        signal -= values.get("geopolitical_risk_score", 40.0) / 140
        if values.get("earnings_nearby_flag", 0.0) > 0:
            signal += 0.15
        return signal, "直近24時間ニュースの量とポジティブ比率を重視。"

    if strategy_type == "technical":
        signal = 0.0
        signal += values.get("target_return_1d", 0.0) * 0.25
        signal += values.get("target_return_5d", 0.0) * 0.12
        signal += (values.get("volume_ratio_20d", 1.0) - 1.0) * 0.55
        signal += values.get("sox_return_1d", 0.0) * 0.12
        return signal, "短期リターンと出来高比率を中心に値動きそのものを重視。"

    if strategy_type == "mean_reversion":
        signal = 0.0
        signal += -values.get("target_return_5d", 0.0) * 0.22
        signal += -values.get("target_return_1d", 0.0) * 0.12
        signal += -values.get("vix_change", 0.0) * 0.08
        return signal, "短期的な行き過ぎに対する反動を重視。"

    if strategy_type == "momentum":
        signal = 0.0
        signal += values.get("target_return_1d", 0.0) * 0.2
        signal += values.get("target_return_5d", 0.0) * 0.18
        signal += (values.get("volume_ratio_20d", 1.0) - 1.0) * 0.35
        signal += (values.get("theme_heat_score", 50.0) - 50.0) / 55
        return signal, "短期トレンド、出来高、テーマ熱量の同方向性を重視。"

    if strategy_type == "risk":
        signal = 0.0
        signal -= values.get("geopolitical_risk_score", 40.0) / 75
        signal -= values.get("vix_change", 0.0) * 0.22
        signal -= max(values.get("us10y_change", 0.0), 0.0) * 5.5
        signal += values.get("nasdaq_return_1d", 0.0) * 0.12
        return signal, "地政学リスク、VIX上昇、金利上昇を警戒。"

    if strategy_type == "contrarian":
        counts = Counter(direction for direction in peer_directions if direction in {"up", "down", "flat"})
        majority = counts.most_common(1)[0][0] if counts else "flat"
        if majority == "up":
            signal = -0.65
        elif majority == "down":
            signal = 0.65
        else:
            rng = stable_random(f"contrarian::{event_id}")
            signal = rng.uniform(-0.55, 0.55)
        signal += -(values.get("theme_heat_score", 50.0) - 50.0) / 180
        return signal, "多数派予想とテーマ過熱を疑い、反対側の可能性を検討。"

    return 0.0, "初期ダミーロジックで中立判定。"


def build_prediction(
    event: dict[str, str],
    target: dict[str, str] | None,
    agent: dict[str, str],
    profile: dict[str, str],
    feature_catalog: list[dict[str, str]],
    peer_directions: list[str],
    submitted_at: str,
) -> dict[str, object]:
    prompt_path = ROOT_DIR / profile["prompt_template_path"]
    if prompt_path.exists():
        prompt_path.read_text(encoding="utf-8")
    elif not (PROMPTS_DIR / prompt_path.name).exists():
        raise FileNotFoundError(f"プロンプトファイルが見つかりません: {profile['prompt_template_path']}")

    values = feature_snapshot(event["event_id"], feature_catalog)
    signal, rationale = prediction_signal(profile["strategy_type"], values, peer_directions, event["event_id"])
    direction = direction_from_signal(signal)
    expected_change = expected_change_from_signal(signal, event["event_id"], agent["ai_agent_id"])
    confidence = confidence_from_signal(signal, event["event_id"], agent["ai_agent_id"])
    width = round(0.35 + (100 - confidence) / 90, 2)
    prediction_id = f"pred_{event['event_id']}_{agent['ai_agent_id']}"

    return {
        "prediction_id": prediction_id,
        "event_id": event["event_id"],
        "ai_agent_id": agent["ai_agent_id"],
        "submitted_at": submitted_at,
        "direction": direction,
        "expected_change_pct": expected_change,
        "expected_range_low_pct": round(expected_change - width, 2),
        "expected_range_high_pct": round(expected_change + width, 2),
        "impact_scope_type": scope_for_event(event, profile["strategy_type"]),
        "impact_region_scope": region_for_target(target),
        "confidence_score": confidence,
        "scenario_label": {"up": "bull", "down": "bear", "flat": "base"}[direction],
        "rationale_summary": rationale,
        "raw_response_path": "",
        "is_final": True,
    }


def main() -> None:
    try:
        events = [row for row in read_rows("prediction_events") if row.get("status") == "open"]
        agents = active_rows("ai_agents")
        profiles = by_id(read_rows("ai_strategy_profiles"), "strategy_profile_id")
        targets = by_id(read_rows("targets"), "target_id")
        feature_catalog = read_rows("feature_catalog")

        if not events:
            print("openな予測イベントがありません。先に python scripts/create_daily_events.py を実行してください。")
            return
        if not agents:
            print("activeなAIエージェントがありません。先に python scripts/init_data.py を実行してください。")
            return
        if not feature_catalog:
            print("説明変数カタログがありません。先に python scripts/init_data.py を実行してください。")
            return

        existing_prediction_ids = {row["prediction_id"] for row in read_rows("ai_predictions")}
        prediction_rows: list[dict[str, object]] = []
        feature_rows: list[dict[str, object]] = []
        submitted_at = now_ts()

        for event in events:
            event_predictions: list[dict[str, object]] = []
            peer_directions: list[str] = []
            non_contrarian_agents = [
                agent
                for agent in agents
                if profiles.get(agent["strategy_profile_id"], {}).get("strategy_type") != "contrarian"
            ]
            contrarian_agents = [
                agent
                for agent in agents
                if profiles.get(agent["strategy_profile_id"], {}).get("strategy_type") == "contrarian"
            ]

            for agent in non_contrarian_agents + contrarian_agents:
                profile = profiles.get(agent["strategy_profile_id"])
                if not profile:
                    continue
                prediction_id = f"pred_{event['event_id']}_{agent['ai_agent_id']}"
                if prediction_id in existing_prediction_ids:
                    continue

                prediction = build_prediction(
                    event,
                    targets.get(event["target_id"]),
                    agent,
                    profile,
                    feature_catalog,
                    peer_directions,
                    submitted_at,
                )
                event_predictions.append(prediction)
                prediction_rows.append(prediction)
                feature_rows.extend(
                    prediction_feature_rows(
                        prediction["prediction_id"],
                        event["event_id"],
                        profile,
                        feature_catalog,
                        submitted_at,
                    )
                )
                peer_directions.append(str(prediction["direction"]))

            existing_prediction_ids.update(str(row["prediction_id"]) for row in event_predictions)

        inserted_predictions, _ = upsert_rows(
            "ai_predictions",
            prediction_rows,
            ["prediction_id"],
            replace=False,
        )
        inserted_features, _ = upsert_rows(
            "prediction_feature_values",
            feature_rows,
            ["prediction_id", "feature_id"],
            replace=False,
        )
        print(f"{inserted_predictions}件のAI予測を作成しました。")
        print(f"{inserted_features}件の予測時点特徴量を保存しました。")
    except Exception as exc:
        raise SystemExit(f"AI予測生成に失敗しました: {exc}") from exc


if __name__ == "__main__":
    main()
