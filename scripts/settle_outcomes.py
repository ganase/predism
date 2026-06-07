from __future__ import annotations

from common import (
    direction_from_change,
    read_rows,
    stable_random,
    upsert_rows,
    write_rows,
)


def build_outcome(event: dict[str, str]) -> dict[str, object]:
    rng = stable_random(f"outcome::{event['event_id']}")
    actual_open = round(rng.uniform(80, 180), 2)
    actual_change_pct = round(rng.uniform(-3.0, 3.0), 2)
    actual_close = round(actual_open * (1 + actual_change_pct / 100), 2)
    sector_change_pct = round(actual_change_pct * rng.uniform(0.45, 0.9) + rng.uniform(-0.35, 0.35), 2)
    market_change_pct = round(actual_change_pct * rng.uniform(0.25, 0.65) + rng.uniform(-0.25, 0.25), 2)

    return {
        "outcome_id": f"outcome_{event['event_id']}",
        "event_id": event["event_id"],
        "actual_open": actual_open,
        "actual_close": actual_close,
        "actual_change_pct": actual_change_pct,
        "actual_direction": direction_from_change(actual_change_pct),
        "sector_change_pct": sector_change_pct,
        "market_change_pct": market_change_pct,
        "outcome_note": "初期実装用のダミー実績。実データAPI接続時に置き換える。",
    }


def main() -> None:
    try:
        events = read_rows("prediction_events")
        target_events = [event for event in events if event.get("status") in {"open", "closed"}]
        if not target_events:
            print("実績作成対象の予測イベントがありません。")
            return

        existing_outcomes = {row["event_id"] for row in read_rows("actual_outcomes")}
        outcome_rows = [build_outcome(event) for event in target_events if event["event_id"] not in existing_outcomes]
        inserted, _ = upsert_rows("actual_outcomes", outcome_rows, ["outcome_id"], replace=False)

        for event in events:
            if event["event_id"] in {row["event_id"] for row in outcome_rows} and event.get("status") == "open":
                event["status"] = "closed"
        write_rows("prediction_events", events)

        print(f"{inserted}件のダミー実績を作成しました。")
    except Exception as exc:
        raise SystemExit(f"実績作成に失敗しました: {exc}") from exc


if __name__ == "__main__":
    main()
