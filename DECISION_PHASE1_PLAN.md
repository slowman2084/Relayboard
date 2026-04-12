# Decision Phase 1 Plan

This document turns [DECISION_BROKER.md](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/DECISION_BROKER.md)
into a concrete first implementation pass for Relayboard.

Phase 1 is intentionally narrow:

- show structured choices in Relayboard
- let the user resolve them from the board
- persist those choices locally

Phase 1 does **not** pause or resume an AI runtime yet.

That is the right tradeoff. It proves user value first, keeps hooks safe, and
avoids mixing product validation with runtime-control risk.

## Goal

Make `Waiting for you` capable of showing a decision card like:

- task title
- question
- 2 to 5 beautified options
- recommended option
- action buttons to choose an option

When the user chooses an option, Relayboard should persist that answer and move
the task out of the unresolved handoff state.

## Non-goals

Not in Phase 1:

- hard-blocking any IDE
- automatically resuming Codex, Claude, Cursor, or CodeBuddy
- prompt-hook based waiting
- transcript-based guessing of choices
- cloud sync or daemonized brokering

## Why this phase first

The current codebase already has the right skeleton:

- append-only event files
- atomic snapshot publication
- a static UI that reads the snapshot
- a tiny local POST API for manual lane overrides

That means we can add decision support with the same local-first shape instead of
inventing a second system.

## Current touchpoints

### Snapshot reduction

- [generate_snapshot.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/generate_snapshot.py)

Today it:

- reads `data/events.ndjson`
- reduces tasks
- assigns workflow lanes
- writes `data/snapshot.json`

Phase 1 should extend this reducer so a task can carry pending or resolved
decision metadata.

### Local server API

- [serve.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/serve.py)

Today it serves static files plus one POST endpoint for lane overrides:

- `POST /api/task-lane-overrides`

Phase 1 should add a second narrow POST path for decision responses.

### UI rendering

- [app.js](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/app.js)
- [index.html](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/index.html)
- [i18n.js](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/i18n.js)

Today the UI only reads:

- `snapshot.json`
- `hook_status.json`
- `task_lane_overrides.json`

Phase 1 should keep that model. The UI should still render from snapshot state,
not derive decision business rules on its own.

### Tests

- [test_snapshot.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/tests/test_snapshot.py)
- [test_serve.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/tests/test_serve.py)

Phase 1 should follow the existing pattern:

- reducer behavior tested in Python
- local file mutation tested in Python
- frontend kept thin

## Proposed storage

Add two append-only files under `data/`:

- `decision_requests.ndjson`
- `decision_responses.ndjson`

Suggested behavior:

- requests are never edited in place
- responses are never edited in place
- snapshot materializes the latest state

This matches the existing trust model better than a mutable broker database.

## Proposed request shape

Each request should include at least:

- `request_id`
- `tool`
- `project_path`
- `session_hint`
- `task_title`
- `question`
- `options`
- `recommended_option_id`
- `blocking_mode`
- `timestamp`

Suggested per-option fields:

- `id`
- `title`
- `summary`
- `impact`
- `recommended`

Phase 1 should allow `blocking_mode`, but treat it as display-only metadata.

## Proposed response shape

Each response should include:

- `request_id`
- `task_key`
- `selected_option_id`
- `selected_title`
- `timestamp`
- `source`

For Phase 1, `source` can simply be `relayboard-ui`.

## Snapshot additions

### Per-task

Augment reduced tasks with:

- `pending_decision`
- `resolved_decision`
- `decision_state`
- `decision_request_id`

`decision_state` should be one of:

- `none`
- `pending`
- `resolved`

### Summary

Add a small summary block:

- `pending_decisions`
- `resolved_decisions_today`

This gives the board a clean count for future inbox-style UI without changing
the current lane model yet.

## Lane behavior in Phase 1

### Pending decision

A task with a pending decision should appear in `Waiting for you`.

This can happen in two ways:

1. the task already exists from lifecycle events, and the decision metadata is
   attached to it
2. the decision request exists before a lifecycle event is available, so the
   reducer creates a synthetic `VERIFY` task from the decision request

The second rule matters. A choice request should never disappear just because an
event stream is sparse.

### Resolved decision

After the user chooses an option in Relayboard, the task should no longer remain
in unresolved `Waiting for you`.

For Phase 1, the simplest rule is:

