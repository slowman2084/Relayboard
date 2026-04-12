# Decision Phase 2 Adapter Contract

This document defines the first reusable adapter contract for Relayboard
decision handoff.

Phase 1 already gave Relayboard:

- local `decision_request` storage
- local `decision_response` storage
- snapshot reduction
- a board UI that can render and resolve choices

Phase 2 is about making tool integrations target a stable local interface.

The goal is not to fully automate every IDE yet.

The goal is to make `soft-block` real and repeatable across tools without
breaking the hook safety boundary.

## What Phase 2 means

An adapter can now do five things in a predictable way:

1. detect that a real choice point has been reached
2. emit a structured `decision_request`
3. stop the current flow by convention
4. let the human resolve the choice in Relayboard
5. read the answer back later and continue on the next turn

That is `soft-block`.

It is intentionally weaker than hard-block:

- no universal runtime pause
- no hidden prompt interception
- no dependence on vendor-specific resume primitives

## Contract boundary

The split stays strict:

- `hooks` observe lifecycle state
- `adapters` initiate human decision handoff
- `Relayboard` stores and renders the decision
- `the next tool turn` consumes the decision

This is the whole point.

## Minimal adapter contract

Every decision-capable adapter should implement the same thin local contract:

- `detect()`
- `request_choice()`
- `read_choice()`
- `continue_with_choice()`
- `describe_capabilities()`

No plugin framework. No hidden RPC layer. Thin adapters only.

## Method semantics

### `detect()`

Confirm:

- the tool/runtime is present
- the adapter can write local Relayboard files
- the adapter knows how to surface a follow-up continue step

Output should be boring and explicit:

- `available`
- `tool`
- `mode`
- `notes`

### `request_choice()`

Emit a structured `decision_request` into Relayboard.

Input:

- task identity
- human-readable question
- 2 to 5 options
- recommended option
- adapter metadata

Expected side effect:

- append to `data/decision_requests.ndjson`
- refresh `snapshot.json`

Expected behavior after emit:

- the adapter should stop the flow cleanly
- the tool should not keep running speculative work

### `read_choice()`

Read the latest response for a request.

Input:

- `request_id`

Output:

- no response yet
- or a structured `decision_response`

Current local helpers:

- [read_decision_response.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/read_decision_response.py)
- [codex_soft_block.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/codex_soft_block.py)

### `continue_with_choice()`

Take a resolved response and convert it into the next tool action.

That action is tool-specific:

- inject a concise follow-up instruction
- select one of several branches
- fill a wrapper argument
- reopen the session with the chosen option summarized

The adapter should keep this summary short and explicit. It should not dump the
entire Relayboard card back into the prompt.

### `describe_capabilities()`

Declare:

- `supports_soft_block`
- `supports_hard_block`
- `can_resume_same_session`
- `preferred_launch_surface`

This should eventually feed the support matrix and UI.

## Local protocol

### Request write

Current helpers:

- [emit_decision_request.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/emit_decision_request.py)
- [codex_soft_block.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/codex_soft_block.py)
- [codex-decision](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/bin/codex-decision)

This is not the final adapter. It is the current local write primitive.

### Response read

Current helper:

- [read_decision_response.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/read_decision_response.py)

Behavior:

- exit `0` when a response exists and print JSON
- exit `2` when no response exists yet

This is enough for wrappers, SDK hosts, and future skills to share one local
read contract.

## Recommended adapter sequence

```text
tool runtime
  -> detect real choice point
  -> request_choice()
  -> stop softly
  -> human chooses in Relayboard
  -> next turn calls read_choice()
  -> continue_with_choice()
```

This sequence is intentionally next-turn oriented.

That makes it portable.

## Per-tool recommendation

### Codex CLI

Recommended Phase 2 shape:

- primary surface: `codexw`
- mode: `soft-block`
- continue path: next wrapper-launched turn

Contract notes:

- emit request from the wrapper or explicit skill
- use `codex-decision request` as the current local adapter entrypoint
- stop after the choice point
- on the next invocation, use `codex-decision read` or `codex-decision resume-text`
  and fold the chosen option into a
  short resume instruction

Why first:

- wrapper control is already real
- no need to trust prompt hooks

### Claude Code

Recommended Phase 2 shape:

- primary surface: `claudew`
- mode: `soft-block`
- continue path: next wrapper-launched turn

Contract notes:

- use hooks only for mirror state
- use `claude-decision request` as the current local adapter entrypoint
- on the next invocation, use `claude-decision read` or `claude-decision resume-text`
  and fold the chosen option into a
  short resume instruction
- do not try to treat Claude settings hooks as a universal wait primitive

### Cursor

Recommended Phase 2 shape:

- primary surface: `cursorw`
- mode: `soft-block`
- continue path: next wrapper-launched turn

Contract notes:

- keep beta hooks observational
- use `cursor-decision request` as the current local adapter entrypoint
- on the next invocation, use `cursor-decision read` or `cursor-decision resume-text`
  and fold the chosen option into a
  short resume instruction
- do not rely on `beforeSubmitPrompt` for blocking

### CodeBuddy IDE

Recommended Phase 2 shape:

- primary surface: explicit adapter or future SDK host
- mode: `soft-block`
- continue path: next guided turn

Contract notes:

- settings hooks mirror state
- if SDK ownership becomes available, this tool may later graduate toward
  hard-block

### CodeBuddy CLI / SDK

Recommended Phase 2 shape:

- primary surface: `codebuddyw` now, SDK host later
- mode: `soft-block` now, strongest path toward `hard-block` later

Contract notes:

- use `codebuddy-decision request` as the current local adapter entrypoint
- on the next invocation, use `codebuddy-decision read` or `codebuddy-decision resume-text`
  and fold the chosen option into a
  short resume instruction
- use the SDK host to emit request and later read response
- keep the host in charge of how the chosen option becomes the next action

## Adapter payload guidance

Keep payloads narrow.

Good:

- one concrete question
- 2 to 5 distinct options
- one recommended option
- concise option summaries

Bad:

- dumping raw transcripts
- giant chain-of-thought style rationale
- options that are not actually actionable

## Continue message guidance

When an adapter resumes work with a chosen option, the prompt fragment should be
short and explicit.

Good pattern:

- `Continue the previous task. The human selected: "Safe incremental migration".`

Bad pattern:

- pasting the full whiteboard card
- restating every rejected option
- sending local file internals unless needed

## Failure modes

### No response yet

`read_choice()` should return "not ready" cleanly, not guess.

### Response exists but task moved on

If the runtime already has fresher work, the adapter should ignore the stale
choice and log that it was superseded.

### Multiple responses

The latest response wins.

This matches the current append-only local storage model.

## Concrete local examples

### Emit a request

```bash
codex-decision request \
  --project-path "$PWD" \
  --task-title "Choose the next migration step" \
  --question "Which path should continue?" \
  --option "Safe incremental" \
  --option "Fast rewrite" \
  --recommended-index 1
```

### Read a response

```bash
codex-decision read --request-id req-123
codex-decision resume-text --request-id req-123
```

Exit codes:

- `0` response exists
- `2` response not found yet

## What Phase 2 does not do

- no automatic same-session resume
- no hook-based hard blocking
- no vendor-specific background control plane
- no guarantee that every IDE can continue in exactly the same way

That is fine. The job of Phase 2 is to make the handoff protocol stable.

## Follow-on after Phase 2

Once this contract feels good in real use:

1. add a Codex wrapper adapter that actually consumes `read_choice()`
2. add a CodeBuddy SDK adapter that consumes the same contract
3. only then evaluate hard-block on the runtimes we control

That order keeps the product honest.
