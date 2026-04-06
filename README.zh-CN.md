# Relayboard

[English](README.md) | 简体中文 | [日本語](README.ja.md)

一个本地优先的 Kanban 看板，用来监督多个 AI 代理在不同项目中的工作。

Relayboard 会把原生 hooks、wrapper 事件、本地 transcript / 日志，以及本地快照整理成一块安静清晰的工作流白板，帮你快速回答四个问题：

- 现在有哪些任务正在运行？
- 哪些任务在等我接手？
- 哪些任务失败了，或者看起来有风险？
- 哪些任务已经悄悄沉寂下来了？

没有云同步。没有远程控制面。没有必须常驻的 daemon。所有数据都保存在你可以直接检查的本地文件里。

当前版本：`0.1.1`
更新记录：[CHANGELOG.md](CHANGELOG.md)  
架构说明：[ARCHITECTURE.md](ARCHITECTURE.md)  
快速开始：[QUICKSTART.md](QUICKSTART.md)  
贡献指南：[CONTRIBUTING.md](CONTRIBUTING.md)  
许可证：[LICENSE](LICENSE)

## 为什么是 Relayboard

当你同时开着五个、十个代理会话时，最难的已经不是“怎么启动”，而是“怎么把状态看清楚”。

Relayboard 用五条工作流泳道，把这些状态放到同一块板上：

- `需要关注`
- `待继续`
- `进行中`
- `待你处理`
- `最近结束`

它的设计目标是默认保持安静，优先暴露风险，并且让人与 AI 之间的交接始终可见。

## 当前已经可用的能力

- 已验证的用户级 hook 安装：`codex-cli`、`claude-code`、`codebuddy-ide`
- 基于 wrapper 的生命周期采集：`scripts/run_with_event.py`
- 日常启动器：`scripts/bin/codexw` 和 `scripts/bin/claudew`
- 只观察、不干预的原生 hook 采集：`scripts/hook_event_async.py` 和 `scripts/hook_event_bridge.py`
- 基于 transcript / 日志的派生事件采集：`scripts/collect_log_events.py`
- 本地快照输出：`data/snapshot.json`
- 实时 hook / 安装状态：`data/hook_status.json`
- 日志采集游标和来源状态：`data/source_cursors.json`、`data/source_status.json`
- 不污染真实数据的原生 hook dry-run 验证
- UI 中的主题和语言切换

## 快速开始

在一个终端里：

```bash
source shell/agents-whiteboard.zsh
python3 scripts/serve.py
```

在另一个终端里：

```bash
source shell/agents-whiteboard.zsh
TASK_TITLE="Codex smoke task" codexw --help
```

