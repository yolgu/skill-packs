import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cost_split import UnsplitCause
from delegation_eval.run_records import RunKey, RunOutcome, RunRecord, RunStore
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

    def test_the_evaluated_skill_content_survives_storage_and_is_absent_from_older_records(self) -> None:
        record: RunRecord = make_record("review", Arm.NEW_SKILL, evaluated_skill_id="0123456789ab")
        self.store.append(record)
        with (self.suite_dir / "records.jsonl").open("a", encoding="utf-8") as records:
            records.write(json.dumps(RECORD_STORED_BEFORE_TOKEN_COUNTS) + "\n")

        stored, older = self.store.load_records()

        self.assertEqual(stored.evaluated_skill_id, "0123456789ab")
        self.assertIsNone(older.evaluated_skill_id)


class SetAsideRunTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.store: RunStore = RunStore(Path(scratch.name))
        self.superseded: RunStore = self.store.superseded("20261210T000000Z-turn-limit-too-low")
        self.cut_short: RunRecord = make_record("review", Arm.NO_SKILL, outcome=RunOutcome.LIMIT_REACHED)
        self.kept: RunRecord = make_record("review", Arm.NEW_SKILL)

    def test_the_run_leaves_the_batch_and_the_other_runs_stay(self) -> None:
        self.store.append(self.cut_short)
        self.store.append(self.kept)

        moved: list[RunRecord] = self.store.set_aside(self.cut_short.key, self.superseded)

        self.assertEqual(moved, [self.cut_short])
        self.assertEqual(self.store.load_records(), [self.kept])
        self.assertEqual(self.superseded.load_records(), [self.cut_short])

    def test_every_record_of_the_run_moves_including_a_regrade(self) -> None:
        regraded: RunRecord = dataclasses.replace(self.cut_short, regraded=True)
        self.store.append(self.cut_short)
        self.store.append(self.kept)
        self.store.append(regraded)

        self.store.set_aside(self.cut_short.key, self.superseded)

        self.assertEqual(self.store.load_records(), [self.kept])
        self.assertEqual(self.superseded.load_records(), [self.cut_short, regraded])

    def test_the_files_the_run_left_move_with_it(self) -> None:
        run_id: str = self.cut_short.key.run_id
        kept_run_id: str = self.kept.key.run_id
        self.store.append(self.cut_short)
        self.store.append(self.kept)
        self.store.transcript_file(run_id).write_text("{}\n", encoding="utf-8")
        self.store.tree_changes_file(run_id).write_text("diff\n", encoding="utf-8")
        self.store.grade_file(run_id).write_text("{}\n", encoding="utf-8")
        self.store.transcript_file(kept_run_id).write_text("{}\n", encoding="utf-8")

        self.store.set_aside(self.cut_short.key, self.superseded)

        self.assertFalse(self.store.transcript_file(run_id).exists())
        self.assertFalse(self.store.tree_changes_file(run_id).exists())
        self.assertFalse(self.store.grade_file(run_id).exists())
        self.assertTrue(self.superseded.transcript_file(run_id).is_file())
        self.assertTrue(self.superseded.tree_changes_file(run_id).is_file())
        self.assertTrue(self.superseded.grade_file(run_id).is_file())
        self.assertTrue(self.store.transcript_file(kept_run_id).is_file())

    def test_a_run_the_batch_does_not_hold_changes_nothing(self) -> None:
        self.store.append(self.kept)

        moved: list[RunRecord] = self.store.set_aside(RunKey(case="review", arm=Arm.NO_SKILL, repeat=2), self.superseded)

        self.assertEqual(moved, [])
        self.assertEqual(self.store.load_records(), [self.kept])
        self.assertFalse(self.superseded.directory.exists())


if __name__ == "__main__":
    unittest.main()
