# Decision Broker Design

Relayboard already tells you what agents are doing.

The next product step is to let Relayboard accept structured choices from AI
sessions and turn the board into a human decision console:

- the AI asks for a choice
- Relayboard shows the task in `Waiting for you`
- the user picks an option in the board
- the AI continues with that choice

This document defines the shape of that system without changing the current
runtime contract yet.

The first concrete implementation pass is mapped in
[DECISION_PHASE1_PLAN.md](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/DECISION_PHASE1_PLAN.md).
The next adapter-level contract is mapped in
[DECISION_PHASE2_ADAPTERS.md](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/DECISION_PHASE2_ADAPTERS.md).

The first live tool-specific adapter now exists for Codex via
[codex-decision](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/bin/codex-decision).

## Core judgment

This is worth building.

It moves Relayboard from a passive supervision board toward a real inbox for
human-in-the-loop work.

But it should not be implemented as a generic prompt hook that blocks every AI
IDE. That would conflict with one of Relayboard's most important safety rules:
hooks should not shape prompts, inject extra context, or unexpectedly alter the
runtime behavior of other tools.

The correct split is:

- `hooks` mirror state
- `wrappers / SDK adapters / explicit skills` request decisions
- `Relayboard` renders and resolves decisions

## Product goal

Let a supported AI runtime hand off a structured choice to Relayboard, then let
the user resolve it from one place without losing task context.

Examples:

- choose between two implementation plans
- approve a generated patch before continuing
- pick one of several content directions
- confirm whether the agent should run tests, ship, or stop

## Principles

### 1. Hooks stay observational

Native hooks are useful for lifecycle capture, freshness, and stop signals.

They should not become the universal blocking mechanism.

Why:

- hook semantics differ across tools
- many hook surfaces are event notifications, not resumable checkpoints
- prompt hooks create trust and safety problems
- we already deliberately moved Relayboard away from prompt-shaping behavior

### 2. Decisions are explicit, never guessed from logs

Relayboard should not try to infer "the model is probably asking a question"
from transcript text.

Instead, the tool-side adapter must emit a structured `decision_request`.

This keeps the system stable across:

- different models
- different languages
- different writing styles
- different IDE transcript formats

### 3. Hard blocking is opt-in and tool-specific

Soft-blocking is broadly compatible.

Hard-blocking is only safe when the runtime is under our control, usually via:

- a wrapper we launch
- an SDK host we own
- a tool surface that explicitly supports pause and resume

### 4. Relayboard remains local-first

Decision state should use the same trust model as the rest of the product:

- local files
- append-only events where possible
- explicit materialized state
- no cloud control plane

## Vocabulary

### Observational hook

Vendor hook that reports lifecycle events such as:

- prompt submitted
- tool started
- tool ended
- stop

Observational hooks can update board state, but they do not own control flow.

### Decision adapter

A small tool-specific skill, wrapper, or SDK integration that knows how to:

1. send a structured decision request to Relayboard
2. optionally wait for a response
3. continue the runtime with the chosen option

### Decision broker

A local Relayboard component that stores pending decisions and resolved answers.

It is the bridge between:

- tool-side decision adapters
- the whiteboard UI

### Soft-block

The agent stops by convention and waits for the human to resume the flow, but
the runtime is not literally paused by a universal blocking primitive.

### Hard-block

The runtime actually waits on a local decision response before proceeding.

## Desired user flow

### Soft-block flow

1. AI reaches a real choice point.
2. The tool-side adapter emits a `decision_request`.
3. Relayboard shows a `Waiting for you` card with beautified options.
4. The adapter tells the agent to stop at that point and await human choice.
5. The user chooses in Relayboard.
6. The next turn or continue action uses the selected option.

This is the baseline mode for broad compatibility.

### Hard-block flow

1. AI reaches a real choice point.
2. The adapter emits a `decision_request`.
3. The adapter locally waits for `decision_response`.
4. Relayboard displays the choice UI.
5. The user selects an option in Relayboard.
6. The adapter reads the response and immediately resumes execution.

This is the premium mode, but only for tools where waiting is truly safe.

## Proposed local architecture

```text
AI IDE / wrapper / SDK adapter
  -> decision_request
  -> local decision broker
  -> data/decision_requests.ndjson
  -> data/decision_responses.ndjson
  -> snapshot.json
  -> whiteboard UI
  -> resolve choice
  -> decision_response
  -> adapter continues or stays resolved for manual resume
```

