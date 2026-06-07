# ii-ai-forecast-league

ii-ai-forecast-league は、複数の戦略を持つAI予測チームが同じ市場予測イベントに参加し、翌日のダミー実績と照合してスコアリングするローカル向けの投資予測コンペ型ツールです。

最初の実装は CSV + Python スクリプト + Markdown レポートだけで動きます。外部API、Webアプリ、DB、Google Sheets、YAML は使いません。

## このツールがやること

- 予測対象マスタから日次の予測イベントを作成します。
- 8つのAI予測チームが、戦略ごとの簡易ルールでダミー予測を作ります。
- 予測時点で各AIが見ていた説明変数を縦持ちCSVに保存します。
- 翌日実績に相当するダミー結果を作ります。
- 方向、変動幅、予想レンジ、影響範囲、確信度に基づいて採点します。
- AIチームごとのランキングを作ります。
- 日次予測ボード、結果レビュー、リーダーボードを Markdown で出力します。

## このツールがやらないこと

- 自動売買はしません。
- 投資助言サービスではありません。
- 金銭賭博はしません。
- 外部ユーザーがAIチームへ金銭を賭ける機能は実装しません。
- 初期実装では本物の株価API、ニュースAPI、SNS API、LLM API は呼びません。

## セットアップ

Python 3.11 以上を使ってください。

