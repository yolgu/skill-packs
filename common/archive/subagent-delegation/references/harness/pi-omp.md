---
last_verified: 2026-12-08
target_version: Pi coding agent 1.8.0 (commit 902cd68); oh-my-pi coding agent 19.4.9 (commit 67e3ac1)
---
Not covered by this skill's evaluations.

# Pi and oh-my-pi

## Where these harnesses' levers sit in the skill's order of rules
- First in the order: the `task` tool's own parameter rules and the permission and sandbox settings. Do not work around them; the harness owns them.
- Second: the `orchestrate` keyword typed by the user in oh-my-pi, which is the user's explicit instruction for that turn. Follow it, and still hold each brief and result to the skill's contract.
- Last: the model's delegation tier and the `task.eager` setting. They are the harness's default leaning, which the skill outranks.
- The skill's cheaper-delegate benefit holds only when the agent's configured model is cheaper than yours. When you cannot tell, treat delegates as running on your model.

## Pi
- Pi ships no delegation tool; it leaves sub-agents to extensions. Do not call `task`, `subagent`, or any tool missing from your tool list, because an invented call only fails.
- Work directly. Keep context small with parallel read-only tool calls, `grep`/`find` or a short script that narrows output, and notes in a file you reread later.
- Only if the user explicitly asked for parallel or isolated subagents, say in one line that Pi has no built-in delegation tool, and let them choose: proceed directly, or launch separate `pi --print "<brief>"` processes from bash. Each process starts without this conversation, so its brief has to stand alone.
- A `subagent` tool, if present, comes from an extension. Read its description first. The bundled example takes `agent` + `task`, a `tasks` list for parallel runs (at most 8), or a `chain` list; each child is a separate `pi` process with no session, and its model comes from the agent definition, not the call.

## oh-my-pi

When to spawn
- The tool is `task`. How hard the prompt pushes delegation depends on the model's delegation tier and on `task.eager` (`default` follows the model; `preferred` and `always` add delegation wording). Treat that wording as the harness's default leaning, which this skill outranks.
- Some models run in a gated tier: no subagents unless the user, an applicable AGENTS.md, or a skill explicitly asks. This skill's text is not such a request. Under that tier, spawn only when the user asked in this task, AGENTS.md grants it, or another active skill with its own delegation procedure asks for it.
- `orchestrate` typed by the user is an explicit orchestration request for that turn. Follow its contract and keep this skill's brief and verification standards.

Calling
- The default shape is a batch: `{ context, tasks: [...] }`. `context` is required and goes into every child's system prompt, so put only shared background there.
- Each item needs `task` (complete, self-contained instructions) and `solutionSpace` (how open the problem is; it drives the child's automatic thinking level). Put `agent` (for example `scout`) on each item; a top-level `agent` is rejected.
- Children do not inherit the conversation. They get the workspace, skills and rules, context files except ones named `AGENTS.md`, and the shared `local://` root. Restate any AGENTS.md rule a child needs.
- `isolated: true` gives a separate checkout only when `task.isolation.enabled` is on. Without it children share your working tree, so keep parallel writers on disjoint files.

Model and effort
- An item's `model` is accepted only when `task.perCallModel` is `on` and the model is operator-approved; otherwise the call fails. `effort` (`lo`, `med`, `hi`) exists only when `task.enableEffort` is on.
- Send only fields that appear in the schema you see. Otherwise the agent's configured model and thinking level apply.

Nesting and cleanup
- `task.maxRecursionDepth` defaults to 1, so children cannot spawn their own. Do not ask a child to delegate.
- Finished children go idle and are parked to disk after an idle period (default 7 minutes); no explicit close is needed.
- For follow-up on the same slice, message the existing agent with `write agent://<id>` instead of spawning a new one, since it still holds its context.
- Cancel a running child whose result you no longer need with `write proc://<id>/kill`, so it stops spending.
- Background results are delivered automatically. Keep working instead of polling.
