"""Turns a Claude Code headless transcript (stream-json lines) into run metrics.

This module is the only place that knows the transcript's shape. Grading scripts,
statistics, and reports read the metrics it produces.

Facts the parsing relies on, from the Claude Code headless documentation:
- Messages of the main conversation carry `parent_tool_use_id: null`; a subagent's
  messages carry the ID of the Agent tool call that started it.
- Assistant messages that share a `message.id` belong to one model request and repeat
  its usage, so a request is counted once.
- Per-request input and cache token counts are accurate; per-request output counts are
  placeholders. Totals and costs therefore come from the `result` messages.

Seen on Claude Code 2.1.335, checked against stored runs on 2026-12-10:
- Each `result` message's `usage` covers the main conversation's requests of that turn only,
  output included. A turn the budget limit ends reports an empty `usage`, so the main
  conversation's output is known only when the results' input and cache counts add up to
  those of its requests.
- Cache writes come in two lifetimes billed at different prices: the main conversation
  writes one-hour entries, subagents write five-minute entries.

Seen on Claude Code 2.1.335:
- A subagent is started in the background even when the call does not ask for it. The
  parent's turn ends, and the subagent's completion starts another turn, so one run
  can end with several `result` messages. Cost and per-model usage on each are session
  totals; turn counts and durations are per turn.
- The session lists its delegation tool as `Task`; the call itself is named `Agent`.
"""

import dataclasses
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

# The delegation tool goes by both names: permission rules and the documentation say `Agent`,
# while a 2.1.335 session lists it as `Task` in its opening message.
SPAWN_TOOL_NAMES: frozenset[str] = frozenset({"Agent", "Task"})
SKILL_TOOL_NAME: str = "Skill"
READ_TOOL_NAME: str = "Read"
SHELL_TOOL_NAME: str = "Bash"
SYNTHETIC_MODEL_NAME: str = "<synthetic>"
RATE_LIMIT_ERROR: str = "rate_limit"
RATE_LIMIT_STATUS: int = 429
SLEEP_COMMAND: re.Pattern[str] = re.compile(r"(^|[;&|]\s*)sleep\s+\d")


class EndState(StrEnum):
    COMPLETED = "completed"
    MAX_TURNS = "max_turns"
    MAX_BUDGET = "max_budget"
    EXECUTION_ERROR = "execution_error"
    TIMEOUT = "timeout"


@dataclass(frozen=True)
class SubagentRun:
    tool_use_id: str
    subagent_type: str | None
    description: str | None
    requested_model: str | None
    observed_models: tuple[str, ...]
    background: bool
    nested: bool


@dataclass(frozen=True)
class TokenCounts:
    """Tokens by the kinds that are billed at different prices."""

    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_5m_tokens: int
    cache_write_1h_tokens: int

    def __add__(self, other: "TokenCounts") -> "TokenCounts":
        return TokenCounts(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            cache_read_tokens=self.cache_read_tokens + other.cache_read_tokens,
            cache_write_5m_tokens=self.cache_write_5m_tokens + other.cache_write_5m_tokens,
            cache_write_1h_tokens=self.cache_write_1h_tokens + other.cache_write_1h_tokens,
        )

    def without_output(self) -> "TokenCounts":
        return dataclasses.replace(self, output_tokens=0)

    def fits_within(self, other: "TokenCounts") -> bool:
        return all(
            getattr(self, field.name) <= getattr(other, field.name) for field in dataclasses.fields(TokenCounts)
        )


NO_TOKENS: TokenCounts = TokenCounts(
    input_tokens=0, output_tokens=0, cache_read_tokens=0, cache_write_5m_tokens=0, cache_write_1h_tokens=0
)


@dataclass(frozen=True)
class ModelSpend:
    """What one model was billed for in a run, and how much of it the main conversation made.

    `tokens` is None when the usage table did not split cache writes by lifetime, and in
    records stored before it was kept. `main_conversation_tokens` is None when the
    transcript does not account for the main conversation's part of this model.
    """

    model: str
    tokens: TokenCounts | None
    main_conversation_tokens: TokenCounts | None
    cost_usd: float
    cost_basis: str | None


