from __future__ import annotations

from datetime import date

from common import ensure_all_csvs, next_business_day, now_ts, today_iso, upsert_rows


TARGETS = [
    {
        "target_id": "target_nvda",
        "target_type": "stock",
        "target_name": "NVIDIA",
        "ticker": "NVDA",
        "market": "US",
        "region": "US",
        "sector": "semiconductor",
        "theme": "AI_CAPEX",
        "currency": "USD",
        "description": "AI計算需要と半導体設備投資を代表する大型株。",
        "is_active": True,
    },
    {
        "target_id": "target_sox",
        "target_type": "index",
        "target_name": "SOX Index",
        "ticker": "SOX",
        "market": "US",
        "region": "US",
        "sector": "semiconductor",
        "theme": "AI_CAPEX",
        "currency": "USD",
        "description": "米国半導体株のセンチメントを測る指数。",
        "is_active": True,
    },
    {
        "target_id": "target_ai_capex",
        "target_type": "theme",
        "target_name": "AI CAPEX",
        "ticker": "",
        "market": "Global",
        "region": "Global",
        "sector": "AI infrastructure",
        "theme": "AI_CAPEX",
        "currency": "",
        "description": "AIデータセンター、GPU、電力、冷却を含む設備投資テーマ。",
        "is_active": True,
    },
    {
        "target_id": "target_jp_defense",
        "target_type": "theme",
        "target_name": "Japan Defense",
        "ticker": "",
        "market": "JP",
        "region": "JP",
        "sector": "defense",
        "theme": "defense",
        "currency": "JPY",
        "description": "日本の防衛、宇宙、レーダー、重工関連テーマ。",
        "is_active": True,
    },
]

AI_AGENTS = [
    {
        "ai_agent_id": "agent_macro_hawk",
        "ai_agent_name": "Macro Hawk",
        "strategy_profile_id": "strategy_macro_hawk",
        "model_name": "dummy-rule-v1",
        "temperature": "0.2",
        "is_active": True,
        "description": "金利、VIX、為替、主要指数を重視するマクロ型AI。",
    },
    {
        "ai_agent_id": "agent_theme_hunter",
        "ai_agent_name": "Theme Hunter",
        "strategy_profile_id": "strategy_theme_hunter",
        "model_name": "dummy-rule-v1",
        "temperature": "0.4",
        "is_active": True,
        "description": "テーマ熱量と資金流入を重視するテーマ探索AI。",
    },
    {
        "ai_agent_id": "agent_news_reactor",
        "ai_agent_name": "News Reactor",
        "strategy_profile_id": "strategy_news_reactor",
        "model_name": "dummy-rule-v1",
        "temperature": "0.5",
        "is_active": True,
        "description": "直近ニュースやイベント材料への反応を重視するAI。",
    },
    {
        "ai_agent_id": "agent_technical_trader",
        "ai_agent_name": "Technical Trader",
        "strategy_profile_id": "strategy_technical_trader",
        "model_name": "dummy-rule-v1",
        "temperature": "0.3",
        "is_active": True,
        "description": "価格、出来高、短期リターンを重視するテクニカルAI。",
    },
    {
        "ai_agent_id": "agent_mean_reverter",
        "ai_agent_name": "Mean Reverter",
        "strategy_profile_id": "strategy_mean_reverter",
        "model_name": "dummy-rule-v1",
        "temperature": "0.35",
        "is_active": True,
        "description": "短期的な行き過ぎの反動を狙う逆張りAI。",
    },
    {
        "ai_agent_id": "agent_momentum_rider",
        "ai_agent_name": "Momentum Rider",
        "strategy_profile_id": "strategy_momentum_rider",
        "model_name": "dummy-rule-v1",
        "temperature": "0.35",
        "is_active": True,
        "description": "短期トレンドと出来高を追う順張りAI。",
    },
    {
        "ai_agent_id": "agent_risk_manager",
        "ai_agent_name": "Risk Manager",
        "strategy_profile_id": "strategy_risk_manager",
        "model_name": "dummy-rule-v1",
        "temperature": "0.2",
        "is_active": True,
        "description": "損失回避を重視し、地政学リスクやVIX上昇を警戒するAI。",
    },
    {
        "ai_agent_id": "agent_contrarian",
        "ai_agent_name": "Contrarian",
        "strategy_profile_id": "strategy_contrarian",
        "model_name": "dummy-rule-v1",
        "temperature": "0.7",
        "is_active": True,
        "description": "多数派や過熱テーマの反対側を検討するAI。",
    },
]