- resolved decision moves the task to `READY` unless a fresher runtime event says otherwise

That tells the truth:

- the human handoff is complete
- the AI has not resumed automatically yet
- the next action is to continue the task

## Server changes

### New write helper

Add a decision-response save helper in:

- [serve.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/serve.py)

Pattern should match `save_task_lane_override()`:

- validate small JSON payload
- atomically write the updated file
- return a tiny JSON response

### New endpoint

Add:

- `POST /api/decision-responses`

Payload:

- `request_id`
- `task_key`
- `selected_option_id`
- `selected_title`

For Phase 1, the server should not attempt to resume any agent. It only records
the answer.

## Snapshot reducer changes

### New helper module

Add a small helper, likely:

- `scripts/decision_store.py`

Responsibilities:

- load request entries
- load response entries
- derive latest request state by `request_id`
- expose tiny helpers for snapshot reduction

This keeps decision parsing out of `generate_snapshot.py`, which is already doing
enough.

### Reducer merge rules

The reducer should:

1. reduce lifecycle events as it does today
2. load decision requests and responses
3. attach matching decision state onto existing tasks
4. create synthetic verify tasks for unmatched pending requests
5. move resolved decision tasks out of unresolved verify state

Matching priority:

1. `task_key` if explicitly present
2. derived `tool + project_path + session_hint`

## UI changes

### Task card subtype

Extend [renderTask()](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/app.js)
to support a decision card when `task.pending_decision` exists.

The card should show:

- question
- recommended badge if present
- option buttons

This should be a subtype of the existing task card, not a totally separate
rendering system.

### Minimal markup additions

Add to the task template in:

- [index.html](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/index.html)

Suggested slots:

- `decision-question`
- `decision-options`
- `decision-meta`

These can stay hidden for ordinary tasks.

### Text and copy

Add small copy additions in:

- [i18n.js](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/i18n.js)

Examples:

- `waiting for your choice`
- `recommended`
- `choice selected`
- `continue in IDE`

### Save flow

Add a frontend helper in:

- [app.js](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/web/app.js)

It should:

1. POST to `/api/decision-responses`
2. update local state optimistically only if the write succeeds
3. re-render from `currentSnapshot` or rehydrate if needed

Keep it parallel to the existing lane-override flow.

## Suggested new scripts

### Emit request for smoke tests

Add a tiny CLI helper:

- `scripts/emit_decision_request.py`

This is not the final adapter layer. It is just the easiest way to:

- create sample pending decisions
- test snapshot behavior
- populate demos

### Optional fixture seed

Update:

- [reset_demo_state.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/scripts/reset_demo_state.py)

so the curated demo can optionally include one pending decision card.

This is optional but useful for UI walkthroughs.

## Test plan

### Snapshot tests

Extend [test_snapshot.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/tests/test_snapshot.py)
to cover:

- pending request attaches to existing task
- unmatched request creates synthetic verify task
- response resolves pending decision
- resolved decision moves task to `READY`
- unrelated runtime event still outranks stale decision metadata

### Server tests

Extend [test_serve.py](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/tests/test_serve.py)
to cover:

- saving a decision response
- rejecting malformed decision payloads
- clearing or superseding request state via later responses if needed

### Frontend smoke

Lightweight checks only:

- `node --check web/app.js`
- import validation for `web/i18n.js`

## Milestones

### Milestone A, storage and reducer

- add request / response files
- add decision loading helpers
- extend snapshot schema
- add Python tests

### Milestone B, board rendering

- render pending decision cards
- add choice buttons
- add copy and styling

### Milestone C, local resolution

- add `POST /api/decision-responses`
- persist answers
- re-render board after selection

### Milestone D, smoke and docs

- add request emitter helper
- optionally seed one demo decision
- document the manual decision flow

## Acceptance criteria

Phase 1 is done when all of this is true:

- a local request file can create a visible `Waiting for you` decision card
- the card shows structured options, not raw transcript text
- clicking an option persists a response locally
- the task leaves unresolved `Waiting for you`
- snapshot remains the single source of truth for board state
- no hook needs to block an AI runtime

## Follow-on after Phase 1

Once this lands and feels useful, the next real step is not "block every IDE."

It is:

1. soft-block adapter contract
2. Codex wrapper hard-block prototype
3. CodeBuddy SDK hard-block prototype
4. only then re-evaluate Claude and Cursor

That keeps the product honest and the risk contained.
