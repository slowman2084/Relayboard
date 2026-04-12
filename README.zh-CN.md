# Relayboard

[English](README.md) | 简体中文 | [日本語](README.ja.md)

一个本地优先的 Kanban 看板，用来监督多个 AI 代理在不同项目中的工作。

Relayboard 会把原生 hooks、wrapper 事件和本地快照整理成一块安静清晰的工作流白板，帮你快速回答四个问题：

- 现在有哪些任务正在运行？
- 哪些任务在等我接手？
- 哪些任务失败了，或者看起来有风险？
- 哪些任务已经悄悄沉寂下来了？

没有云同步。没有远程控制面。没有必须常驻的 daemon。所有数据都保存在你可以直接检查的本地文件里。

当前版本：`0.1.0`  
更新记录：[CHANGELOG.md](CHANGELOG.md)  
架构说明：[ARCHITECTURE.md](ARCHITECTURE.md)  
决策流设计：[DECISION_BROKER.md](DECISION_BROKER.md)  
决策流 Phase 1 计划：[DECISION_PHASE1_PLAN.md](DECISION_PHASE1_PLAN.md)  
决策流 Phase 2 适配契约：[DECISION_PHASE2_ADAPTERS.md](DECISION_PHASE2_ADAPTERS.md)  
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

现在它也可以读入本地的人类 todo 文件，把人工任务和 AI 任务并排展示，并先用“同项目弱关联”而不是激进自动合并。

## 当前已经可用的能力

- 已验证的用户级 hook 安装：`codex-cli`、`claude-code`、`codebuddy-ide`
- 基于 wrapper 的生命周期采集：`scripts/run_with_event.py`
- 日常启动器：`scripts/bin/codexw`、`scripts/bin/claudew`、`scripts/bin/codebuddyw` 和 `scripts/bin/cursorw`
- 第一批真正可用的 soft-block adapter：`scripts/bin/codex-decision`、`scripts/bin/claude-decision`、`scripts/bin/codebuddy-decision` 和 `scripts/bin/cursor-decision`
- 原生 hook 桥接：`scripts/hook_event_bridge.py`
- 异步原生 hook 转发层：`scripts/hook_event_async.py`，让现有用户级 hooks 可以无阻塞地把 payload 送进白板
- 本地快照输出：`data/snapshot.json`
- 实时 hook / 安装状态：`data/hook_status.json`
- 可选的人类任务源：`工作日志.todo`
- 不污染真实数据的原生 hook dry-run 验证
- UI 中的主题和语言切换
- 当本地 AI 进程仍在运行、但正式 live hook 卡片还没出现时，`进行中` 会补出弱信号运行卡片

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
  -> data/events.ndjson
human todo file
  -> synthetic human tasks
  -> scripts/generate_snapshot.py
  -> data/snapshot.json
  -> data/hook_status.json
  -> static local board
```

这块白板只有在“大家愿意相信它”的前提下才有价值，所以整体架构故意保持朴素：

- 本地文件
- 追加写事件日志
- 只读导入人工 todo
- 原子化快照写入
- 显式的工作流规则
- 没有云依赖

默认的人类任务源是 `/Users/wenxinhuang/Documents/all_in_one/工作日志.todo`。你也可以通过 `AGENTS_WHITEBOARD_HUMAN_TODO_PATH=/path/to/file.todo` 指到别的文件。为了避免测试或临时环境污染真实数据，只要 `AGENTS_WHITEBOARD_DATA_DIR` 指向的不是默认数据目录，Relayboard 就不会自动读取你的真实 todo 文件，除非你显式开启。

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

发起一个 Codex 决策请求：

```bash
codex-decision request \
  --project-path "$PWD" \
  --task-title "决定下一步实现路线" \
  --question "下一步先走哪条线？" \
  --option "稳妥增量" \
  --option "快速重写"
```

把已经选完的 Relayboard 决策直接续到新的 Codex 会话里：

```bash
RELAYBOARD_REQUEST_ID=req-123 codexw
```

把已经选完的 Relayboard 决策直接续到新的 Claude 会话里：

```bash
RELAYBOARD_REQUEST_ID=req-123 claudew
```

把已经选完的 Relayboard 决策直接续到新的 CodeBuddy 会话里：

```bash
RELAYBOARD_REQUEST_ID=req-123 codebuddyw
```

把已经选完的 Relayboard 决策直接续到新的 Cursor Agent 会话里：

```bash
RELAYBOARD_REQUEST_ID=req-123 cursorw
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

## 项目结构

```text
relayboard/
├── web/                  UI
├── data/                 本地事件日志和快照
├── scripts/              发射器、wrapper、安装器、服务端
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
- 其他工具都停留在 `detect -> guide -> render -> dry-run`
- 当原生 hooks 不够确定时，wrapper 采集仍然是最诚实的兜底方案

Relayboard 也会刻意把“观察”和未来的“控制”分开：

- native hooks 只负责镜像生命周期状态
- wrapper / SDK adapter 以后才可能发起结构化的人类决策请求
- prompt hooks 不应该承担通用阻塞机制

这部分的正式设计见 [DECISION_BROKER.md](DECISION_BROKER.md)。

## 运行说明

现在本地白板在浏览器请求 `snapshot.json` 和 `hook_status.json` 时，会按需自动刷新，并带一个很短的 TTL。这样可以避免一种很烦的情况：底层代理已经继续工作了，但 UI 还一直盯着旧文件。

如果你看到 `进行中` 是空的，Relayboard 现在会明确区分三种状态：

- 有新鲜 live hook，正式的运行卡片就会直接出现。
- 没有新鲜 live hook，但存在 wrapper runtime，会明确提示“live hook 还没跟上”。
- 没有新鲜 live hook，但还能看到本地 AI 相关进程，这时会显示“弱信号运行中”卡片，而不是假装什么都没发生。

也就是说，`进行中` 仍然以 hook 为主，但当信号链部分失灵时，它不再彻底失明。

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
