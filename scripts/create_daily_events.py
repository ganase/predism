from __future__ import annotations

from datetime import date

from common import active_rows, next_business_day, now_ts, read_rows, today_iso, upsert_rows


def build_question(target: dict[str, str], target_date: str) -> str:
    name = target["target_name"]
    ticker = target.get("ticker", "")
    target_type = target["target_type"]

    if target_type == "stock" and ticker:
        return f"{target_date}の{name}（{ticker}）は上がるか下がるか"
    if target_type == "index":
        return f"{target_date}の{name}は上がるか下がるか"
    if target_type == "theme":
        return f"{target_date}の{name}テーマは強いか弱いか"
    return f"{target_date}の{name}は上がるか下がるか"


def main() -> None:
    try:
        targets = active_rows("targets")
        if not targets:
            print("activeな予測対象がありません。先に python scripts/init_data.py を実行してください。")
            return

        prediction_date = today_iso()
        target_date = next_business_day(date.today()).isoformat()
        existing_event_ids = {row["event_id"] for row in read_rows("prediction_events")}
        rows = []

        for target in targets:
            event_id = f"event_{target_date}_{target['target_id']}"
            if event_id in existing_event_ids:
                continue
            rows.append(
                {
                    "event_id": event_id,
                    "created_at": now_ts(),
                    "prediction_date": prediction_date,
                    "target_date": target_date,
                    "target_id": target["target_id"],
                    "target_type": target["target_type"],
                    "question_text": build_question(target, target_date),
                    "prediction_horizon": "1d",
                    "status": "open",
                }
            )

        inserted, _ = upsert_rows("prediction_events", rows, ["event_id"], replace=False)
        print(f"{inserted}件の予測イベントを作成しました。")
    except Exception as exc:
        raise SystemExit(f"予測イベント作成に失敗しました: {exc}") from exc


if __name__ == "__main__":
    main()
