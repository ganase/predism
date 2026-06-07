from __future__ import annotations

from common import (
    by_id,
    feature_snapshot,
    prediction_feature_rows,
    read_rows,
    upsert_rows,
)


def main() -> None:
    try:
        events = by_id(read_rows("prediction_events"), "event_id")
        predictions = read_rows("ai_predictions")
        feature_catalog = read_rows("feature_catalog")
        profiles = by_id(read_rows("ai_strategy_profiles"), "strategy_profile_id")
        agents = by_id(read_rows("ai_agents"), "ai_agent_id")

        if not feature_catalog:
            print("説明変数カタログがありません。先に python scripts/init_data.py を実行してください。")
            return

        if predictions:
            existing_keys = {
                (row["prediction_id"], row["feature_id"]) for row in read_rows("prediction_feature_values")
            }
            rows = []
            for prediction in predictions:
                agent = agents.get(prediction["ai_agent_id"])
                if not agent:
                    continue
                profile = profiles.get(agent["strategy_profile_id"])
                if not profile:
                    continue
                for row in prediction_feature_rows(
                    prediction["prediction_id"],
                    prediction["event_id"],
                    profile,
                    feature_catalog,
                    prediction["submitted_at"],
                ):
                    key = (str(row["prediction_id"]), str(row["feature_id"]))
                    if key not in existing_keys:
                        rows.append(row)
                        existing_keys.add(key)

            inserted, _ = upsert_rows(
                "prediction_feature_values",
                rows,
                ["prediction_id", "feature_id"],
                replace=False,
            )
            print(f"{inserted}件の予測時点特徴量を補完しました。")
            return

        open_events = [event for event in events.values() if event.get("status") == "open"]
        if not open_events:
            print("openな予測イベントがありません。")
            return

        for event in open_events:
            values = feature_snapshot(event["event_id"], feature_catalog)
            top_features = [
                "target_return_1d",
                "target_return_5d",
                "vix_change",
                "positive_news_ratio",
                "theme_heat_score",
            ]
            preview = ", ".join(f"{name}={values[name]:.2f}" for name in top_features if name in values)
            print(f"{event['event_id']}: {preview}")
    except Exception as exc:
        raise SystemExit(f"特徴量収集に失敗しました: {exc}") from exc


if __name__ == "__main__":
    main()