然后打开 [http://127.0.0.1:8421](http://127.0.0.1:8421)。

如果你用的是 bash，而不是 zsh：

```bash
source shell/agents-whiteboard.bash
```

## 工作原理

```text
launcher / wrapper / native hooks
tool transcripts / debug logs
  -> data/events.ndjson
  -> data/derived_events.ndjson
  -> scripts/collect_log_events.py
  -> scripts/generate_snapshot.py
  -> data/snapshot.json
  -> data/hook_status.json
  -> static local board
```

这块白板只有在“大家愿意相信它”的前提下才有价值，所以整体架构故意保持朴素：

- 本地文件
- 追加写事件日志
- 原子化快照写入
- 显式的工作流规则
- 没有云依赖

## Hook 安全边界

Relayboard 的 hooks 默认只做观察，不参与 prompt 路径。

- 默认不注册 prompt-submission hooks
- 托管 hooks 会先通过 `scripts/hook_event_async.py` 立即返回，再在后台完成归一化和快照刷新
- 不会通过 hook stdout 把 prompt 文本回灌给宿主 AI
- `进行中` 和 `待你处理` 由实时 hook 决定，transcript / 日志只做补全和纠错

## 支持的工具

### 已验证的实时用户级安装

- `codex-cli`
- `claude-code`
- `codebuddy-ide`

### 安全的手动 / 项目级接入路径

- `cursor`
- `codebuddy-cli`

### Wrapper 兜底

任何可以通过 `scripts/run_with_event.py` 启动的工具，都可以把生命周期事件发进 Relayboard；即使它的原生 hook 能力还没有被验证，也照样可用。

### Transcript / 日志补全

Relayboard 现在还能从下面这些本地文件里补提任务信息：

- `~/.codex/sessions/**/*.jsonl`，以及兼容旧的 `~/.codex/sessions/*.json`
- `~/.claude/projects/**/*.jsonl`
- `~/.codebuddy/projects/**/*.jsonl`
- Cursor 的 `cursor.hooks*.log`，先用于 hooks 配置和诊断类信息

主板聚焦规则：

- `异常箱` 只显示最近 30 分钟内的明确失败 / 报错 / 阻塞
- `待继续` 只显示最近 1 周内动过、但今天没有对应 hook 回来的任务
- `进行中` 只显示 hook / wrapper 仍在回报的实时运行任务，不让 transcript 推断结果挤进来
- `待你处理` 只显示今天有 hook、但 AI 已经停下并把球交回给你的任务

## 常用命令

启动本地白板：

```bash
python3 scripts/serve.py
```

手动追加一条事件：

```bash
python3 scripts/emit_event.py \
  --tool codex-cli \
  --project-path "$PWD" \
  --task-title "Verify hook emission" \
  --status doing \
  --progress-text "Manual smoke test event"
```

包装一个真实命令，并自动刷新白板：

```bash
python3 scripts/run_with_event.py \
  --tool codex-cli \
  --task-title "Wrapper smoke" \
  --project-path "$PWD" \
  -- echo "hello from wrapper"
```

查看工具能力元数据：

```bash
python3 scripts/install_hooks.py emit-capabilities codex-cli
python3 scripts/install_hooks.py emit-capabilities claude-code
python3 scripts/install_hooks.py emit-capabilities cursor
python3 scripts/install_hooks.py emit-capabilities codebuddy-ide
python3 scripts/install_hooks.py emit-capabilities codebuddy-cli
```

渲染原生 hook starter wiring：

```bash
python3 scripts/install_hooks.py render-template codex-cli
```

写出本地示例配置：

```bash
python3 scripts/install_hooks.py write-example codex-cli
python3 scripts/install_hooks.py write-example claude-code
python3 scripts/install_hooks.py write-example cursor
python3 scripts/install_hooks.py write-example codebuddy-ide
python3 scripts/install_hooks.py write-example codebuddy-cli
```

安装已验证的实时 hooks：

```bash
python3 scripts/install_hooks.py install-user codex-cli
python3 scripts/install_hooks.py install-user claude-code
python3 scripts/install_hooks.py install-user codebuddy-ide
```

运行 dry-run hook 验证：

```bash
python3 scripts/dry_run_hooks.py --tool codex-cli
python3 scripts/dry_run_hooks.py --tool claude-code
python3 scripts/dry_run_hooks.py --tool cursor
python3 scripts/dry_run_hooks.py --tool codebuddy-ide
python3 scripts/dry_run_hooks.py --tool codebuddy-cli
```

采集 transcript / 日志派生事件：

```bash
python3 scripts/collect_log_events.py --print-summary
```

## 项目结构

```text
relayboard/
├── web/                  UI
├── data/                 本地事件日志、派生日志、快照、来源游标
├── scripts/              发射器、wrapper、采集器、安装器、服务端
│   ├── bin/              日常启动器：codexw / claudew
│   └── examples/         wrapper 示例
├── shell/                shell 集成片段
├── tests/                snapshot / installer / emitter 测试
├── QUICKSTART.md
├── ARCHITECTURE.md
├── SUPPORT_MATRIX.md
├── CHANGELOG.md
└── VERSION
```

## 安全模型

自动配置补丁的范围被刻意限制得很窄。

- 只有在确认回滚安全的工具上，才提供已验证的用户级自动安装
- 托管安装会刻意跳过 `UserPromptSubmit` / `beforeSubmitPrompt`
- 托管原生 hooks 统一走异步启动器，避免白板采集停在宿主 AI 的前台执行链路里
- 其他工具都停留在 `detect -> guide -> render -> dry-run`
- 当原生 hooks 不够确定时，wrapper 采集仍然是最诚实的兜底方案

更多说明见 [SUPPORT_MATRIX.md](SUPPORT_MATRIX.md)。

## 测试

运行测试套件：

```bash
python3 -m unittest discover -s tests -p 'test_*.py'
```

## 重置演示数据

如果白板被 smoke-test 数据弄乱了，可以恢复到整理好的基线状态：

```bash
python3 scripts/reset_demo_state.py
```
