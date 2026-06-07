from __future__ import annotations

from common import direction_from_change, now_ts, read_rows, to_float, upsert_rows, write_rows


def direction_matches(predicted_direction: str, actual_change_pct: float) -> bool:
    if predicted_direction == "flat":
        return abs(actual_change_pct) < 0.3
    return predicted_direction == direction_from_change(actual_change_pct)


def build_score(prediction: dict[str, str], outcome: dict[str, str], scored_at: str) -> dict[str, object]:
    actual_change = to_float(outcome["actual_change_pct"])
    expected_change = to_float(prediction["expected_change_pct"])
    low = to_float(prediction["expected_range_low_pct"])
    high = to_float(prediction["expected_range_high_pct"])
    confidence = to_float(prediction["confidence_score"])
    hit = direction_matches(prediction["direction"], actual_change)

    direction_score = 50 if hit else 0
    magnitude_score = max(0.0, 30.0 - abs(expected_change - actual_change) * 10.0)
    range_score = 10 if low <= actual_change <= high else 0
    scope_score = 10

    if hit:
        confidence_penalty = 0
    elif confidence >= 80:
        confidence_penalty = -10
    elif confidence >= 60:
        confidence_penalty = -5
    else:
        confidence_penalty = 0

    total_score = max(0.0, direction_score + magnitude_score + range_score + scope_score + confidence_penalty)

    return {
        "prediction_id": prediction["prediction_id"],
        "event_id": prediction["event_id"],
        "ai_agent_id": prediction["ai_agent_id"],
        "direction_score": direction_score,
        "magnitude_score": round(magnitude_score, 2),
        "range_score": range_score,
        "scope_score": scope_score,
        "confidence_penalty": confidence_penalty,
        "total_score": round(total_score, 2),
        "scored_at": scored_at,
    }


def main() -> None:
    try:
        predictions = read_rows("ai_predictions")
        outcomes = {row["event_id"]: row for row in read_rows("actual_outcomes")}
        if not predictions:
            print("採点対象のAI予測がありません。")
            return
        if not outcomes:
            print("実績がありません。先に python scripts/settle_outcomes.py を実行してください。")
            return

        scored_at = now_ts()
        score_rows = [
            build_score(prediction, outcomes[prediction["event_id"]], scored_at)
            for prediction in predictions
            if prediction["event_id"] in outcomes
        ]
        inserted, updated = upsert_rows("ai_prediction_scores", score_rows, ["prediction_id"], replace=True)

        scored_event_ids = {row["event_id"] for row in score_rows}
        events = read_rows("prediction_events")
        for event in events:
            if event["event_id"] in scored_event_ids:
                event["status"] = "scored"
        write_rows("prediction_events", events)

        print(f"{inserted}件のスコアを作成し、{updated}件のスコアを更新しました。")
    except Exception as exc:
        raise SystemExit(f"採点に失敗しました: {exc}") from exc


if __name__ == "__main__":
    main()
