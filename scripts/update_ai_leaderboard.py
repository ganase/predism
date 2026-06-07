from __future__ import annotations

from collections import defaultdict

from common import by_id, direction_from_change, read_rows, to_float, upsert_rows


def main() -> None:
    try:
        scores = read_rows("ai_prediction_scores")
        predictions = by_id(read_rows("ai_predictions"), "prediction_id")
        outcomes = {row["event_id"]: row for row in read_rows("actual_outcomes")}
        events = by_id(read_rows("prediction_events"), "event_id")

        if not scores:
            print("リーダーボード集計対象のスコアがありません。")
            return

        grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
        for score in scores:
            grouped[score["ai_agent_id"]].append(score)

        target_dates = [
            events[score["event_id"]]["target_date"]
            for score in scores
            if score["event_id"] in events and events[score["event_id"]].get("target_date")
        ]
        period_start = min(target_dates) if target_dates else ""
        period_end = max(target_dates) if target_dates else ""

        rows = []
        for ai_agent_id, agent_scores in grouped.items():
            direction_hits = 0
            magnitude_errors = []
            total_scores = []

            for score in agent_scores:
                prediction = predictions.get(score["prediction_id"])
                outcome = outcomes.get(score["event_id"])
                if not prediction or not outcome:
                    continue
                actual_change = to_float(outcome["actual_change_pct"])
                predicted_direction = prediction["direction"]
                hit = (
                    abs(actual_change) < 0.3
                    if predicted_direction == "flat"
                    else predicted_direction == direction_from_change(actual_change)
                )
                if hit:
                    direction_hits += 1
                magnitude_errors.append(abs(to_float(prediction["expected_change_pct"]) - actual_change))
                total_scores.append(to_float(score["total_score"]))

            prediction_count = len(agent_scores)
            rows.append(
                {
                    "leaderboard_id": f"leaderboard_all_{period_start}_{period_end}_{ai_agent_id}",
                    "period_start": period_start,
                    "period_end": period_end,
                    "target_scope": "all",
                    "ai_agent_id": ai_agent_id,
                    "prediction_count": prediction_count,
                    "direction_hit_rate": round(direction_hits / prediction_count, 4) if prediction_count else 0,
                    "avg_magnitude_error": round(sum(magnitude_errors) / len(magnitude_errors), 4)
                    if magnitude_errors
                    else 0,
                    "avg_total_score": round(sum(total_scores) / len(total_scores), 4) if total_scores else 0,
                    "rank": 0,
                }
            )

        ranked_rows = sorted(rows, key=lambda row: float(row["avg_total_score"]), reverse=True)
        for rank, row in enumerate(ranked_rows, start=1):
            row["rank"] = rank

        inserted, updated = upsert_rows("ai_leaderboards", ranked_rows, ["leaderboard_id"], replace=True)
        print(f"{inserted}件のランキングを作成し、{updated}件のランキングを更新しました。")
    except Exception as exc:
        raise SystemExit(f"リーダーボード更新に失敗しました: {exc}") from exc


if __name__ == "__main__":
    main()
