---
last_verified: 2026-12-09
target_version: Claude Code 2.1.335 or later (documentation as of 2026-12-08)
---

# Claude Code

## When you may delegate
Claude Code lets you delegate on your own judgment, so the skill's gate is what decides. The harness's own tool description leans the same way as the gate; where they differ, the skill's order of rules applies.

## Calling
- The delegation tool is `Agent`: a `prompt` (your brief), a `subagent_type`, and optionally `model`, `effort`, and `isolation`.
- Any type other than `fork` starts fresh: the delegate knows only the prompt. Fresh context here is real, so the brief has to stand alone.
- `subagent_type: "fork"` inherits your whole conversation and runs on your model and effort; `model` and `effort` are ignored for it. A fork therefore cannot show your context to a stronger model. For that consult, use the advisor tool, and only if it appears in your tool list (the user turns it on).
- From the main conversation a delegate starts in the background, and its result arrives later as a completion notification that wakes you. In an interactive session you usually cannot wait in the foreground, so either do non-overlapping work or tell the user in a line what is running and end the turn. In `claude -p` and the Agent SDK you may wait.
- A report comes back framed as model output, and a background completion as an automated event. Neither is a user message, which matches the skill's rule that delegate output is data.

## Roles
- `Explore` and `Plan` have no Edit, Write, or NotebookEdit, but they keep the shell and MCP tools. For a task that is not allowed to write, they block file-edit tools only, so still confirm with `git status` afterwards.
- `Explore` and `Plan` do not run on a small model. They follow your model (for `Explore`, a top-tier parent may get the next tier down), and the session's delegate-model setting alone does not change them. They can also finish without an ID you could resume. Use `general-purpose` or a registered agent when a follow-up is likely.
- Agents the user registered appear in the tool's list with a description and a tool list. Use one when its description fits the task, and read its tool list before treating it as read-only: "all tools except Agent" can still write.
- A read-only limit that the harness enforces needs an agent definition. Suggest this to the user when exploration should be both cheap and unable to write; do not create agent files unasked.

  ```markdown
  ---
  name: readonly-explorer
  description: Read-only search and reading for bulk exploration.
  tools: Read, Grep, Glob
  model: haiku
  effort: low
  ---
  Search and read only. Return the header the brief asks for.
  ```

## Model and effort
- `model` takes an alias (by price, lowest first: `haiku`, `sonnet`, `opus`, `fable`). The tool accepts `effort` only when the user, CLAUDE.md, or a skill names a level; this skill names a level for one kind of work only:
  - Mechanical reading, search, path collection, structured extraction, simple log summaries, rule-based batch checks: `model: "haiku"`, `effort: "low"`.
  - Everything else (implementation, debugging, design, review, integration verdicts): omit both. The delegate then runs at the session's effort and on the session's delegate model.
- A model or effort the user names wins over these. If the user or an administrator forces one subagent model through settings, your `model` argument has no effect; do not work around it.
- What a delegate runs on when you omit `model`, first match wins: the `model` line in the agent's definition, if it has one; the model named by the `CLAUDE_CODE_SUBAGENT_MODEL` environment variable, if the user set it; your own model. Run `printenv CLAUDE_CODE_SUBAGENT_MODEL` once to see the setting.
- The skill's cheaper-delegate benefit holds only when that variable, or the definition of the agent you would use, names a tier below yours. `Explore`, `Plan`, and forks do not follow the variable, so they never qualify.

## Nesting, concurrency, follow-up
- By default a delegate may spawn its own delegates, several layers deep. The skill's default depth is 1, so write the no-spawn line in every brief. The depth setting belongs to the user.
- The harness allows many delegates at once (at least 20 by default), so the skill's concurrency limit is the one that binds. A finished delegate frees its slot; there is nothing to close.
- Continue a finished or stopped delegate with `SendMessage` to its ID or name; it keeps its history, model alias, and effort. Stop a running delegate whose result you no longer need with `TaskStop`.
- If agent teams are enabled, a delegate you give a name is launched as a teammate, with a teammate's cost and lifecycle. Pass a name only when a teammate is what was decided.

## Worktrees
- `isolation: "worktree"` gives the delegate a temporary worktree that branches from the repository's default branch, not from your HEAD, unless the user's `worktree.baseRef` setting is `"head"`. Uncommitted changes are never included.
- Before using it, commit what the delegate needs, name that commit in the brief, and tell the delegate to return `BLOCKED` if its worktree does not contain the commit. When it does not, tell the user the setting in one line; changing settings is the user's call.
- A worktree with a clean status and no new commits is removed when the delegate finishes. One with changes stays until a later cleanup sweep, so have the delegate report its worktree path and branch, and merge it yourself: that is a git operation one actor does alone.

## Files
- When your environment section names a session scratchpad directory, that is the session temporary directory. Delegates can write there (checked 2026-12-08), so name a per-task folder in it for detail reports.
- Inside the working tree, `.git/` is write-protected for agents, so registering a path in `.git/info/exclude` fails. Use a self-ignoring folder instead: `.agent-work/<task-slug>/` containing a `.gitignore` with the single line `*`. It stays out of `git status`; `git clean -fdx` deletes it.

## Not callable by you
- Conversation compaction is the user's `/compact` command. Suggest it in one line only when a saturated context is the core cause.
- Headless batch runs, workflows, and agent teams are larger-scale means that need the user's opt-in. Their operation is in the Claude Code documentation, not in this skill.