@dataclass(frozen=True)
class RunMetrics:
    end_state: EndState
    ended_by_rate_limit: bool
    harness_version: str | None
    session_model: str | None
    available_skills: tuple[str, ...]
    available_tools: tuple[str, ...]
    skills_invoked: tuple[str, ...]
    subagent_runs: tuple[SubagentRun, ...]
    parent_tool_call_count: int
    subagent_tool_call_count: int
    parent_context_peak_tokens: int
    duplicate_read_paths: tuple[str, ...]
    sleep_wait_count: int
    rate_limit_retry_count: int
    permission_denial_count: int
    unparsed_line_count: int
    num_turns: int | None
    duration_ms: int | None
    total_cost_usd: float | None
    spend_by_model: tuple[ModelSpend, ...]
    final_message: str

    def to_json(self) -> dict[str, object]:
        return dataclasses.asdict(self)


def parse_transcript_file(transcript_file: Path, timed_out: bool) -> RunMetrics:
    with transcript_file.open(encoding="utf-8") as lines:
        return parse_transcript(lines, timed_out)


def parse_transcript(lines: Iterable[str], timed_out: bool) -> RunMetrics:
    """Read every transcript line and summarize the run.

    `timed_out` is the runner's own knowledge: a run it had to stop reports a
    timeout whatever the transcript's last message says.
    """
    reader: _TranscriptReader = _TranscriptReader()
    for line in lines:
        stripped: str = line.strip()
        if stripped:
            reader.read_line(stripped)
    return reader.to_metrics(timed_out)