STRATEGY_PROFILES = [
    {
        "strategy_profile_id": "strategy_macro_hawk",
        "strategy_name": "Macro Hawk",
        "strategy_type": "macro",
        "time_horizon": "1d",
        "risk_attitude": "balanced",
        "primary_features": "feat_us10y_change|feat_jp10y_change|feat_usd_jpy_change|feat_vix_change|feat_nasdaq_return_1d",
        "ignore_features": "feat_reddit_mentions_24h",
        "decision_rules": "金利低下とVIX低下をリスクオン、金利上昇とVIX上昇をリスクオフとして扱う。",
        "prompt_template_path": "prompts/macro_hawk.md",
    },
    {
        "strategy_profile_id": "strategy_theme_hunter",
        "strategy_name": "Theme Hunter",
        "strategy_type": "theme",
        "time_horizon": "1d",
        "risk_attitude": "growth",
        "primary_features": "feat_theme_heat_score|feat_sector_rotation_score|feat_news_count_24h|feat_x_mentions_24h|feat_volume_ratio_20d",
        "ignore_features": "feat_jp10y_change",
        "decision_rules": "テーマ熱量、ニュース量、SNS言及、出来高増加が重なると強気に傾ける。",
        "prompt_template_path": "prompts/theme_hunter.md",
    },
    {
        "strategy_profile_id": "strategy_news_reactor",
        "strategy_name": "News Reactor",
        "strategy_type": "news",
        "time_horizon": "1d",
        "risk_attitude": "opportunistic",
        "primary_features": "feat_news_count_24h|feat_positive_news_ratio|feat_geopolitical_risk_score|feat_earnings_nearby_flag",
        "ignore_features": "feat_target_return_5d",
        "decision_rules": "ポジティブニュース比率を中心に、イベント材料の方向感へ素早く反応する。",
        "prompt_template_path": "prompts/news_reactor.md",
    },
    {
        "strategy_profile_id": "strategy_technical_trader",
        "strategy_name": "Technical Trader",
        "strategy_type": "technical",
        "time_horizon": "1d",
        "risk_attitude": "balanced",
        "primary_features": "feat_target_return_1d|feat_target_return_5d|feat_volume_ratio_20d|feat_sox_return_1d|feat_nikkei_return_1d",
        "ignore_features": "feat_geopolitical_risk_score",
        "decision_rules": "短期リターンと出来高比率が同方向なら、その値動きを重視する。",
        "prompt_template_path": "prompts/technical_trader.md",
    },
    {
        "strategy_profile_id": "strategy_mean_reverter",
        "strategy_name": "Mean Reverter",
        "strategy_type": "mean_reversion",
        "time_horizon": "1d",
        "risk_attitude": "defensive",
        "primary_features": "feat_target_return_1d|feat_target_return_5d|feat_volume_ratio_20d|feat_vix_change",
        "ignore_features": "feat_x_mentions_24h|feat_reddit_mentions_24h",
        "decision_rules": "短期急騰後は反落、短期急落後は反発を優先して見る。",
        "prompt_template_path": "prompts/mean_reverter.md",
    },
    {
        "strategy_profile_id": "strategy_momentum_rider",
        "strategy_name": "Momentum Rider",
        "strategy_type": "momentum",
        "time_horizon": "1d",
        "risk_attitude": "growth",
        "primary_features": "feat_target_return_1d|feat_target_return_5d|feat_volume_ratio_20d|feat_theme_heat_score|feat_sector_rotation_score",
        "ignore_features": "feat_us10y_change",
        "decision_rules": "短期トレンド、出来高、テーマ熱量が同方向なら順張りする。",
        "prompt_template_path": "prompts/momentum_rider.md",
    },
    {
        "strategy_profile_id": "strategy_risk_manager",
        "strategy_name": "Risk Manager",
        "strategy_type": "risk",
        "time_horizon": "1d",
        "risk_attitude": "defensive",
        "primary_features": "feat_geopolitical_risk_score|feat_vix_change|feat_us10y_change|feat_nasdaq_return_1d|feat_sox_return_1d",
        "ignore_features": "feat_theme_heat_score|feat_x_mentions_24h",
        "decision_rules": "地政学リスク、VIX上昇、金利上昇、指数悪化を強く警戒する。",
        "prompt_template_path": "prompts/risk_manager.md",
    },
    {
        "strategy_profile_id": "strategy_contrarian",
        "strategy_name": "Contrarian",
        "strategy_type": "contrarian",
        "time_horizon": "1d",
        "risk_attitude": "skeptical",
        "primary_features": "feat_theme_heat_score|feat_positive_news_ratio|feat_target_return_5d|feat_volume_ratio_20d|feat_vix_change",
        "ignore_features": "",
        "decision_rules": "多数派が強く傾いたとき、過熱や楽観の行き過ぎを疑う。",
        "prompt_template_path": "prompts/contrarian.md",
    },
]

