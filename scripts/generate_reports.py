from __future__ import annotations

from collections import Counter, defaultdict

from common import REPORTS_DIR, by_id, markdown_table, read_rows, to_float


def latest_date(events: list[dict[str, str]]) -> str:
    dates = [event["target_date"] for event in events if event.get("target_date")]
    return max(dates) if dates else ""


def top_features(
    prediction_id: str,
    feature_rows_by_prediction: dict[str, list[dict[str, str]]],
    feature_catalog: dict[str, dict[str, str]],
    limit: int = 3,
) -> str:
    rows = [
        row
        for row in feature_rows_by_prediction.get(prediction_id, [])
        if row.get("visible_to_agent") == "true" and to_float(row.get("agent_importance_score", "0")) > 0
    ]
    rows.sort(key=lambda row: to_float(row.get("agent_importance_score", "0")), reverse=True)
    labels = []
    for row in rows[:limit]:
        feature = feature_catalog.get(row["feature_id"], {})
        name = feature.get("feature_name", row["feature_id"])
        value = row.get("feature_value_category") or row.get("feature_value_num") or row.get("feature_value_text")
        labels.append(f"{name}={value}")
    return ", ".join(labels)


def write_daily_prediction_board(context: dict[str, object]) -> None:
    events = context["events_for_date"]
    predictions_by_event = context["predictions_by_event"]
    agents = context["agents"]
    targets = context["targets"]
    feature_rows_by_prediction = context["feature_rows_by_prediction"]
    feature_catalog = context["feature_catalog"]
    world_events = context["world_events"]
    target_date = context["target_date"] or "未作成"

    lines = [
        "# Daily Prediction Board",
        "",
        f"- 対象日: {target_date}",
        f"- 予測イベント数: {len(events)}",
        "",
        "## 予測イベント一覧",
        "",
    ]
    lines.append(
        markdown_table(
            ["event_id", "target", "question", "status"],
            [
                [
                    event["event_id"],
                    targets.get(event["target_id"], {}).get("target_name", event["target_id"]),
                    event["question_text"],
                    event["status"],
                ]
                for event in events
            ],
        )
    )

    lines.extend(["", "## AIごとの予測", ""])
    prediction_rows = []
    distribution_rows = []
    for event in events:
        predictions = predictions_by_event.get(event["event_id"], [])
        distribution = Counter(prediction["direction"] for prediction in predictions)
        distribution_rows.append(
            [
                event["event_id"],
                distribution.get("up", 0),
                distribution.get("down", 0),
                distribution.get("flat", 0),
            ]
        )
        for prediction in predictions:
            agent = agents.get(prediction["ai_agent_id"], {})
            prediction_rows.append(
                [
                    event["event_id"],
                    agent.get("ai_agent_name", prediction["ai_agent_id"]),
                    prediction["direction"],
                    prediction["expected_change_pct"],
                    prediction["expected_range_low_pct"] + " - " + prediction["expected_range_high_pct"],
                    prediction["confidence_score"],
                    top_features(
                        prediction["prediction_id"],
                        feature_rows_by_prediction,
                        feature_catalog,
                    ),
                ]
            )

    lines.append(
        markdown_table(
            ["event_id", "AI", "direction", "expected_change_pct", "range", "confidence", "主要な根拠変数"],
            prediction_rows,
        )
        if prediction_rows
        else "まだAI予測はありません。"
    )

    lines.extend(["", "## 上げ/下げ/横ばい予想の分布", ""])
    lines.append(markdown_table(["event_id", "up", "down", "flat"], distribution_rows) if distribution_rows else "なし")

    lines.extend(["", "## 世界情勢メモ", ""])
    lines.append(
        markdown_table(
            ["datetime", "type", "region", "headline", "hint", "severity"],
            [
                [
                    row["event_datetime"],
                    row["event_type"],
                    row["region_scope"],
                    row["headline"],
                    row["market_direction_hint"],
                    row["severity_score"],
                ]
                for row in world_events[-8:]
            ],
        )
        if world_events
        else "世界情勢メモはまだありません。"
    )

    (REPORTS_DIR / "daily_prediction_board.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_daily_result_review(context: dict[str, object]) -> None:
    events = context["events_for_date"]
    predictions_by_id = context["predictions_by_id"]
    outcomes_by_event = context["outcomes_by_event"]
    scores_by_event = context["scores_by_event"]
    agents = context["agents"]
    targets = context["targets"]
    target_date = context["target_date"] or "未作成"

    lines = [
        "# Daily Result Review",
        "",
        f"- 対象日: {target_date}",
        "",
        "## 実績結果",
        "",
    ]
    outcome_rows = []
    for event in events:
        outcome = outcomes_by_event.get(event["event_id"])
        if not outcome:
            continue
        outcome_rows.append(
            [
                event["event_id"],
                targets.get(event["target_id"], {}).get("target_name", event["target_id"]),
                outcome["actual_change_pct"],
                outcome["actual_direction"],
                outcome["sector_change_pct"],
                outcome["market_change_pct"],
            ]
        )
    lines.append(
        markdown_table(
            ["event_id", "target", "actual_change_pct", "direction", "sector_change_pct", "market_change_pct"],
            outcome_rows,
        )
        if outcome_rows
        else "まだ実績はありません。"
    )

    lines.extend(["", "## AI別レビュー", ""])
    review_rows = []
    for event in events:
        for score in scores_by_event.get(event["event_id"], []):
            prediction = predictions_by_id.get(score["prediction_id"])
            outcome = outcomes_by_event.get(event["event_id"])
            if not prediction or not outcome:
                continue
            error = abs(to_float(prediction["expected_change_pct"]) - to_float(outcome["actual_change_pct"]))
            hit_label = "hit" if to_float(score["direction_score"]) > 0 else "miss"
            reason = "方向は的中。変動幅の精度を確認。"
            if hit_label == "miss" and to_float(score["confidence_penalty"]) < 0:
                reason = "高確信度で方向を外したため、過信シグナルを確認。"
            elif hit_label == "miss":
                reason = "方向を外したため、参照特徴量と世界情勢メモを確認。"
            review_rows.append(
                [
                    event["event_id"],
                    agents.get(prediction["ai_agent_id"], {}).get("ai_agent_name", prediction["ai_agent_id"]),
                    prediction["direction"],
                    outcome["actual_direction"],
                    hit_label,
                    f"{error:.2f}",
                    score["total_score"],
                    reason,
                ]
            )
    lines.append(
        markdown_table(
            ["event_id", "AI", "pred", "actual", "result", "変動幅誤差", "score", "外れた理由候補/改善メモ"],
            review_rows,
        )
        if review_rows
        else "まだ採点結果はありません。"
    )

    (REPORTS_DIR / "daily_result_review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def strategy_notes(strategy_type: str) -> tuple[str, str]:
    notes = {
        "macro": ("金利低下、VIX低下、指数主導の相場", "個別決算やテーマ単独の急騰"),
        "theme": ("テーマ熱量と資金回転が強い相場", "マクロ悪化でテーマ全体が売られる相場"),
        "news": ("材料が明確でニュース量が多い相場", "材料が少なく値動き主導の相場"),
        "technical": ("短期トレンドと出来高が素直な相場", "ニュースで窓を開ける相場"),
        "mean_reversion": ("急騰急落後の反動局面", "強いトレンドが継続する相場"),
        "momentum": ("順張りが効くトレンド相場", "反落やレンジ相場"),
        "risk": ("リスクオフやボラティリティ上昇局面", "楽観が続くリスクオン相場"),
        "contrarian": ("過熱や多数派の偏りが強い相場", "ファンダメンタルに沿った強い一方向相場"),
    }
    return notes.get(strategy_type, ("未判定", "未判定"))


def write_ai_leaderboard_report(context: dict[str, object]) -> None:
    leaderboard = sorted(
        context["leaderboard"],
        key=lambda row: int(float(row["rank"] or 9999)),
    )
    agents = context["agents"]
    profiles = context["profiles"]

    rows = []
    for row in leaderboard:
        agent = agents.get(row["ai_agent_id"], {})
        profile = profiles.get(agent.get("strategy_profile_id", ""), {})
        strength, weakness = strategy_notes(profile.get("strategy_type", ""))
        rows.append(
            [
                row["rank"],
                agent.get("ai_agent_name", row["ai_agent_id"]),
                row["prediction_count"],
                row["direction_hit_rate"],
                row["avg_total_score"],
                strength,
                weakness,
            ]
        )

    lines = [
        "# AI Leaderboard",
        "",
        "## AIチーム別ランキング",
        "",
        markdown_table(
            ["rank", "AI", "prediction_count", "direction_hit_rate", "avg_total_score", "得意そうな相場", "苦手そうな相場"],
            rows,
        )
        if rows
        else "まだリーダーボードはありません。",
    ]
    (REPORTS_DIR / "ai_leaderboard.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    try:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)

        events = read_rows("prediction_events")
        target_date = latest_date(events)
        events_for_date = [event for event in events if event.get("target_date") == target_date] if target_date else []
        predictions = read_rows("ai_predictions")
        feature_rows = read_rows("prediction_feature_values")
        scores = read_rows("ai_prediction_scores")

        predictions_by_event: dict[str, list[dict[str, str]]] = defaultdict(list)
        for prediction in predictions:
            predictions_by_event[prediction["event_id"]].append(prediction)

        feature_rows_by_prediction: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in feature_rows:
            feature_rows_by_prediction[row["prediction_id"]].append(row)

        scores_by_event: dict[str, list[dict[str, str]]] = defaultdict(list)
        for score in scores:
            scores_by_event[score["event_id"]].append(score)

        context = {
            "target_date": target_date,
            "events_for_date": events_for_date,
            "predictions_by_event": predictions_by_event,
            "predictions_by_id": by_id(predictions, "prediction_id"),
            "feature_rows_by_prediction": feature_rows_by_prediction,
            "feature_catalog": by_id(read_rows("feature_catalog"), "feature_id"),
            "scores_by_event": scores_by_event,
            "outcomes_by_event": by_id(read_rows("actual_outcomes"), "event_id"),
            "agents": by_id(read_rows("ai_agents"), "ai_agent_id"),
            "profiles": by_id(read_rows("ai_strategy_profiles"), "strategy_profile_id"),
            "targets": by_id(read_rows("targets"), "target_id"),
            "world_events": read_rows("world_events"),
            "leaderboard": read_rows("ai_leaderboards"),
        }

        write_daily_prediction_board(context)
        write_daily_result_review(context)
        write_ai_leaderboard_report(context)
        print("Markdownレポートを reports/ に作成しました。")
    except Exception as exc:
        raise SystemExit(f"レポート生成に失敗しました: {exc}") from exc


if __name__ == "__main__":
    main()
