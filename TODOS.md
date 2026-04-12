# TODOS

## Next Up

### Merge same-project sessions into one primary card

- Collapse multiple sessions from the same project into a single primary task card.
- Keep the current task board focused on decisions, not raw session fragments.
- Move older or lower-signal sessions into a history drawer / detail view instead of showing them as sibling cards.

### Design the decision broker and IDE adapter contract

- Keep hooks observational and move waiting / resume into explicit wrappers, SDK hosts, or tool adapters.
- Add a structured `decision_request` / `decision_response` protocol before any hard-block experiments.
- Start with soft-block across tools, then prototype hard-block only on runtimes we actually control.
- Break Phase 1 into storage, snapshot, UI, and local resolution work as outlined in [DECISION_PHASE1_PLAN.md](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/DECISION_PHASE1_PLAN.md).

## Completed

### Build the AI tool support matrix

Completed in [SUPPORT_MATRIX.md](/Users/wenxinhuang/Documents/all_in_one/项目/agents_whiteboard/SUPPORT_MATRIX.md). The matrix now reflects the current practical truth:

- config-path detection is verified for Codex CLI and Claude Code
- automatic config patching is still blocked
- wrapper / launcher driven lifecycle capture is the reliable v1 path
