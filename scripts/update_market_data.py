from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from common import active_rows, number, read_rows, to_float, upsert_rows
from market_io import (
    csv_text,
    decode_bytes,
    fetch_bytes,
    log,
    now_iso,
    read_csv_rows,
    write_status,
    write_text_if_changed,
)

YAHOO_CHART_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?period1=0&period2={period2}&interval=1d&events=history&includeAdjustedClose=false"
)
STOOQ_CSV_URL = "https://stooq.com/q/d/l/?s={symbol}&i=d"
NIKKEI_DAILY_CSV_URL = "https://indexes.nikkei.co.jp/nkave/historical/nikkei_stock_average_daily_jp.csv"

PRICE_FIELDNAMES = [
    "source_id",
    "target_id",
    "provider",
    "symbol",
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "source",
    "fetched_at",
]

GLOBAL_RETURN_FEATURES = {
    "source_nasdaq": ("feat_nasdaq_return_1d", "nasdaq_return_1d"),
    "source_sox": ("feat_sox_return_1d", "sox_return_1d"),
    "source_nikkei225": ("feat_nikkei_return_1d", "nikkei_return_1d"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Update market data and derived forecast features")
    parser.add_argument("--repo-root", default=".", help="Repository root")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--sleep-seconds", type=float, default=0.2)
    parser.add_argument("--max-sources", type=int, default=0, help="For testing; 0 means all active sources")
    parser.add_argument("--source-id", action="append", default=[], help="Limit run to one or more source IDs")
    parser.add_argument("--min-success-ratio", type=float, default=0.5)
    return parser.parse_args()


def parse_unix_timestamp(value: int) -> str:
    return datetime.fromtimestamp(value, tz=timezone.utc).strftime("%Y-%m-%d")


def parse_number(value: str | float | int | None) -> str:
    if value is None:
        return ""
    text = str(value).strip().replace(",", "")
    if not text or text == "-":
        return ""
    return f"{float(text):.2f}"


def parse_volume(value: str | float | int | None) -> str:
    if value is None:
        return ""
    text = str(value).strip().replace(",", "")
    if not text or text == "-":
        return ""
    return str(int(float(text)))


def parse_date(value: str) -> str:
    text = value.strip()
    for fmt in ("%Y.%m.%d", "%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Unsupported date format: {value}")


def normalize_yahoo_chart_json(raw_text: str, source: dict[str, str], fetched_at: str) -> list[dict[str, str]]:
    payload = json.loads(raw_text)
    result = payload.get("chart", {}).get("result")
    if not result:
        raise ValueError(f"Yahoo chart payload is empty for {source['symbol']}")

    chart = result[0]
    timestamps = chart.get("timestamp") or []
    quote_rows = chart.get("indicators", {}).get("quote") or []
    if not timestamps or not quote_rows:
        raise ValueError(f"Yahoo chart payload missing timestamps/quote for {source['symbol']}")

    quote_row = quote_rows[0]
    opens = quote_row.get("open") or []
    highs = quote_row.get("high") or []
    lows = quote_row.get("low") or []
    closes = quote_row.get("close") or []
    volumes = quote_row.get("volume") or []
    period2 = int(datetime.now(tz=timezone.utc).timestamp())
    source_url = YAHOO_CHART_URL.format(symbol=quote(source["symbol"], safe=""), period2=period2)

    rows_by_date: dict[str, dict[str, str]] = {}
    for idx, timestamp in enumerate(timestamps):
        close_value = closes[idx] if idx < len(closes) else None
        if close_value is None:
            continue
        trade_date = parse_unix_timestamp(int(timestamp))
        rows_by_date[trade_date] = {
            "source_id": source["source_id"],
            "target_id": source["target_id"],
            "provider": source["provider"],
            "symbol": source["symbol"],
            "date": trade_date,
            "open": parse_number(opens[idx] if idx < len(opens) else None),
            "high": parse_number(highs[idx] if idx < len(highs) else None),
            "low": parse_number(lows[idx] if idx < len(lows) else None),
            "close": parse_number(close_value),
            "volume": parse_volume(volumes[idx] if idx < len(volumes) else None),
            "source": source_url,
            "fetched_at": fetched_at,
        }

    rows = [rows_by_date[key] for key in sorted(rows_by_date)]
    if not rows:
        raise ValueError(f"No Yahoo rows parsed for {source['symbol']}")
    return rows


def normalize_stooq_csv(raw_text: str, source: dict[str, str], fetched_at: str) -> list[dict[str, str]]:
    if "Exceeded the daily hits limit" in raw_text:
        raise RuntimeError(f"Stooq daily hits limit for {source['symbol']}")

    reader = csv.DictReader(raw_text.splitlines())
    required = {"Date", "Open", "High", "Low", "Close", "Volume"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise ValueError(f"Unexpected Stooq CSV header for {source['symbol']}: {reader.fieldnames}")

    source_url = STOOQ_CSV_URL.format(symbol=quote(source["symbol"], safe=""))
    rows = []
    for record in reader:
        close_value = record.get("Close", "").strip()
        if close_value in {"", "-"}:
            continue
        try:
            trade_date = parse_date(record.get("Date", ""))
        except ValueError:
            continue
        rows.append(
            {
                "source_id": source["source_id"],
                "target_id": source["target_id"],
                "provider": source["provider"],
                "symbol": source["symbol"],
                "date": trade_date,
                "open": parse_number(record.get("Open")),
                "high": parse_number(record.get("High")),
                "low": parse_number(record.get("Low")),
                "close": parse_number(close_value),
                "volume": parse_volume(record.get("Volume")),
                "source": source_url,
                "fetched_at": fetched_at,
            }
        )

    rows.sort(key=lambda row: row["date"])
    if not rows:
        raise ValueError(f"No Stooq rows parsed for {source['symbol']}")
    return rows


def normalize_nikkei_daily_csv(raw_text: str, source: dict[str, str], fetched_at: str) -> list[dict[str, str]]:
    reader = csv.reader(raw_text.splitlines())
    raw_rows = [row for row in reader if row and any(cell.strip() for cell in row)]
    if not raw_rows:
        raise ValueError("Nikkei daily CSV appears empty")

    header = [item.strip().lower().replace(" ", "").replace("_", "") for item in raw_rows[0]]
    candidates = {
        "date": {"date", "日付", "年月日", "データ日付", "datadate"},
        "open": {"open", "始値"},
        "high": {"high", "高値"},
        "low": {"low", "安値"},
        "close": {"close", "終値"},
    }
    indices: dict[str, int] = {}
    for key, names in candidates.items():
        for idx, item in enumerate(header):
            if item in names:
                indices[key] = idx
                break
    if len(indices) < 5 and len(header) >= 5:
        indices = {"date": 0, "open": 1, "high": 2, "low": 3, "close": 4}

    rows = []
    for raw_row in raw_rows[1:]:
        try:
            rows.append(
                {
                    "source_id": source["source_id"],
                    "target_id": source["target_id"],
                    "provider": source["provider"],
                    "symbol": source["symbol"],
                    "date": parse_date(raw_row[indices["date"]]),
                    "open": parse_number(raw_row[indices["open"]]),
                    "high": parse_number(raw_row[indices["high"]]),
                    "low": parse_number(raw_row[indices["low"]]),
                    "close": parse_number(raw_row[indices["close"]]),
                    "volume": "",
                    "source": NIKKEI_DAILY_CSV_URL,
                    "fetched_at": fetched_at,
                }
            )
        except (IndexError, KeyError, ValueError):
            continue

    rows.sort(key=lambda row: row["date"])
    if not rows:
        raise ValueError("No Nikkei rows parsed")
    return rows


def output_path_for_source(repo_root: Path, source: dict[str, str]) -> Path:
    raw_path = source.get("output_path", "").strip()
    if raw_path:
        return repo_root / raw_path
    return repo_root / "data" / "market" / "prices" / f"{source['source_id']}.csv"


def fetch_source_rows(
    source: dict[str, str],
    *,
    timeout: int,
    retries: int,
    sleep_seconds: float,
    fetched_at: str,
) -> list[dict[str, str]]:
    attempts = [(source["provider"], source["symbol"])]
    fallback_provider = source.get("fallback_provider", "").strip()
    fallback_symbol = source.get("fallback_symbol", "").strip()
    if fallback_provider and fallback_symbol:
        attempts.append((fallback_provider, fallback_symbol))

    errors = []
    for provider, symbol in attempts:
        working_source = dict(source)
        working_source["provider"] = provider
        working_source["symbol"] = symbol
        try:
            return fetch_source_rows_once(
                working_source,
                timeout=timeout,
                retries=retries,
                sleep_seconds=sleep_seconds,
                fetched_at=fetched_at,
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{provider}:{symbol}: {exc}")
            if provider != attempts[-1][0] or symbol != attempts[-1][1]:
                log(f"WARN {source['source_id']}: {provider} failed; trying fallback {fallback_provider}")

    raise RuntimeError(" / ".join(errors))


def fetch_source_rows_once(
    source: dict[str, str],
    *,
    timeout: int,
    retries: int,
    sleep_seconds: float,
    fetched_at: str,
) -> list[dict[str, str]]:
    provider = source["provider"]
    if provider == "manual":
        return []
    if provider == "yahoo_chart":
        period2 = int(datetime.now(tz=timezone.utc).timestamp())
        url = YAHOO_CHART_URL.format(symbol=quote(source["symbol"], safe=""), period2=period2)
        raw_text = decode_bytes(
            fetch_bytes(url, timeout=timeout, retries=retries, sleep_seconds=sleep_seconds)
        )
        return normalize_yahoo_chart_json(raw_text, source, fetched_at)
    if provider == "stooq_daily":
        url = STOOQ_CSV_URL.format(symbol=quote(source["symbol"], safe=""))
        raw_text = decode_bytes(
            fetch_bytes(url, timeout=timeout, retries=retries, sleep_seconds=sleep_seconds)
        )
        return normalize_stooq_csv(raw_text, source, fetched_at)
    if provider == "nikkei_official_daily":
        raw_text = decode_bytes(
            fetch_bytes(NIKKEI_DAILY_CSV_URL, timeout=timeout, retries=retries, sleep_seconds=sleep_seconds)
        )
        return normalize_nikkei_daily_csv(raw_text, source, fetched_at)
    raise ValueError(f"Unsupported provider: {provider}")


def close_return(rows: list[dict[str, str]], lookback: int) -> str:
    clean_rows = [row for row in rows if row.get("close")]
    if len(clean_rows) <= lookback:
        return ""
    last_close = to_float(clean_rows[-1]["close"])
    base_close = to_float(clean_rows[-1 - lookback]["close"])
    if base_close == 0:
        return ""
    return number((last_close / base_close - 1) * 100)


def volume_ratio_20d(rows: list[dict[str, str]]) -> str:
    clean_rows = [row for row in rows if row.get("volume")]
    if len(clean_rows) < 21:
        return ""
    last_volume = to_float(clean_rows[-1]["volume"])
    previous = [to_float(row["volume"]) for row in clean_rows[-21:-1]]
    average = sum(previous) / len(previous)
    if average <= 0:
        return ""
    return number(last_volume / average)


def feature_row(
    *,
    feature_id: str,
    feature_name: str,
    target_id: str,
    value: str,
    as_of_date: str,
    source_file: str,
    fetched_at: str,
) -> dict[str, str]:
    return {
        "feature_id": feature_id,
        "feature_name": feature_name,
        "target_id": target_id,
        "feature_value_num": value,
        "feature_value_text": "",
        "feature_value_category": "",
        "as_of_date": as_of_date,
        "source_type": "market_api",
        "source_file": source_file,
        "fetched_at": fetched_at,
    }


def build_feature_rows(source: dict[str, str], rows: list[dict[str, str]], rel_output_path: str) -> list[dict[str, str]]:
    clean_rows = [row for row in rows if row.get("date") and row.get("close")]
    if not clean_rows:
        return []
    last = clean_rows[-1]
    fetched_at = last.get("fetched_at", now_iso())
    as_of_date = last["date"]
    target_id = source.get("target_id", "")
    feature_rows = []

    if target_id:
        for feature_id, feature_name, value in (
            ("feat_target_return_1d", "target_return_1d", close_return(clean_rows, 1)),
            ("feat_target_return_5d", "target_return_5d", close_return(clean_rows, 5)),
            ("feat_volume_ratio_20d", "volume_ratio_20d", volume_ratio_20d(clean_rows)),
        ):
            if value:
                feature_rows.append(
                    feature_row(
                        feature_id=feature_id,
                        feature_name=feature_name,
                        target_id=target_id,
                        value=value,
                        as_of_date=as_of_date,
                        source_file=rel_output_path,
                        fetched_at=fetched_at,
                    )
                )

    global_feature = GLOBAL_RETURN_FEATURES.get(source["source_id"])
    if global_feature:
        value = close_return(clean_rows, 1)
        if value:
            feature_rows.append(
                feature_row(
                    feature_id=global_feature[0],
                    feature_name=global_feature[1],
                    target_id="",
                    value=value,
                    as_of_date=as_of_date,
                    source_file=rel_output_path,
                    fetched_at=fetched_at,
                )
            )
    return feature_rows


def select_sources(args: argparse.Namespace) -> list[dict[str, str]]:
    if args.source_id:
        sources = read_rows("market_data_sources")
        allowed = set(args.source_id)
        sources = [source for source in sources if source["source_id"] in allowed]
    else:
        sources = active_rows("market_data_sources")
    if args.max_sources > 0:
        sources = sources[: args.max_sources]
    return sources


def main() -> int:
    args = parse_args()
    repo_root = Path(args.repo_root).resolve()
    status_path = repo_root / "runtime" / "update_market_data_status.json"
    fetched_at = now_iso()

    try:
        sources = select_sources(args)
        if not sources:
            raise ValueError("activeな market_data_sources がありません。先に scripts/init_data.py を実行してください。")

        successes = []
        skipped = []
        failures = []
        feature_rows = []

        for source in sources:
            if source["provider"] == "manual":
                skipped.append({"source_id": source["source_id"], "reason": "manual provider"})
                continue

            output_path = output_path_for_source(repo_root, source)
            rel_output_path = str(output_path.relative_to(repo_root))
            log(f"fetching {source['source_id']} via {source['provider']} ({source['symbol']})")

            try:
                rows = fetch_source_rows(
                    source,
                    timeout=args.timeout,
                    retries=args.retries,
                    sleep_seconds=args.sleep_seconds,
                    fetched_at=fetched_at,
                )
                changed = write_text_if_changed(output_path, csv_text(rows, PRICE_FIELDNAMES))
                source_feature_rows = build_feature_rows(source, rows, rel_output_path)
                feature_rows.extend(source_feature_rows)
                successes.append(
                    {
                        "source_id": source["source_id"],
                        "rows": len(rows),
                        "features": len(source_feature_rows),
                        "changed": changed,
                        "output": rel_output_path,
                        "fallback": False,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                existing_rows = read_csv_rows(output_path)
                if existing_rows:
                    source_feature_rows = build_feature_rows(source, existing_rows, rel_output_path)
                    feature_rows.extend(source_feature_rows)
                    successes.append(
                        {
                            "source_id": source["source_id"],
                            "rows": len(existing_rows),
                            "features": len(source_feature_rows),
                            "changed": False,
                            "output": rel_output_path,
                            "fallback": True,
                        }
                    )
                    failures.append({"source_id": source["source_id"], "error": str(exc), "reused_existing": True})
                    log(f"WARN {source['source_id']}: fetch failed; reused existing CSV ({exc})")
                else:
                    failures.append({"source_id": source["source_id"], "error": str(exc), "reused_existing": False})
                    log(f"ERROR {source['source_id']}: {exc}")

        fetchable_count = len([source for source in sources if source["provider"] != "manual"])
        success_ratio = len(successes) / fetchable_count if fetchable_count else 1.0
        if feature_rows:
            upsert_rows("latest_market_features", feature_rows, ["feature_id", "target_id"], replace=True)

        ok = success_ratio >= args.min_success_ratio and bool(successes or skipped)
        status = {
            "ok": ok,
            "fetched_at": fetched_at,
            "sources_requested": len(sources),
            "fetchable_sources": fetchable_count,
            "sources_succeeded_or_reused": len(successes),
            "sources_skipped": len(skipped),
            "sources_failed": len([failure for failure in failures if not failure["reused_existing"]]),
            "success_ratio": round(success_ratio, 6),
            "features_upserted": len(feature_rows),
            "successes": successes,
            "skipped": skipped,
            "failures": failures,
        }
        write_status(status_path, status)
        log(
            f"market data success_ratio={success_ratio:.3f} "
            f"features={len(feature_rows)} failures={len(failures)}"
        )
        return 0 if ok else 1
    except Exception as exc:  # noqa: BLE001
        write_status(status_path, {"ok": False, "fetched_at": fetched_at, "error": str(exc)})
        log(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