FEATURE_CATALOG = [
    ("feat_target_return_1d", "target_return_1d", "price", "number", "対象の前日リターン。"),
    ("feat_target_return_5d", "target_return_5d", "price", "number", "対象の5日リターン。"),
    ("feat_volume_ratio_20d", "volume_ratio_20d", "price", "number", "20日平均に対する出来高比率。"),
    ("feat_us10y_change", "us10y_change", "macro", "number", "米10年金利の変化幅。"),
    ("feat_jp10y_change", "jp10y_change", "macro", "number", "日本10年金利の変化幅。"),
    ("feat_usd_jpy_change", "usd_jpy_change", "macro", "number", "ドル円の前日比。"),
    ("feat_vix_change", "vix_change", "macro", "number", "VIX指数の変化幅。"),
    ("feat_nasdaq_return_1d", "nasdaq_return_1d", "market", "number", "NASDAQの前日リターン。"),
    ("feat_sox_return_1d", "sox_return_1d", "market", "number", "SOX指数の前日リターン。"),
    ("feat_nikkei_return_1d", "nikkei_return_1d", "market", "number", "日経平均の前日リターン。"),
    ("feat_news_count_24h", "news_count_24h", "news", "number", "直近24時間の関連ニュース件数。"),
    ("feat_positive_news_ratio", "positive_news_ratio", "news", "number", "関連ニュースのポジティブ比率。"),
    ("feat_x_mentions_24h", "x_mentions_24h", "sns", "number", "Xでの直近24時間言及数。"),
    ("feat_reddit_mentions_24h", "reddit_mentions_24h", "sns", "number", "Redditでの直近24時間言及数。"),
    ("feat_geopolitical_risk_score", "geopolitical_risk_score", "event", "number", "地政学リスクのダミースコア。"),
    ("feat_earnings_nearby_flag", "earnings_nearby_flag", "event", "boolean", "決算接近日ならtrue。"),
    ("feat_sector_rotation_score", "sector_rotation_score", "flow", "number", "セクター資金回転のダミースコア。"),
    ("feat_theme_heat_score", "theme_heat_score", "theme", "number", "テーマ熱量のダミースコア。"),
]


def main() -> None:
    try:
        ensure_all_csvs()
        today = today_iso()
        target_day = next_business_day(date.today()).isoformat()

        upsert_rows("targets", TARGETS, ["target_id"], replace=True)
        upsert_rows("ai_agents", AI_AGENTS, ["ai_agent_id"], replace=True)
        upsert_rows("ai_strategy_profiles", STRATEGY_PROFILES, ["strategy_profile_id"], replace=True)
        upsert_rows(
            "feature_catalog",
            [
                {
                    "feature_id": feature_id,
                    "feature_name": feature_name,
                    "feature_group": feature_group,
                    "data_type": data_type,
                    "description": description,
                }
                for feature_id, feature_name, feature_group, data_type, description in FEATURE_CATALOG
            ],
            ["feature_id"],
            replace=True,
        )
        upsert_rows(
            "world_events",
            [
                {
                    "world_event_id": f"world_{today}_risk_watch",
                    "event_datetime": now_ts(),
                    "event_type": "macro",
                    "region_scope": "Global",
                    "headline": "主要中銀の金利見通しを市場が再評価",
                    "summary": "金利、為替、グロース株の感応度を確認するためのダミー材料。",
                    "severity_score": "45",
                    "market_direction_hint": "neutral",
                    "source_url": "",
                },
                {
                    "world_event_id": f"world_{today}_ai_capex",
                    "event_datetime": now_ts(),
                    "event_type": "technology",
                    "region_scope": "US",
                    "headline": "AIインフラ投資への関心が継続",
                    "summary": "半導体、電力、冷却関連テーマの熱量を表すダミー材料。",
                    "severity_score": "60",
                    "market_direction_hint": "risk_on",
                    "source_url": "",
                },
                {
                    "world_event_id": f"world_{today}_geopolitics",
                    "event_datetime": now_ts(),
                    "event_type": "geopolitics",
                    "region_scope": "Global",
                    "headline": "地政学リスクの見出しが増加",
                    "summary": "Risk Managerが警戒するためのダミー材料。",
                    "severity_score": "55",
                    "market_direction_hint": "risk_off",
                    "source_url": "",
                },
            ],
            ["world_event_id"],
            replace=True,
        )
        upsert_rows(
            "market_regimes",
            [
                {
                    "regime_id": f"regime_{today}",
                    "date": today,
                    "risk_mode": "neutral",
                    "rate_mode": "stable",
                    "volatility_mode": "normal",
                    "sector_rotation": "AI_CAPEX and defense themes are being watched",
                    "macro_summary": f"{target_day}向けの初期ダミー相場環境。",
                }
            ],
            ["regime_id"],
            replace=True,
        )

        print("初期データを作成しました。")
        print("次に python scripts/create_daily_events.py を実行してください。")
    except Exception as exc:
        raise SystemExit(f"初期化に失敗しました: {exc}") from exc


if __name__ == "__main__":
    main()
