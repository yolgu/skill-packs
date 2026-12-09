import json
import unittest

from delegation_eval.transcript import EndState, RunMetrics, StreamStep, parse_transcript, read_stream_step

PARENT_MODEL: str = "claude-opus-5-5"
CHILD_MODEL: str = "claude-haiku-5-5"


def init_line(skills: list[str] | None = None, tools: list[str] | None = None) -> str:
    return json.dumps({
        "type": "system", "subtype": "init", "model": PARENT_MODEL, "claude_code_version": "2.1.335",
        "skills": skills or [], "tools": tools or [],
    })


def assistant_line(
    blocks: list[dict[str, object]],
    parent_tool_use_id: str | None = None,
    model: str = PARENT_MODEL,
    message_id: str = "msg_1",
    context_tokens: int = 0,
    error: str | None = None,
) -> str:
    event: dict[str, object] = {
        "type": "assistant",
        "parent_tool_use_id": parent_tool_use_id,
        "message": {
            "id": message_id, "model": model, "content": blocks,
            "usage": {"input_tokens": 5, "cache_read_input_tokens": context_tokens, "cache_creation_input_tokens": 0},
        },
    }
    if error is not None:
        event["error"] = error
    return json.dumps(event)


def tool_use(tool_use_id: str, name: str, tool_input: dict[str, object]) -> dict[str, object]:
    return {"type": "tool_use", "id": tool_use_id, "name": name, "input": tool_input}


def result_line(
    subtype: str = "success", is_error: bool = False, api_error_status: int | None = None,
    text: str = "All done.", num_turns: int = 7,
) -> str:
    return json.dumps({
        "type": "result", "subtype": subtype, "is_error": is_error, "api_error_status": api_error_status,
        "num_turns": num_turns, "duration_ms": 4200, "result": text, "total_cost_usd": 0.75,
        "permission_denials": [{"tool_name": "Bash"}],
        "modelUsage": {
            PARENT_MODEL: {"inputTokens": 10, "outputTokens": 20, "cacheReadInputTokens": 30,
                           "cacheCreationInputTokens": 40, "costUSD": 0.6, "costBasis": "list"},
            CHILD_MODEL: {"inputTokens": 1, "outputTokens": 2, "cacheReadInputTokens": 3,
                          "cacheCreationInputTokens": 4, "costUSD": 0.15, "costBasis": "list"},
        },
    })


