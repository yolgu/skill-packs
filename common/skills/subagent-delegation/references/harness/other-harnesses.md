---
last_verified: 2026-12-08
target_version: Antigravity (documentation as of 2026-12-08); Gemini CLI 0.73.0-nightly.20261123 (commit 47337ee); OpenHands software-agent-sdk 1.66.0 (commit de70c56); Hermes Agent (commit 266b3df)
---
Not covered by this skill's evaluations.

# Antigravity, Gemini CLI, OpenHands, Hermes Agent

Light guidance only: the tool to look for and the defaults that differ from what the skill assumes. Everything else follows the skill as written.

## For every harness here
- The skill's order of rules applies as written. Each tool's own parameter rules below sit first in that order, and a system prompt that tells the model to delegate is the harness's default leaning, which the skill outranks.
- If the tool named below is not in your tool list, it is disabled or absent, and the skill's boundary on invented calls applies.
- No child in these harnesses inherits your conversation. Put everything it needs into the brief.
- The skill's cheaper-delegate benefit holds only when the agent definition or the user's settings give delegates a cheaper model than yours. When you cannot tell, treat delegates as running on your model.

## Antigravity
- Tool: `invoke_subagent`, given a role and an initial prompt. Roles come from agent definitions, and the model tier is set there, not per call.
- The main agent delegates on its own judgment, so the skill's gate decides.
- The workspace option `branch` is this harness's git worktree isolation. Use it where the skill calls for worktrees; `inherit` shares your tree.
- The harness allows deep nesting. The skill's default depth still applies unless the user changes it.
- A finished child keeps its context and wakes on a message, which is how you resume one when the skill says to resume.
- `/swarm`, `/boost`, and `/teamwork` are orchestrators the user starts. Do not start them yourself.

## Gemini CLI
- Tool: `invoke_agent`, with `agent_name` and `prompt`. `prompt` is the child's whole brief. The model comes from the agent definition or settings, not from the call.
- The system prompt tells the model to delegate to a matching subagent. That is the harness's default leaning.
- The harness forbids running several subagents in one turn when they can modify the same files or resources. The skill's single-writer rule already covers this, and a user's request for parallel runs does not lift it.
- Subagents cannot call other subagents, so a child has nothing to delegate to.

## OpenHands
- Tool: `task`, present only when the agent was built with the sub-agent tool set. Check your tool list.
- `prompt` is the whole brief and `subagent_type` picks a registered type. The model comes from the agent definition, not from the call.
- The call blocks until the child finishes, so every delegation here runs in the foreground.
- To resume a child, call again with `resume` set to its task ID. A call without it starts a fresh conversation.

## Hermes Agent
- Tool: `delegate_task`, with a `tasks` list whose items carry `goal` and `context`. Only those and the project's context files reach a child.
- In interactive sessions children run in the background and results arrive as a new message between your turns, so end the turn with a one-line status instead of polling.
- A child's summary is a self-report, not evidence. Check what it claims against the actual state, and keep external effects with you as the skill's authority boundary requires.
- Children cannot delegate further by default, and there is no per-task model: children use your model unless the user configured another.
- To resume a child, use `action: "continue"` with its `subagent_id` and a `message`.
