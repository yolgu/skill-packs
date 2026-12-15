import json
import unittest
from pathlib import Path

from delegation_eval.trigger import (
    TriggerDecision,
    TriggerObserver,
    TriggerQuery,
    TriggerRun,
    TriggerScore,
    load_trigger_queries,
    score_trigger_runs,
    split_queries,
)

SKILL: str = "subagent-delegation"
QUERIES_FILE: Path = Path(__file__).resolve().parents[2] / "trigger-eval.json"


def tool_line(name: str, tool_input: dict[str, object], parent_tool_use_id: str | None = None) -> str:
    return json.dumps({
        "type": "assistant", "parent_tool_use_id": parent_tool_use_id,
        "message": {"content": [{"type": "tool_use", "id": "toolu_x", "name": name, "input": tool_input}]},
    })


def decide(lines: list[str]) -> TriggerDecision | None:
    observer: TriggerObserver = TriggerObserver(SKILL)
    for line in lines:
        if observer.observe(line):
            break
    return observer.decision


class TriggerObserverTest(unittest.TestCase):
    def test_loading_the_skill_after_the_routing_skill_counts(self) -> None:
        lines: list[str] = [tool_line("Skill", {"skill": "using-superpowers"}), tool_line("Skill", {"skill": SKILL})]

        self.assertEqual(decide(lines), TriggerDecision.TRIGGERED)

    def test_a_plugin_prefixed_name_and_a_direct_read_of_the_skill_file_count(self) -> None:
        self.assertEqual(decide([tool_line("Skill", {"skill": f"pack:{SKILL}"})]), TriggerDecision.TRIGGERED)
        self.assertEqual(
            decide([tool_line("Read", {"file_path": f"/home/u/.claude/skills/{SKILL}/SKILL.md"})]), TriggerDecision.TRIGGERED
        )

    def test_starting_work_without_loading_the_skill_is_a_miss(self) -> None:
        lines: list[str] = [tool_line("Skill", {"skill": "using-superpowers"}), tool_line("Grep", {"pattern": "x"}),
                            tool_line("Skill", {"skill": SKILL})]

        self.assertEqual(decide(lines), TriggerDecision.NOT_TRIGGERED)

    def test_answering_without_any_tool_is_a_miss(self) -> None:
        self.assertEqual(decide([json.dumps({"type": "result", "subtype": "success"})]), TriggerDecision.NOT_TRIGGERED)

    def test_a_subagent_loading_the_skill_does_not_count_for_the_parent(self) -> None:
        self.assertIsNone(decide([tool_line("Skill", {"skill": SKILL}, parent_tool_use_id="toolu_spawn")]))

    def test_undecided_until_a_line_settles_it(self) -> None:
        self.assertIsNone(decide([tool_line("Skill", {"skill": "using-superpowers"}), "not json"]))


class TriggerQueryTest(unittest.TestCase):
    def test_the_shipped_queries_load_and_split_sixty_forty_within_each_kind(self) -> None:
        queries: tuple[TriggerQuery, ...] = load_trigger_queries(QUERIES_FILE)
        train, validation = split_queries(queries)

        self.assertEqual(len(queries), 22)
        self.assertEqual(sorted(query.text for query in train + validation), sorted(query.text for query in queries))
        kinds: dict[str, tuple[int, int]] = {
            kind: (sum(1 for query in train if query.kind == kind), sum(1 for query in validation if query.kind == kind))
            for kind in {query.kind for query in queries}
        }
        self.assertEqual(kinds, {"considers-delegation": (5, 3), "tempts-delegation": (4, 2), "simple-direct": (5, 3)})
        self.assertEqual(split_queries(queries), (train, validation))


class TriggerScoreTest(unittest.TestCase):
    def test_scores_queries_by_majority_and_reports_false_and_missed_triggers_by_run(self) -> None:
        should: TriggerQuery = TriggerQuery(kind="considers-delegation", text="split this across agents", should_trigger=True)
        should_not: TriggerQuery = TriggerQuery(kind="simple-direct", text="rename this variable", should_trigger=False)
        runs: list[TriggerRun] = [
            TriggerRun(should, 1, TriggerDecision.TRIGGERED), TriggerRun(should, 2, TriggerDecision.TRIGGERED),
            TriggerRun(should, 3, TriggerDecision.NOT_TRIGGERED),
            TriggerRun(should_not, 1, TriggerDecision.TRIGGERED), TriggerRun(should_not, 2, TriggerDecision.TRIGGERED),
            TriggerRun(should_not, 3, None),
        ]

        score: TriggerScore = score_trigger_runs(runs)

        self.assertEqual((score.correct_queries, score.queries), (1, 2))
        self.assertEqual(score.wrong_queries, ("rename this variable",))
        self.assertEqual(score.false_trigger_rate, 1.0)
        self.assertAlmostEqual(score.missed_trigger_rate or 0.0, 1 / 3)
        simple: dict[str, int] = {
            kind_score.kind: kind_score.undecided_runs for kind_score in score.by_kind
        }
        self.assertEqual(simple, {"considers-delegation": 0, "simple-direct": 1})

    def test_a_query_with_no_decided_run_is_not_counted_as_right(self) -> None:
        query: TriggerQuery = TriggerQuery(kind="simple-direct", text="q", should_trigger=False)

        self.assertEqual(score_trigger_runs([TriggerRun(query, 1, None)]).correct_queries, 0)


if __name__ == "__main__":
    unittest.main()