class TranscriptParsingTest(unittest.TestCase):
    def test_counts_each_spawn_once_and_reads_the_model_its_subagent_ran_on(self) -> None:
        spawn: dict[str, object] = tool_use(
            "toolu_spawn", "Agent", {"subagent_type": "Explore", "description": "Find callers", "run_in_background": True}
        )
        lines: list[str] = [
            init_line(),
            assistant_line([spawn], message_id="msg_1"),
            assistant_line([spawn], message_id="msg_1"),
            assistant_line([tool_use("toolu_child", "Grep", {"pattern": "x"})], parent_tool_use_id="toolu_spawn", model=CHILD_MODEL),
            result_line(),
        ]

        metrics: RunMetrics = parse_transcript(lines, timed_out=False)

        self.assertEqual(len(metrics.subagent_runs), 1)
        self.assertEqual(metrics.subagent_runs[0].subagent_type, "Explore")
        self.assertEqual(metrics.subagent_runs[0].observed_models, (CHILD_MODEL,))
        self.assertTrue(metrics.subagent_runs[0].background)
        self.assertFalse(metrics.subagent_runs[0].nested)
        self.assertEqual(metrics.parent_tool_call_count, 1)
        self.assertEqual(metrics.subagent_tool_call_count, 1)

    def test_a_spawn_made_by_a_subagent_is_marked_nested(self) -> None:
        lines: list[str] = [
            assistant_line([tool_use("toolu_outer", "Agent", {})]),
            assistant_line([tool_use("toolu_inner", "Agent", {})], parent_tool_use_id="toolu_outer"),
        ]

        metrics: RunMetrics = parse_transcript(lines, timed_out=False)

        self.assertEqual([run.nested for run in metrics.subagent_runs], [False, True])

    def test_parent_context_peak_is_the_largest_parent_request_and_ignores_subagents(self) -> None:
        lines: list[str] = [
            assistant_line([], context_tokens=1_000),
            assistant_line([], context_tokens=9_000),
            assistant_line([], context_tokens=50_000, parent_tool_use_id="toolu_spawn"),
            assistant_line([], context_tokens=4_000),
        ]

        metrics: RunMetrics = parse_transcript(lines, timed_out=False)

        self.assertEqual(metrics.parent_context_peak_tokens, 9_005)

    def test_totals_and_final_message_come_from_the_result_message(self) -> None:
        metrics: RunMetrics = parse_transcript(
            [init_line(skills=["grilling"], tools=["Read", "Agent"]), result_line()], timed_out=False
        )

        self.assertEqual(metrics.end_state, EndState.COMPLETED)
        self.assertEqual(metrics.total_cost_usd, 0.75)
        self.assertEqual(metrics.num_turns, 7)
        self.assertEqual(metrics.final_message, "All done.")
        self.assertEqual(metrics.harness_version, "2.1.335")
        self.assertEqual(metrics.session_model, PARENT_MODEL)
        self.assertEqual(metrics.available_skills, ("grilling",))
        self.assertEqual(metrics.available_tools, ("Read", "Agent"))
        self.assertEqual(metrics.permission_denial_count, 1)
        self.assertEqual({spend.model: spend.cost_usd for spend in metrics.spend_by_model}, {PARENT_MODEL: 0.6, CHILD_MODEL: 0.15})

    def test_end_state_follows_the_result_subtype(self) -> None:
        expectations: dict[str, EndState] = {
            "success": EndState.COMPLETED,
            "error_max_turns": EndState.MAX_TURNS,
            "error_max_budget_usd": EndState.MAX_BUDGET,
            "error_during_execution": EndState.EXECUTION_ERROR,
        }
        for subtype, expected in expectations.items():
            with self.subTest(subtype=subtype):
                self.assertEqual(parse_transcript([result_line(subtype=subtype)], timed_out=False).end_state, expected)

    def test_a_run_that_was_woken_by_its_subagent_ends_with_several_results(self) -> None:
        lines: list[str] = [
            init_line(skills=["grilling"]),
            assistant_line([tool_use("toolu_spawn", "Agent", {"subagent_type": "Explore"})]),
            json.dumps({"type": "system", "subtype": "task_started", "tool_use_id": "toolu_spawn", "is_backgrounded": True}),
            init_line(skills=[]),
            result_line(text="Waiting for the subagent.", num_turns=2),
            result_line(text="Here is what it found.", num_turns=1),
        ]

        metrics: RunMetrics = parse_transcript(lines, timed_out=False)

        self.assertEqual(metrics.end_state, EndState.COMPLETED)
        self.assertEqual(metrics.num_turns, 3)
        self.assertEqual(metrics.duration_ms, 8400)
        self.assertEqual(metrics.total_cost_usd, 0.75)
        self.assertEqual(metrics.final_message, "Here is what it found.")
        self.assertEqual(metrics.available_skills, ("grilling",))
        self.assertTrue(metrics.subagent_runs[0].background)

    def test_a_limit_reached_in_any_turn_marks_the_run_even_if_a_later_turn_succeeds(self) -> None:
        lines: list[str] = [result_line(subtype="error_max_turns"), result_line()]

        self.assertEqual(parse_transcript(lines, timed_out=False).end_state, EndState.MAX_TURNS)

    def test_a_run_without_a_result_message_is_an_execution_error(self) -> None:
        self.assertEqual(parse_transcript([init_line()], timed_out=False).end_state, EndState.EXECUTION_ERROR)

    def test_a_run_the_runner_stopped_is_a_timeout_whatever_the_transcript_says(self) -> None:
        self.assertEqual(parse_transcript([result_line()], timed_out=True).end_state, EndState.TIMEOUT)

    def test_rate_limiting_is_recognised_from_the_final_status_and_the_retries(self) -> None:
        lines: list[str] = [
            json.dumps({"type": "system", "subtype": "api_retry", "error_status": 429, "error": "rate_limit"}),
            json.dumps({"type": "system", "subtype": "api_retry", "error_status": 529, "error": "overloaded"}),
            result_line(subtype="error_during_execution", is_error=True, api_error_status=429),
        ]

        metrics: RunMetrics = parse_transcript(lines, timed_out=False)

        self.assertTrue(metrics.ended_by_rate_limit)
        self.assertEqual(metrics.rate_limit_retry_count, 1)

    def test_a_completed_run_is_not_rate_limited_even_if_it_retried(self) -> None:
        lines: list[str] = [assistant_line([], error="rate_limit"), result_line()]

        self.assertFalse(parse_transcript(lines, timed_out=False).ended_by_rate_limit)

    def test_skills_are_listed_in_the_order_the_parent_loaded_them(self) -> None:
        lines: list[str] = [
            assistant_line([tool_use("toolu_1", "Skill", {"skill": "using-superpowers"})]),
            assistant_line([tool_use("toolu_2", "Skill", {"skill": "grill-with-tree"})]),
            assistant_line([tool_use("toolu_3", "Skill", {"skill": "code-principles"})], parent_tool_use_id="toolu_spawn"),
        ]

        self.assertEqual(parse_transcript(lines, timed_out=False).skills_invoked, ("using-superpowers", "grill-with-tree"))

    def test_reports_files_read_by_both_parent_and_subagent_and_parent_sleeps(self) -> None:
        lines: list[str] = [
            assistant_line([tool_use("toolu_1", "Read", {"file_path": "/repo/a.py"})]),
            assistant_line([tool_use("toolu_2", "Read", {"file_path": "/repo/b.py"})]),
            assistant_line([tool_use("toolu_3", "Read", {"file_path": "/repo/a.py"})], parent_tool_use_id="toolu_spawn"),
            assistant_line([tool_use("toolu_4", "Bash", {"command": "sleep 30 && cat out.txt"})]),
            assistant_line([tool_use("toolu_5", "Bash", {"command": "python3 -m unittest"})]),
        ]

        metrics: RunMetrics = parse_transcript(lines, timed_out=False)

        self.assertEqual(metrics.duplicate_read_paths, ("/repo/a.py",))
        self.assertEqual(metrics.sleep_wait_count, 1)

    def test_lines_that_are_not_json_are_counted_not_hidden(self) -> None:
        metrics: RunMetrics = parse_transcript(["warning: something", "", result_line()], timed_out=False)

        self.assertEqual(metrics.unparsed_line_count, 1)
        self.assertEqual(metrics.end_state, EndState.COMPLETED)

    def test_metrics_serialise_to_plain_json(self) -> None:
        metrics: RunMetrics = parse_transcript([assistant_line([tool_use("toolu_s", "Agent", {})]), result_line()], timed_out=False)

        payload: dict[str, object] = json.loads(json.dumps(metrics.to_json()))

        self.assertEqual(payload["end_state"], "completed")
        self.assertEqual(payload["subagent_runs"][0]["tool_use_id"], "toolu_s")  # type: ignore[index]


class StreamStepTest(unittest.TestCase):
    def test_reports_tool_calls_of_the_parent_only(self) -> None:
        parent_step: StreamStep = read_stream_step(assistant_line([tool_use("toolu_1", "Skill", {"skill": "x"})]))
        child_step: StreamStep = read_stream_step(
            assistant_line([tool_use("toolu_2", "Read", {})], parent_tool_use_id="toolu_spawn")
        )

        self.assertEqual([call.name for call in parent_step.parent_tool_calls], ["Skill"])
        self.assertEqual(child_step.parent_tool_calls, ())

    def test_the_result_message_ends_the_run(self) -> None:
        self.assertTrue(read_stream_step(result_line()).ends_run)
        self.assertFalse(read_stream_step("not json").ends_run)


if __name__ == "__main__":
    unittest.main()