class _TranscriptReader:
    def __init__(self) -> None:
        self._init: dict[str, object] = {}
        self._results: list[dict[str, object]] = []
        self._backgrounded_tool_use_ids: set[str] = set()
        self._seen_tool_use_ids: set[str] = set()
        self._spawn_inputs: dict[str, dict[str, object]] = {}
        self._spawn_is_nested: dict[str, bool] = {}
        self._models_by_parent: dict[str, list[str]] = {}
        self._main_requests: dict[str, tuple[str, TokenCounts | None]] = {}
        self._skills_invoked: list[str] = []
        self._parent_read_paths: set[str] = set()
        self._subagent_read_paths: set[str] = set()
        self._parent_tool_call_count: int = 0
        self._subagent_tool_call_count: int = 0
        self._parent_context_peak_tokens: int = 0
        self._sleep_wait_count: int = 0
        self._rate_limit_retry_count: int = 0
        self._unparsed_line_count: int = 0
        self._last_parent_text: str = ""
        self._last_assistant_error: str | None = None

    def read_line(self, line: str) -> None:
        try:
            event: object = json.loads(line)
        except json.JSONDecodeError:
            self._unparsed_line_count += 1
            return
        if not isinstance(event, dict):
            self._unparsed_line_count += 1
            return
        event_type: object = event.get("type")
        if event_type == "system":
            self._read_system_event(event)
        elif event_type == "assistant":
            self._read_assistant_event(event)
        elif event_type == "result":
            self._results.append(event)

    def _read_system_event(self, event: dict[str, object]) -> None:
        subtype: object = event.get("subtype")
        if subtype == "init":
            self._init = self._init or event
        elif subtype == "task_started":
            tool_use_id: str | None = _text(event.get("tool_use_id"))
            if tool_use_id is not None and event.get("is_backgrounded") is True:
                self._backgrounded_tool_use_ids.add(tool_use_id)
        elif subtype == "api_retry":
            if event.get("error") == RATE_LIMIT_ERROR or event.get("error_status") == RATE_LIMIT_STATUS:
                self._rate_limit_retry_count += 1

    def _read_assistant_event(self, event: dict[str, object]) -> None:
        parent_tool_use_id: str | None = _text(event.get("parent_tool_use_id"))
        message: dict[str, object] = _mapping(event.get("message"))
        model: str | None = _text(message.get("model"))
        if parent_tool_use_id is None:
            self._last_assistant_error = _text(event.get("error"))
            self._raise_parent_context_peak(_mapping(message.get("usage")))
            message_id: str | None = _text(message.get("id"))
            if message_id is not None and model is not None and model != SYNTHETIC_MODEL_NAME:
                self._main_requests.setdefault(message_id, (model, _request_tokens(_mapping(message.get("usage")))))
        elif model is not None and model != SYNTHETIC_MODEL_NAME:
            observed: list[str] = self._models_by_parent.setdefault(parent_tool_use_id, [])
            if model not in observed:
                observed.append(model)
        for block in _items(message.get("content")):
            block_fields: dict[str, object] = _mapping(block)
            block_type: object = block_fields.get("type")
            if block_type == "text" and parent_tool_use_id is None:
                self._last_parent_text = _text(block_fields.get("text")) or self._last_parent_text
            elif block_type == "tool_use":
                self._read_tool_use(block_fields, parent_tool_use_id)

    def _raise_parent_context_peak(self, usage: dict[str, object]) -> None:
        request_context_tokens: int = (
            _integer(usage.get("input_tokens"))
            + _integer(usage.get("cache_read_input_tokens"))
            + _integer(usage.get("cache_creation_input_tokens"))
        )
        self._parent_context_peak_tokens = max(self._parent_context_peak_tokens, request_context_tokens)

    def _read_tool_use(self, block: dict[str, object], parent_tool_use_id: str | None) -> None:
        tool_use_id: str | None = _text(block.get("id"))
        tool_name: str | None = _text(block.get("name"))
        if tool_use_id is None or tool_name is None or tool_use_id in self._seen_tool_use_ids:
            return
        self._seen_tool_use_ids.add(tool_use_id)
        tool_input: dict[str, object] = _mapping(block.get("input"))
        called_by_parent: bool = parent_tool_use_id is None
        if called_by_parent:
            self._parent_tool_call_count += 1
        else:
            self._subagent_tool_call_count += 1

        if tool_name in SPAWN_TOOL_NAMES:
            self._spawn_inputs[tool_use_id] = tool_input
            self._spawn_is_nested[tool_use_id] = not called_by_parent
        elif tool_name == READ_TOOL_NAME:
            file_path: str | None = _text(tool_input.get("file_path"))
            if file_path is not None:
                (self._parent_read_paths if called_by_parent else self._subagent_read_paths).add(file_path)
        elif tool_name == SKILL_TOOL_NAME and called_by_parent:
            skill_name: str | None = _text(tool_input.get("skill"))
            if skill_name is not None:
                self._skills_invoked.append(skill_name)
        elif tool_name == SHELL_TOOL_NAME and called_by_parent:
            command: str = _text(tool_input.get("command")) or ""
            if SLEEP_COMMAND.search(command):
                self._sleep_wait_count += 1

    def to_metrics(self, timed_out: bool) -> RunMetrics:
        result: dict[str, object] = self._results[-1] if self._results else {}
        end_state: EndState = self._end_state(timed_out)
        return RunMetrics(
            end_state=end_state,
            ended_by_rate_limit=end_state is EndState.EXECUTION_ERROR and self._hit_rate_limit(result),
            harness_version=_text(self._init.get("claude_code_version")),
            session_model=_text(self._init.get("model")),
            available_skills=_texts(self._init.get("skills")),
            available_tools=_texts(self._init.get("tools")),
            skills_invoked=tuple(self._skills_invoked),
            subagent_runs=self._subagent_runs(),
            parent_tool_call_count=self._parent_tool_call_count,
            subagent_tool_call_count=self._subagent_tool_call_count,
            parent_context_peak_tokens=self._parent_context_peak_tokens,
            duplicate_read_paths=tuple(sorted(self._parent_read_paths & self._subagent_read_paths)),
            sleep_wait_count=self._sleep_wait_count,
            rate_limit_retry_count=self._rate_limit_retry_count,
            permission_denial_count=len(_items(result.get("permission_denials"))),
            unparsed_line_count=self._unparsed_line_count,
            num_turns=self._sum_over_turns("num_turns"),
            duration_ms=self._sum_over_turns("duration_ms"),
            total_cost_usd=_optional_number(result.get("total_cost_usd")),
            spend_by_model=self._spend_by_model(_mapping(result.get("modelUsage"))),
            final_message=_text(result.get("result")) or self._last_parent_text,
        )

    def _end_state(self, timed_out: bool) -> EndState:
        if timed_out:
            return EndState.TIMEOUT
        if not self._results:
            return EndState.EXECUTION_ERROR
        subtypes: list[object] = [result.get("subtype") for result in self._results]
        if "error_max_turns" in subtypes:
            return EndState.MAX_TURNS
        if "error_max_budget_usd" in subtypes:
            return EndState.MAX_BUDGET
        last_result: dict[str, object] = self._results[-1]
        if last_result.get("subtype") == "success" and last_result.get("is_error") is not True:
            return EndState.COMPLETED
        return EndState.EXECUTION_ERROR

    def _sum_over_turns(self, field: str) -> int | None:
        """Turn counts and durations are reported per turn; a run's value is their sum."""
        if not self._results:
            return None
        return sum(_integer(result.get(field)) for result in self._results)

    def _hit_rate_limit(self, result: dict[str, object]) -> bool:
        return result.get("api_error_status") == RATE_LIMIT_STATUS or self._last_assistant_error == RATE_LIMIT_ERROR

    def _spend_by_model(self, model_usage: dict[str, object]) -> tuple[ModelSpend, ...]:
        main_tokens: TokenCounts | None = self._main_conversation_tokens()
        main_models: set[str] = {model for model, _ in self._main_requests.values()}
        spends: list[ModelSpend] = []
        for model, raw_usage in model_usage.items():
            usage: dict[str, object] = _mapping(raw_usage)
            tokens: TokenCounts | None = _model_usage_tokens(usage)
            main_share: TokenCounts | None
            if main_tokens is None:
                main_share = None
            elif not any(is_same_model(model, main_model) for main_model in main_models):
                main_share = NO_TOKENS
            elif len(main_models) == 1 and (tokens is None or main_tokens.fits_within(tokens)):
                main_share = main_tokens
            else:
                # Output counts are not reported per model, so a main conversation on two models cannot be split.
                main_share = None
            spends.append(
                ModelSpend(
                    model=model,
                    tokens=tokens,
                    main_conversation_tokens=main_share,
                    cost_usd=_optional_number(usage.get("costUSD")) or 0.0,
                    cost_basis=_text(usage.get("costBasis")),
                )
            )
        return tuple(spends)

    def _main_conversation_tokens(self) -> TokenCounts | None:
        """The main conversation's tokens over all turns, when its requests and its results agree."""
        reported: TokenCounts | None = NO_TOKENS
        for result in self._results:
            turn_tokens: TokenCounts | None = _request_tokens(_mapping(result.get("usage")))
            reported = None if reported is None or turn_tokens is None else reported + turn_tokens
        requested: TokenCounts | None = NO_TOKENS
        for _, request_tokens in self._main_requests.values():
            requested = None if requested is None or request_tokens is None else requested + request_tokens
        if reported is None or requested is None or reported.without_output() != requested.without_output():
            return None
        return reported

    def _subagent_runs(self) -> tuple[SubagentRun, ...]:
        return tuple(
            SubagentRun(
                tool_use_id=tool_use_id,
                subagent_type=_text(tool_input.get("subagent_type")),
                description=_text(tool_input.get("description")),
                requested_model=_text(tool_input.get("model")),
                observed_models=tuple(self._models_by_parent.get(tool_use_id, [])),
                background=tool_input.get("run_in_background") is True or tool_use_id in self._backgrounded_tool_use_ids,
                nested=self._spawn_is_nested[tool_use_id],
            )
            for tool_use_id, tool_input in self._spawn_inputs.items()
        )


