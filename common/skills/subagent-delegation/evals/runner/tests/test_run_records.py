import json
import tempfile
import unittest
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cost_split import UnsplitCause
from delegation_eval.run_records import RunRecord, RunStore
from delegation_eval.statistics import subagent_cost_usd
from delegation_eval.transcript import TokenCounts
from tests.support import SESSION_MODEL, make_record, make_spend, make_tokens

# The shape `records.jsonl` had before token counts were kept by billed kind.
RECORD_STORED_BEFORE_TOKEN_COUNTS: dict[str, object] = {
    "key": {"case": "review", "arm": "no_skill", "repeat": 1}, "outcome": "passed", "case_kind": "past-task",
    "delegation_expectation": "direct", "end_state": "completed", "failed_checks": [], "cost_usd": 2.3,
    "duration_seconds": 300.0, "num_turns": 24, "parent_context_peak_tokens": 120000, "spawn_count": 1,
    "nested_spawn_count": 0, "session_model": SESSION_MODEL, "subagent_models": [SESSION_MODEL],
    "spend_by_model": [{"model": SESSION_MODEL, "input_tokens": 48, "output_tokens": 44854,
                        "cache_read_tokens": 1729684, "cache_creation_tokens": 155982, "cost_usd": 2.3,
                        "cost_basis": "list"}],
    "evaluated_skill_invoked": False,
}


class RunRecordStorageTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.suite_dir: Path = Path(scratch.name)
        self.store: RunStore = RunStore(self.suite_dir)

    def test_a_record_stored_before_token_counts_loads_and_reads_as_unsplit(self) -> None:
        (self.suite_dir / "records.jsonl").write_text(json.dumps(RECORD_STORED_BEFORE_TOKEN_COUNTS) + "\n", encoding="utf-8")

        record: RunRecord = self.store.load_records()[0]

        self.assertEqual(record.cost_usd, 2.3)
        self.assertIsNone(record.spend_by_model[0].tokens)
        self.assertIs(subagent_cost_usd(record), UnsplitCause.TOKENS_NOT_RECORDED)

    def test_token_counts_survive_storage(self) -> None:
        main_conversation: TokenCounts = make_tokens(input_tokens=12, output_tokens=3_000, cache_read=45_000, cache_write_1h=6_000)
        record: RunRecord = make_record(
            "review", Arm.NO_SKILL, spawn_count=1, subagent_models=(SESSION_MODEL,),
            spend_by_model=(make_spend(
                SESSION_MODEL, 0.219088,
                tokens=make_tokens(input_tokens=22, output_tokens=5_000, cache_read=55_000, cache_write_5m=12_000, cache_write_1h=6_000),
                main_conversation_tokens=main_conversation,
            ),),
        )

        self.store.append(record)

        self.assertEqual(self.store.load_records(), [record])


if __name__ == "__main__":
    unittest.main()
