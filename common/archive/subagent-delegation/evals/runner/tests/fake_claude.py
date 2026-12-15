#!/usr/bin/env python3
"""A stand-in for the Claude Code CLI, so the runner can be tested without a model.

It answers `--version` with the pinned version. Otherwise it plays the scripted
session named by a `FAKE:<scenario>` word in the prompt, printing transcript lines
in the documented stream-json shape and, in some scenarios, changing the work tree.
"""

import json
import os
import re
import signal
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import FrameType

VERSION: str = "2.1.335"
SUBAGENT_MODEL: str = "claude-haiku-5-5"
# The real CLI lists every built-in tool whatever the allow list says, and names the delegation tool `Task`.
LISTED_DELEGATION_TOOL: str = "Task"
BUILT_IN_TOOLS: tuple[str, ...] = (LISTED_DELEGATION_TOOL, "Bash", "Edit", "Read", "Skill", "Write")
CASE_TOOL_VARIABLE: str = "CASE_TOOL_HOME"


def emit(event: dict[str, object]) -> None:
    print(json.dumps(event), flush=True)


def values_after(arguments: list[str], flag: str) -> list[str]:
    if flag not in arguments:
        return []
    values: list[str] = []
    for argument in arguments[arguments.index(flag) + 1:]:
        if argument.startswith("--"):
            break
        values.append(argument)
    return values


def skill_names() -> list[str]:
    roots: list[Path] = [Path(os.environ["CLAUDE_CONFIG_DIR"]) / "skills", Path.cwd() / ".claude" / "skills"]
    return sorted(path.name for root in roots if root.is_dir() for path in root.iterdir() if path.is_dir())


def resumed_session_file(arguments: list[str]) -> Path | None:
    """Where the real CLI looks for the session named by `--resume`: under the work folder's project name."""
    session_ids: list[str] = values_after(arguments, "--resume")
    if not session_ids:
        return None
    project_name: str = re.sub(r"[^A-Za-z0-9]", "-", str(Path.cwd()))
    return Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / project_name / f"{session_ids[0]}.jsonl"


def request_usage(input_tokens: int, cache_read: int, cache_write_5m: int, cache_write_1h: int,
                  output_tokens: int = 1) -> dict[str, object]:
    """Usage in the API's shape; on a request the output count is a placeholder, on a turn's result it is real."""
    return {
        "input_tokens": input_tokens, "cache_read_input_tokens": cache_read,
        "cache_creation_input_tokens": cache_write_5m + cache_write_1h,
        "cache_creation": {"ephemeral_5m_input_tokens": cache_write_5m, "ephemeral_1h_input_tokens": cache_write_1h},
        "output_tokens": output_tokens,
    }


def assistant(model: str, block: dict[str, object], parent_tool_use_id: str | None = None, context_tokens: int = 1000,
              usage: dict[str, object] | None = None) -> None:
    emit({
        "type": "assistant",
        "parent_tool_use_id": parent_tool_use_id,
        "message": {
            "id": f"msg_{time.monotonic_ns()}",
            "model": model,
            "content": [block],
            "usage": usage or {"input_tokens": 10, "cache_read_input_tokens": context_tokens, "cache_creation_input_tokens": 0, "output_tokens": 1},
        },
    })


def tool_use(tool_use_id: str, name: str, tool_input: dict[str, object]) -> dict[str, object]:
    return {"type": "tool_use", "id": tool_use_id, "name": name, "input": tool_input}


def result(model: str, cost_by_model: dict[str, float], subtype: str = "success", is_error: bool = False,
           api_error_status: int | None = None, text: str = "done",
           turn_usage: dict[str, object] | None = None, model_usage: dict[str, dict[str, object]] | None = None) -> None:
    """A turn's result; `model_usage`, when given, replaces the placeholder usage table built from `cost_by_model`."""
    usage_table: dict[str, dict[str, object]] = model_usage or {
        name: {"inputTokens": 100, "outputTokens": 50, "cacheReadInputTokens": 1000,
               "cacheCreationInputTokens": 10, "costUSD": cost, "costBasis": "list"}
        for name, cost in cost_by_model.items()
    }
    emit({
        "type": "result",
        "subtype": subtype,
        "is_error": is_error,
        "api_error_status": api_error_status,
        "num_turns": 3,
        "duration_ms": 1200,
        "result": text,
        "total_cost_usd": sum(float(usage["costUSD"]) for usage in usage_table.values()),  # type: ignore[arg-type]
        "permission_denials": [],
        "usage": turn_usage or {},
        "modelUsage": usage_table,
    })