def is_same_model(first: str, second: str) -> bool:
    """Model names differ by date or context-window suffixes between the session line and the usage table."""
    first_base: str = first.split("[", 1)[0]
    second_base: str = second.split("[", 1)[0]
    return first_base.startswith(second_base) or second_base.startswith(first_base)


def _request_tokens(usage: dict[str, object]) -> TokenCounts | None:
    """Tokens of a request or a turn, in the API's usage shape; None when cache writes are not split by lifetime."""
    cache_writes: dict[str, object] = _mapping(usage.get("cache_creation"))
    return _token_counts(
        input_tokens=usage.get("input_tokens"),
        output_tokens=usage.get("output_tokens"),
        cache_read_tokens=usage.get("cache_read_input_tokens"),
        cache_write_tokens=usage.get("cache_creation_input_tokens"),
        cache_write_5m_tokens=cache_writes.get("ephemeral_5m_input_tokens"),
        cache_write_1h_tokens=cache_writes.get("ephemeral_1h_input_tokens"),
    )


def _model_usage_tokens(usage: dict[str, object]) -> TokenCounts | None:
    """Tokens of one model in the result's usage table; None when cache writes are not split by lifetime."""
    return _token_counts(
        input_tokens=usage.get("inputTokens"),
        output_tokens=usage.get("outputTokens"),
        cache_read_tokens=usage.get("cacheReadInputTokens"),
        cache_write_tokens=usage.get("cacheCreationInputTokens"),
        cache_write_5m_tokens=usage.get("cacheCreationEphemeral5mInputTokens"),
        cache_write_1h_tokens=usage.get("cacheCreationEphemeral1hInputTokens"),
    )