```bash
python --version
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

初期実装は標準ライブラリだけで動くため、`requirements.txt` に必須外部パッケージはありません。

## 実行順序

プロジェクトルートから次の順に実行します。

```bash
python scripts/init_data.py
python scripts/update_market_data.py
python scripts/create_daily_events.py
python scripts/run_ai_predictions.py
python scripts/settle_outcomes.py
python scripts/score_ai_predictions.py
python scripts/update_ai_leaderboard.py
python scripts/generate_reports.py
```

任意で、特徴量のプレビューまたは予測後の特徴量補完を実行できます。

```bash
python scripts/collect_features.py
```

`update_market_data.py` は外部データ取得を行うため、通信できない環境では失敗することがあります。市場データが取得できない場合でも、予測フローは従来どおりダミー特徴量へフォールバックします。

## ディレクトリ構成

```text
.
├── data/
│   ├── master/
│   ├── events/
│   ├── predictions/
│   ├── outcomes/
│   └── game/
├── prompts/
├── reports/
├── scripts/
├── README.md
└── requirements.txt
```

## CSVテーブル

| ファイル | 役割 |
| --- | --- |
| `data/master/targets.csv` | 予測対象マスタ。銘柄、指数、テーマなどを統合して扱います。 |
| `data/master/ai_agents.csv` | AI予測チームのマスタです。 |
| `data/master/ai_strategy_profiles.csv` | AIチームごとの戦略、参照特徴量、プロンプトパスを管理します。 |
| `data/master/feature_catalog.csv` | 説明変数の辞書です。特徴量はカラム追加ではなく縦持ちで管理します。 |
| `data/master/market_data_sources.csv` | 市場データ取得ソースの設定です。provider、symbol、fallback、出力先をCSVで管理します。 |
| `data/events/prediction_events.csv` | 日次の予測イベントです。 |
| `data/events/world_events.csv` | 世界情勢や材料イベントのメモです。初期値はダミーです。 |
| `data/events/market_regimes.csv` | 日次の相場環境です。 |
| `data/predictions/ai_predictions.csv` | AIごとの予測結果です。 |
| `data/predictions/prediction_feature_values.csv` | 予測時点でAIが見ていた説明変数のスナップショットです。 |
| `data/market/prices/*.csv` | 取得した市場データを正規化した日足CSVです。 |
| `data/market/features/latest_market_features.csv` | 市場データから生成した最新特徴量です。予測時点の特徴量生成で優先利用します。 |
| `data/outcomes/actual_outcomes.csv` | 翌日実績に相当するダミー結果です。 |
| `data/outcomes/ai_prediction_scores.csv` | AI予測ごとの採点結果です。 |
| `data/outcomes/ai_leaderboards.csv` | AIチーム別ランキングです。 |
| `data/game/team_support_points.csv` | 将来の内部応援ポイント用テーブルです。金銭賭博ではありません。 |

## AIチーム一覧

| AIチーム | 戦略 |
| --- | --- |
| Macro Hawk | 金利、為替、VIX、主要指数を重視します。 |
| Theme Hunter | テーマ熱量、資金流入、SNS言及、出来高を重視します。 |
| News Reactor | 直近24時間のニュース、決算、政策、地政学材料を重視します。 |
| Technical Trader | 価格、出来高、短期リターンを重視します。 |
| Mean Reverter | 急騰後の反落、急落後の反発を重視します。 |
| Momentum Rider | 短期トレンドと出来高の順張りを重視します。 |
| Risk Manager | 地政学リスク、VIX上昇、金利上昇を警戒します。 |
| Contrarian | 多数派や過熱テーマの反対側を検討します。 |

## スコアリングロジック

合計点は `direction_score + magnitude_score + range_score + scope_score + confidence_penalty` で計算します。0点未満にはしません。

| 項目 | ルール |
| --- | --- |
| `direction_score` | 予測方向が実績方向と一致したら50点。`flat` は実績変動率の絶対値が0.3%未満なら一致です。 |
| `magnitude_score` | `max(0, 30 - abs(expected_change_pct - actual_change_pct) * 10)` |
| `range_score` | 実績変動率が予測レンジ内なら10点、それ以外は0点です。 |
| `scope_score` | 初期実装では10点固定です。将来、セクター変化率や市場変化率で拡張します。 |
| `confidence_penalty` | 方向を外し、確信度80以上なら-10点、60以上なら-5点です。 |

## データ取得設計

データ取得は、`ganase/stock_market_index` の試行実装をベースにしています。考え方は次の通りです。

- 取得ソースは `data/master/market_data_sources.csv` にCSVで定義します。
- 各ソースから取得したOHLCVを `data/market/prices/<source_id>.csv` に保存します。
- 価格CSVから `target_return_1d`、`target_return_5d`、`volume_ratio_20d`、`nikkei_return_1d` などを作り、`data/market/features/latest_market_features.csv` に保存します。
- `run_ai_predictions.py` は、最新市場特徴量が存在すればそれを優先し、存在しない特徴量はダミー値に戻します。
- 取得ステータスは `runtime/update_market_data_status.json` に保存します。`runtime/` はGit管理しません。

現在の初期設定では、実取得確認済みの `source_nikkei225` だけを active にしています。日経平均は日経公式CSVから取得し、`nikkei_return_1d` に使います。

NVDA、SOX、NASDAQ は候補ソースとして `market_data_sources.csv` に残していますが、初期状態では inactive です。この環境での検証では Yahoo chart が `429 Too Many Requests`、Stooq がブラウザ検証ページを返したため、安定ソースを確認してから有効化する方針です。

実行例:

```bash
python scripts/update_market_data.py
python scripts/update_market_data.py --source-id source_nikkei225
```

US系ソースを試す場合は、`data/master/market_data_sources.csv` の `is_active` を `true` にするか、`--source-id` で個別指定してください。

## レポート

`python scripts/generate_reports.py` を実行すると、次の Markdown が作成されます。

- `reports/daily_prediction_board.md`
- `reports/daily_result_review.md`
- `reports/ai_leaderboard.md`

## 今後の拡張案

- 実際の株価APIとの連携
- ニュースAPIとの連携
- SNS/X/Reddit の言及数取得
- Google Trends 取得
- LLM API による実予測
- GitHub Actions による毎日自動実行
- Streamlit などによる可視化
- Power BI / Tableau 用CSV出力
- AIごとのプロンプト改善履歴
- 相場環境ごとの得意不得意分析
- ユーザー自身の売買ログとの接続

## 注意

このリポジトリの初期データ、予測、実績、スコアはすべてダミーです。実投資判断には使わず、予測コンペ構造とデータ設計を検証するためのMVPとして扱ってください。