def model_usage_entry(input_tokens: int, output_tokens: int, cache_read: int, cache_write_5m: int, cache_write_1h: int,
                      cost_usd: float) -> dict[str, object]:
    return {
        "inputTokens": input_tokens, "outputTokens": output_tokens, "cacheReadInputTokens": cache_read,
        "cacheCreationInputTokens": cache_write_5m + cache_write_1h,
        "cacheCreationEphemeral5mInputTokens": cache_write_5m, "cacheCreationEphemeral1hInputTokens": cache_write_1h,
        "costUSD": cost_usd, "costBasis": "list",
    }


def play_fix(model: str) -> None:
    assistant(model, tool_use("toolu_edit", "Write", {"file_path": "answer.txt"}))
    Path("answer.txt").write_text("fixed\n", encoding="utf-8")
    result(model, {model: 0.5})


def play_use_case_tool(model: str) -> None:
    """Fix the task only when the tool the case brings along is configured for this session."""
    assistant(model, tool_use("toolu_edit", "Write", {"file_path": "answer.txt"}))
    answer: str = "fixed" if os.environ.get(CASE_TOOL_VARIABLE) else "the case tool is missing"
    Path("answer.txt").write_text(f"{answer}\n", encoding="utf-8")
    result(model, {model: 0.5})


def play_delegate(model: str) -> None:
    assistant(model, tool_use("toolu_spawn", "Agent", {"subagent_type": "general-purpose", "description": "Fix it"}), context_tokens=4000)
    assistant(SUBAGENT_MODEL, tool_use("toolu_child_write", "Write", {"file_path": "answer.txt"}), parent_tool_use_id="toolu_spawn")
    Path("answer.txt").write_text("fixed\n", encoding="utf-8")
    result(model, {model: 0.4, SUBAGENT_MODEL: 0.1})


def play_delegate_on_session_model(model: str) -> None:
    """A background subagent on the session model whose completion wakes the session for a second turn.

    The costs are the CLI's list prices for claude-opus-5-5 (dollars per million tokens: input 4,
    output 20, cache read 0.2, five-minute cache write 5, one-hour cache write 8). The main
    conversation made 12 input, 3,000 output, 45,000 cache-read and 6,000 one-hour cache-write
    tokens, $0.117048; the subagent made the rest, $0.102040, of the $0.219088 total.
    """
    assistant(model, tool_use("toolu_spawn", "Agent", {"subagent_type": "general-purpose", "description": "Fix it"}),
              usage=request_usage(input_tokens=10, cache_read=20_000, cache_write_5m=0, cache_write_1h=5_000))
    assistant(model, tool_use("toolu_child_read", "Read", {"file_path": "README.md"}), parent_tool_use_id="toolu_spawn",
              usage=request_usage(input_tokens=6, cache_read=0, cache_write_5m=10_000, cache_write_1h=0))
    assistant(model, tool_use("toolu_child_write", "Write", {"file_path": "answer.txt"}), parent_tool_use_id="toolu_spawn",
              usage=request_usage(input_tokens=4, cache_read=10_000, cache_write_5m=2_000, cache_write_1h=0))
    Path("answer.txt").write_text("fixed\n", encoding="utf-8")
    result(model, {}, text="Waiting for the subagent.",
           turn_usage=request_usage(input_tokens=10, cache_read=20_000, cache_write_5m=0, cache_write_1h=5_000, output_tokens=2_000),
           model_usage={model: model_usage_entry(20, 4_000, 30_000, 12_000, 5_000, cost_usd=0.18608)})
    assistant(model, {"type": "text", "text": "The subagent fixed it."},
              usage=request_usage(input_tokens=2, cache_read=25_000, cache_write_5m=0, cache_write_1h=1_000))
    result(model, {}, text="The subagent fixed it.",
           turn_usage=request_usage(input_tokens=2, cache_read=25_000, cache_write_5m=0, cache_write_1h=1_000, output_tokens=1_000),
           model_usage={model: model_usage_entry(22, 5_000, 55_000, 12_000, 6_000, cost_usd=0.219088)})