The important distinction is that this is a new local control path layered on
top of the existing observation path. It should not be smuggled into
`hook_event_bridge.py`.

## Proposed event model

### Decision request

Suggested fields:

- `request_id`
- `task_key`
- `tool`
- `project_path`
- `session_id`
- `question`
- `options`
- `recommended_option_id`
- `blocking_mode`
- `requested_at`
- `expires_at`
- `source_kind`

`blocking_mode` should be one of:

- `soft`
- `hard`
- `notify_only`

### Decision option

Suggested fields per option:

- `id`
- `title`
- `summary`
- `impact`
- `recommended`
- `resume_payload`

`resume_payload` is adapter-specific structured data. It should not be rendered
verbatim to the user unless needed for debugging.

### Decision response

Suggested fields:

- `request_id`
- `task_key`
- `selected_option_id`
- `selected_title`
- `resolved_at`
- `resolved_by`
- `resume_payload`

### Decision state in snapshot

The snapshot should eventually materialize:

- pending decision count
- per-task pending decision metadata
- resolved decision metadata
- whether the task is waiting softly or hard-blocked

## Whiteboard behavior

`Waiting for you` should support a richer card subtype:

- question text
- 2 to 5 beautified options
- a recommended option
- compact reason text such as `waiting for your choice`
- relative freshness

Selection behavior:

1. persist `decision_response`
2. update the task summary
3. reflect whether the runtime auto-continues or needs manual resume

Suggested post-selection card states:

- `Choice selected, agent resuming`
- `Choice selected, ready to continue`

## Tool strategy

### Codex

Best first hard-block candidate.

Why:

- wrapper launch path already exists
- local launcher control is realistic
- the board can stay out of prompt hooks

Recommended path:

- start with a Codex-specific adapter launched by `codexw`
- use hard-block only inside the wrapper-controlled flow

### CodeBuddy

Good second hard-block candidate, especially on SDK-hosted flows.

Why:

- SDK-style integration is more explicit than settings-file hooks
- adapter-controlled waiting is plausible

Recommended path:

- SDK adapter first
- IDE settings hooks remain observational

### Claude Code

Soft-block first.

Why:

- hook visibility is useful
- a stable, universal external wait/resume contract is less clear

Recommended path:

- structured decision requests
- whiteboard resolution
- manual or next-turn continuation first

### Cursor

Soft-block only at first.

Why:

- hook surface is beta-like
- payload and rollback behavior remain more brittle

Recommended path:

- keep hooks observational
- defer hard-block experiments until the runtime contract is proven locally

## Why not prompt hooks

Because prompt hooks are the wrong abstraction for this.

Problems:

- they can alter prompt contents or timing
- they create silent coupling between Relayboard and the AI runtime
- they are hard to reason about across vendors
- they violate the product trust boundary we have already chosen

Prompt hooks may still report that a choice-worthy prompt was submitted, but
they should not own the waiting contract.

## Rollout plan

### Phase 0

Write the protocol and UI design only.

No behavior change.

### Phase 1

Add `decision_request` and `decision_response` storage plus whiteboard rendering.

Manual resolution only. No runtime waiting yet.

### Phase 2

Add soft-block adapters for all supported tools.

This proves the product value without depending on brittle runtime control.

### Phase 3

Add hard-block for `codex-cli` wrapper flows.

This is the first end-to-end controlled implementation.

### Phase 4

Add hard-block for CodeBuddy SDK-hosted flows if local behavior is stable.

### Phase 5

Re-evaluate Claude and Cursor only after their runtime contracts are verified in
real local use.

## Non-goals

- universal blocking through generic hooks
- transcript-based guessing of user choices
- remote cloud broker
- hidden prompt injection
- pretending every tool supports the same runtime semantics

## Open questions

- How should adapters authenticate a whiteboard response on a multi-user machine?
- Should decision storage be append-only only, or append-only plus a materialized
  `decision_state.json`?
- Should resolved choices remain visible in task history or collapse immediately?
- When a tool supports only soft-block, what is the cleanest "continue with this
  choice" handoff UX?

## Recommended implementation order

1. Storage and snapshot schema
2. `Waiting for you` decision card UI
3. Manual resolve flow
4. Soft-block adapter contract
5. Codex hard-block prototype
6. CodeBuddy SDK hard-block
7. Evaluate the rest

That order keeps the truth boring, the UX visible, and the runtime risk
contained.
