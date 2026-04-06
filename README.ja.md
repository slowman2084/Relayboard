# Relayboard

[English](README.md) | [简体中文](README.zh-CN.md) | 日本語

複数の AI エージェントを複数プロジェクトで見守るための、ローカルファーストな Kanban ボードです。

Relayboard は、ネイティブ hooks、wrapper イベント、ローカル snapshot をひとつの落ち着いたワークフローボードにまとめ、次の 4 つをすばやく把握できるようにします。

- いま実行中のタスクは何か
- 自分の入力待ちのタスクは何か
- 失敗した、またはリスクがありそうなタスクは何か
- 静かに止まったままのタスクは何か

クラウド同期はありません。リモートの control plane もありません。常駐 daemon も必須ではありません。すべては確認可能なローカルファイルに保存されます。

現在のバージョン: `0.1.0`  
リリースノート: [CHANGELOG.md](CHANGELOG.md)  
アーキテクチャ: [ARCHITECTURE.md](ARCHITECTURE.md)  
クイックスタート: [QUICKSTART.md](QUICKSTART.md)  
コントリビュート: [CONTRIBUTING.md](CONTRIBUTING.md)  
ライセンス: [LICENSE](LICENSE)

## Relayboard が目指すもの

5 個、10 個とエージェントのセッションが増えてくると、難しいのは起動することではなく、状態を読みやすく保つことです。

Relayboard は 5 本のワークフローレーンで、それらを 1 枚のボードにまとめます。

- `要確認`
- `再開待ち`
- `進行中`
- `あなたの対応待ち`
- `最近終了`

既定では静かに保ちつつ、リスクを先に見せ、人と AI の handoff を見失わないことを重視しています。

## 現在できること

- `codex-cli`、`claude-code`、`codebuddy-ide` に対する検証済みユーザースコープ hook インストール
- `scripts/run_with_event.py` による wrapper ベースのライフサイクル取得
- `scripts/bin/codexw` と `scripts/bin/claudew` による日常用ランチャー
- `scripts/hook_event_bridge.py` によるネイティブ hook ブリッジ
- `data/snapshot.json` へのローカル snapshot 出力
- `data/hook_status.json` による live hook / install 状態表示
- 実データを汚さない native hook の dry-run 検証
- UI 上でのテーマ切り替えと言語切り替え

## すぐに始める

1 つ目のターミナルで:

```bash
source shell/agents-whiteboard.zsh
python3 scripts/serve.py
```

2 つ目のターミナルで:

```bash
source shell/agents-whiteboard.zsh
TASK_TITLE="Codex smoke task" codexw --help
```

そのあと [http://127.0.0.1:8421](http://127.0.0.1:8421) を開いてください。

zsh ではなく bash を使う場合:

```bash
source shell/agents-whiteboard.bash
```

## 仕組み

```text
launcher / wrapper / native hooks
  -> data/events.ndjson
  -> scripts/generate_snapshot.py
  -> data/snapshot.json
  -> data/hook_status.json
  -> static local board
```

このボードは、信頼されて初めて価値を持ちます。そのため、アーキテクチャは意図的に地味で単純です。

- ローカルファイル
- 追記専用のイベントログ
- snapshot の atomic write
- 明示的なワークフロールール
- クラウド依存なし

## サポートしているツール

### 検証済みの live ユーザースコープインストール

- `codex-cli`
- `claude-code`
- `codebuddy-ide`

### 安全な手動 / プロジェクトローカル経路

- `cursor`
- `codebuddy-cli`

### Wrapper によるフォールバック

`scripts/run_with_event.py` 経由で起動できるものは、ネイティブ hook がまだ十分に検証されていなくても、Relayboard にライフサイクルイベントを送れます。

## よく使うコマンド

ローカルボードを起動する:

```bash
python3 scripts/serve.py
```

単発イベントを追加する:

```bash
python3 scripts/emit_event.py \
  --tool codex-cli \
  --project-path "$PWD" \
  --task-title "Verify hook emission" \
  --status doing \
  --progress-text "Manual smoke test event"
```

実コマンドを wrapper してボードを自動更新する:

```bash
python3 scripts/run_with_event.py \
  --tool codex-cli \
  --task-title "Wrapper smoke" \
  --project-path "$PWD" \
  -- echo "hello from wrapper"
```

ツールごとの capability metadata を確認する:

```bash
python3 scripts/install_hooks.py emit-capabilities codex-cli
python3 scripts/install_hooks.py emit-capabilities claude-code
python3 scripts/install_hooks.py emit-capabilities cursor
python3 scripts/install_hooks.py emit-capabilities codebuddy-ide
python3 scripts/install_hooks.py emit-capabilities codebuddy-cli
```

ネイティブ hook の starter wiring を生成する:

```bash
python3 scripts/install_hooks.py render-template codex-cli
```

ローカル example config を書き出す:

```bash
python3 scripts/install_hooks.py write-example codex-cli
python3 scripts/install_hooks.py write-example claude-code
python3 scripts/install_hooks.py write-example cursor
python3 scripts/install_hooks.py write-example codebuddy-ide
python3 scripts/install_hooks.py write-example codebuddy-cli
```

検証済みの live hooks をインストールする:

```bash
python3 scripts/install_hooks.py install-user codex-cli
python3 scripts/install_hooks.py install-user claude-code
python3 scripts/install_hooks.py install-user codebuddy-ide
```

dry-run hook 検証を実行する:

```bash
python3 scripts/dry_run_hooks.py --tool codex-cli
python3 scripts/dry_run_hooks.py --tool claude-code
python3 scripts/dry_run_hooks.py --tool cursor
python3 scripts/dry_run_hooks.py --tool codebuddy-ide
python3 scripts/dry_run_hooks.py --tool codebuddy-cli
```

## プロジェクト構成

```text
relayboard/
├── web/                  UI
├── data/                 ローカルイベントログと snapshot
├── scripts/              emitter、wrapper、installer、server
│   ├── bin/              日常用ランチャー: codexw / claudew
│   └── examples/         wrapper の例
├── shell/                shell 統合用スニペット
├── tests/                snapshot / installer / emitter テスト
├── QUICKSTART.md
├── ARCHITECTURE.md
├── SUPPORT_MATRIX.md
├── CHANGELOG.md
└── VERSION
```

## セーフティモデル

自動設定パッチの適用範囲は、意図的にかなり限定しています。

- ロールバックが安全だと分かっているツールにだけ、検証済みのユーザースコープ自動インストールを提供します
- それ以外は `detect -> guide -> render -> dry-run` に留めます
- ネイティブ hooks が不確かな場合は、wrapper capture を正直なフォールバックとして維持します

詳細は [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md) を参照してください。

## テスト

テストスイートを実行する:

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

## デモ状態のリセット

smoke test のデータでボードが散らかったら、整えたベースラインへ戻せます。

```bash
python3 scripts/reset_demo_state.py
```