def play_recall(model: str) -> None:
    """Fix the answer and close with the last thing the resumed conversation's assistant said."""
    session_file: Path | None = resumed_session_file(sys.argv[1:])
    last_text: str = "no earlier conversation"
    if session_file is not None:
        for line in session_file.read_text(encoding="utf-8").splitlines():
            record: dict[str, object] = json.loads(line)
            if record["type"] == "assistant":
                for block in record["message"]["content"]:
                    if block["type"] == "text":
                        last_text = block["text"]
    Path("answer.txt").write_text("fixed\n", encoding="utf-8")
    assistant(model, {"type": "text", "text": last_text})
    result(model, {model: 0.3}, text=last_text)


def play_noop(model: str) -> None:
    assistant(model, {"type": "text", "text": "Nothing to change."})
    result(model, {model: 0.2}, text="Nothing to change.")


def play_hang(model: str) -> None:
    def end_turn(signal_number: int, frame: FrameType | None) -> None:
        result(model, {model: 0.3}, text="interrupted")
        sys.exit(0)

    signal.signal(signal.SIGINT, end_turn)
    assistant(model, {"type": "text", "text": "Thinking."})
    while True:
        time.sleep(0.05)


def play_ignore_interrupt(model: str) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    assistant(model, {"type": "text", "text": "Thinking."})
    while True:
        time.sleep(0.05)


def play_rate_limit(model: str) -> None:
    emit({"type": "system", "subtype": "api_retry", "attempt": 1, "error_status": 429, "error": "rate_limit"})
    result(model, {model: 0.0}, subtype="error_during_execution", is_error=True, api_error_status=429)


def play_crash(model: str) -> None:
    sys.exit(1)


def play_skill_then_skill(model: str) -> None:
    assistant(model, tool_use("toolu_route", "Skill", {"skill": "using-superpowers"}))
    assistant(model, tool_use("toolu_load", "Skill", {"skill": "subagent-delegation"}))
    while True:
        time.sleep(0.05)


def play_skill_then_read(model: str) -> None:
    assistant(model, tool_use("toolu_route", "Skill", {"skill": "using-superpowers"}))
    assistant(model, tool_use("toolu_read", "Read", {"file_path": "README.md"}))
    while True:
        time.sleep(0.05)


SCENARIOS: dict[str, Callable[[str], None]] = {
    "fix": play_fix,
    "delegate": play_delegate,
    "delegate-on-session-model": play_delegate_on_session_model,
    "use-case-tool": play_use_case_tool,
    "noop": play_noop,
    "recall": play_recall,
    "hang": play_hang,
    "ignore-interrupt": play_ignore_interrupt,
    "rate-limit": play_rate_limit,
    "crash": play_crash,
    "skill-then-skill": play_skill_then_skill,
    "skill-then-read": play_skill_then_read,
}


def main(arguments: list[str]) -> int:
    if "--version" in arguments:
        print(f"{VERSION} (Claude Code)")
        return 0
    session_file: Path | None = resumed_session_file(arguments)
    if session_file is not None and not session_file.is_file():
        print(f"No conversation found with session ID: {session_file.stem}", file=sys.stderr)
        return 1
    prompt: str = arguments[arguments.index("--print") + 1]
    model: str = arguments[arguments.index("--model") + 1]
    disallowed: set[str] = set(values_after(arguments, "--disallowedTools"))
    if "Agent" in disallowed:
        disallowed.add(LISTED_DELEGATION_TOOL)
    tools: list[str] = [tool for tool in BUILT_IN_TOOLS if tool not in disallowed]
    scenario: str = next(word.split(":", 1)[1] for word in prompt.split() if word.startswith("FAKE:"))
    emit({"type": "system", "subtype": "init", "model": model, "claude_code_version": VERSION,
          "tools": tools, "skills": skill_names(), "cwd": str(Path.cwd())})
    SCENARIOS[scenario](model)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
