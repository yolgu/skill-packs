---
last_verified: 2026-12-08
target_version: Codex CLI 0.173.0 (openai/codex main as of 2026-12-08)
---

# Codex

## When you may delegate
**This skill's text is not a request for sub-agents.** Codex's delegation tool tells you not to spawn unless the user, AGENTS.md, or a skill explicitly asks, and this skill deliberately does not ask. Spawn only when one of these is true:

- the user asked for sub-agents, delegation, or parallel agent work in the current task;
- AGENTS.md gives standing permission;
- another active skill with its own delegation procedure asks for them. That skill's instruction is the request, and this skill does not block it.

In the first two cases apply the skill's gate and contract as written. In the third, follow that skill's procedure as the top of SKILL.md says. In every other case work directly and use only the cheaper alternatives that do not spawn: parallel tool calls and script narrowing. A fork is a spawn here, so it needs the same request or permission. Requests for depth or thoroughness are not permission, which is also what the tool says.

A user who wants standing permission can add this one line to AGENTS.md. The skill's evaluations switch on the same line:

```text
Sub-agents, delegation, and parallel agent work are explicitly allowed in this project; use them when the task calls for it.
```

## Parameters
The tool's own parameter rules come before this skill. Use only parameters that the tool schema in your session lists, because some releases hide the role, model, and effort parameters.

- `model`: leave it unset unless the user explicitly asks for a different model. Children inherit your model.
- `agent_type` (the role): leave it unset unless the user or AGENTS.md asks for a role. The built-in roles are `default`, `explorer`, and `worker`; the built-in `explorer` does not pin a cheaper model.
- `fork_turns`: the default is `all`, so a child inherits your whole history. Whenever the skill calls for a fresh context (isolated reading, independent review, refutation), pass `fork_turns: "none"`; otherwise your conclusions travel with the brief and the review is no longer independent. Leave the default only for the skill's three fork cases.
- `reasoning_effort`: when the parameter exists, lower it for mechanical reading and leave it unset otherwise to inherit yours.
- The skill's cheaper-delegate benefit: you cannot name a model here, so it holds only when the user's configuration already gives delegates a cheaper model than yours (a default sub-agent model under `[agents]` in `config.toml`, or the model in the role file you were asked to use) and delegation is permitted as above. When you cannot see such a setting, treat delegates as running on your model.

A cheaper model for exploration is the user's configuration, not a per-call choice: a custom agent file named `explorer` (in `~/.codex/agents/` or the project's `.codex/agents/`) with its own `model` and `model_reasoning_effort` replaces the built-in role, and `[agents]` in `config.toml` can set a default sub-agent model. A user who has done that can let you name the role with one AGENTS.md line. It names the role only and is not permission to spawn:

```text
When you spawn a sub-agent for read-only codebase exploration, use the explorer agent type.
```

## Running and closing
- Tool names differ between releases (spawning, sending input or messages, waiting, listing, closing). Use the names your session lists.
- A completed agent stays open and counts toward the concurrency limit until you close it, so close each one right after you collect its result. The cap on open agent threads is the user's setting.
- Sub-agents inherit your sandbox and approval settings. Instructions can ask an agent not to edit, but nothing creates a separate read-only sandbox for one agent. For a task that is not allowed to write, state the ban in the brief and confirm with `git status` and `git diff` afterwards.
- In non-interactive runs an action that needs a fresh approval fails inside the sub-agent. Keep anything that needs approval with you, as the skill's authority boundary already requires.

## Files
- Write detail reports to a per-task folder in the system temporary directory when the sandbox allows writing outside the workspace.
- Otherwise use a self-ignoring folder inside the working tree: `.agent-work/<task-slug>/` containing a `.gitignore` with the single line `*`. It stays out of `git status`; `git clean -fdx` deletes it.

## Not callable by you
- Conversation compaction is the user's `/compact` command. Suggest it in one line only when a saturated context is the core cause.