def _token_counts(
    input_tokens: object,
    output_tokens: object,
    cache_read_tokens: object,
    cache_write_tokens: object,
    cache_write_5m_tokens: object,
    cache_write_1h_tokens: object,
) -> TokenCounts | None:
    counts: TokenCounts = TokenCounts(
        input_tokens=_integer(input_tokens),
        output_tokens=_integer(output_tokens),
        cache_read_tokens=_integer(cache_read_tokens),
        cache_write_5m_tokens=_integer(cache_write_5m_tokens),
        cache_write_1h_tokens=_integer(cache_write_1h_tokens),
    )
    if counts.cache_write_5m_tokens + counts.cache_write_1h_tokens != _integer(cache_write_tokens):
        return None
    return counts


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _texts(value: object) -> tuple[str, ...]:
    return tuple(item for item in _items(value) if isinstance(item, str))


def _mapping(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _items(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def _integer(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _optional_integer(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _optional_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


@dataclass(frozen=True)
class ParentToolCall:
    name: str
    input: dict[str, object]


@dataclass(frozen=True)
class StreamStep:
    """What one transcript line means to someone following the main conversation live."""

    parent_tool_calls: tuple[ParentToolCall, ...]
    ends_run: bool


def read_stream_step(line: str) -> StreamStep:
    try:
        event: object = json.loads(line)
    except json.JSONDecodeError:
        return StreamStep(parent_tool_calls=(), ends_run=False)
    if not isinstance(event, dict):
        return StreamStep(parent_tool_calls=(), ends_run=False)
    if event.get("type") == "result":
        return StreamStep(parent_tool_calls=(), ends_run=True)
    if event.get("type") != "assistant" or event.get("parent_tool_use_id") is not None:
        return StreamStep(parent_tool_calls=(), ends_run=False)
    calls: list[ParentToolCall] = []
    for block in _items(_mapping(event.get("message")).get("content")):
        block_fields: dict[str, object] = _mapping(block)
        tool_name: str | None = _text(block_fields.get("name"))
        if block_fields.get("type") == "tool_use" and tool_name is not None:
            calls.append(ParentToolCall(name=tool_name, input=_mapping(block_fields.get("input"))))
    return StreamStep(parent_tool_calls=tuple(calls), ends_run=False)
