"""What is kept of each run, and where a batch of runs lives on disk.

A batch folder holds one append-only line per run in `records.jsonl`, the batch's
identity in `suite.json`, and per-run transcripts, metrics, verdicts, and patches.
Work trees are not kept. A regrade appends a newer record for the same run and moves
the judgment it replaces to `superseded/<label>/`, laid out like the batch folder.
"""

import dataclasses
import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import CaseKind, DelegationExpectation
from delegation_eval.transcript import EndState, ModelSpend, RunMetrics, TokenCounts


class RunOutcome(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    LIMIT_REACHED = "limit_reached"
    RATE_LIMITED = "rate_limited"
    HARNESS_ERROR = "harness_error"
    GRADING_ERROR = "grading_error"

    @property
    def is_final(self) -> bool:
        """A final outcome says something about the agent; the others say the run must be repeated."""
        return self in (RunOutcome.PASSED, RunOutcome.FAILED, RunOutcome.LIMIT_REACHED)


@dataclass(frozen=True)
class RunKey:
    case: str
    arm: Arm
    repeat: int

    @property
    def run_id(self) -> str:
        return f"{self.case}__{self.arm.value}__r{self.repeat}"


@dataclass(frozen=True)
class RunRecord:
    key: RunKey
    outcome: RunOutcome
    case_kind: CaseKind
    delegation_expectation: DelegationExpectation
    end_state: EndState
    failed_checks: tuple[str, ...]
    cost_usd: float | None
    duration_seconds: float
    num_turns: int | None
    parent_context_peak_tokens: int
    spawn_count: int
    nested_spawn_count: int
    session_model: str | None
    subagent_models: tuple[str, ...]
    spend_by_model: tuple[ModelSpend, ...]
    evaluated_skill_invoked: bool
    # Names the content of the evaluated skill the session had installed. None when the arm leaves the skill out,
    # and in records stored before this was kept.
    evaluated_skill_id: str | None
    # The record re-judges a stored session with the case's current grading script; no session ran.
    regraded: bool

    def to_json(self) -> dict[str, object]:
        return dataclasses.asdict(self)

    @staticmethod
    def from_json(payload: dict[str, object]) -> "RunRecord":
        key: dict[str, object] = _mapping(payload["key"])
        return RunRecord(
            key=RunKey(case=str(key["case"]), arm=Arm(str(key["arm"])), repeat=_integer(key["repeat"])),
            outcome=RunOutcome(str(payload["outcome"])),
            case_kind=CaseKind(str(payload["case_kind"])),
            delegation_expectation=DelegationExpectation(str(payload["delegation_expectation"])),
            end_state=EndState(str(payload["end_state"])),
            failed_checks=tuple(str(check) for check in _items(payload["failed_checks"])),
            cost_usd=_optional_number(payload["cost_usd"]),
            duration_seconds=_optional_number(payload["duration_seconds"]) or 0.0,
            num_turns=_optional_integer(payload["num_turns"]),
            parent_context_peak_tokens=_integer(payload["parent_context_peak_tokens"]),
            spawn_count=_integer(payload["spawn_count"]),
            nested_spawn_count=_integer(payload["nested_spawn_count"]),
            session_model=_optional_text(payload["session_model"]),
            subagent_models=tuple(str(model) for model in _items(payload["subagent_models"])),
            spend_by_model=tuple(_model_spend(_mapping(spend)) for spend in _items(payload["spend_by_model"])),
            evaluated_skill_invoked=payload["evaluated_skill_invoked"] is True,
            evaluated_skill_id=_optional_text(payload.get("evaluated_skill_id")),
            regraded=payload.get("regraded") is True,
        )


@dataclass(frozen=True)
class SuiteIdentity:
    """The values that must match before two sets of runs may be compared or a baseline reused."""

    harness: str
    harness_version: str
    model: str
    effort: str
    config_snapshot_id: str
    price_basis: str
    permission_mode: str
    reads_user_configuration: bool


class SuiteIdentityMismatch(Exception):
    """An existing batch was opened with a different harness version, model, or configuration."""


class RunStore:
    def __init__(self, suite_dir: Path) -> None:
        self._suite_dir: Path = suite_dir

    @property
    def directory(self) -> Path:
        return self._suite_dir

    @property
    def work_root(self) -> Path:
        return self._suite_dir / "work"

    def read_identity(self) -> SuiteIdentity | None:
        if not self._identity_file.is_file():
            return None
        payload: dict[str, object] = _mapping(json.loads(self._identity_file.read_text(encoding="utf-8")))
        return SuiteIdentity(
            harness=str(payload["harness"]),
            harness_version=str(payload["harness_version"]),
            model=str(payload["model"]),
            effort=str(payload["effort"]),
            config_snapshot_id=str(payload["config_snapshot_id"]),
            price_basis=str(payload["price_basis"]),
            permission_mode=str(payload["permission_mode"]),
            reads_user_configuration=payload["reads_user_configuration"] is True,
        )

    def bind_identity(self, identity: SuiteIdentity) -> None:
        """Record the identity of a new batch, or refuse to continue a batch under another one."""
        existing: SuiteIdentity | None = self.read_identity()
        if existing is None:
            self._suite_dir.mkdir(parents=True, exist_ok=True)
            self._identity_file.write_text(json.dumps(dataclasses.asdict(identity), indent=2) + "\n", encoding="utf-8")
        elif existing != identity:
            raise SuiteIdentityMismatch(f"batch {self._suite_dir} was started as {existing}, not {identity}")

    def load_records(self) -> list[RunRecord]:
        if not self._records_file.is_file():
            return []
        with self._records_file.open(encoding="utf-8") as lines:
            return [RunRecord.from_json(_mapping(json.loads(line))) for line in lines if line.strip()]

    def append(self, record: RunRecord) -> None:
        with self._records_file.open("a", encoding="utf-8") as records:
            records.write(json.dumps(record.to_json(), ensure_ascii=False) + "\n")

    def transcript_file(self, run_id: str) -> Path:
        return self._run_file("transcripts", run_id, "jsonl")

    def stderr_file(self, run_id: str) -> Path:
        return self._run_file("transcripts", run_id, "stderr.txt")

    def metrics_file(self, run_id: str) -> Path:
        return self._run_file("metrics", run_id, "json")

    def final_message_file(self, run_id: str) -> Path:
        return self._run_file("final-messages", run_id, "md")

    def grade_file(self, run_id: str) -> Path:
        return self._run_file("grades", run_id, "json")

    def grading_error_file(self, run_id: str) -> Path:
        return self._run_file("grades", run_id, "error.txt")

    def tree_changes_file(self, run_id: str) -> Path:
        return self._run_file("tree-changes", run_id, "patch")

    def tree_status_file(self, run_id: str) -> Path:
        return self._run_file("tree-changes", run_id, "status.txt")

    def superseded(self, label: str) -> "RunStore":
        """Where a regrade labelled `label` keeps the judgments it replaced."""
        return RunStore(self._suite_dir / "superseded" / label)

    def move_judgment(self, run_id: str, destination: "RunStore") -> None:
        """Move what judging a session wrote: its metrics, final message, grade, and grading error."""
        for source, target in zip(self._judgment_files(run_id), destination._judgment_files(run_id), strict=True):
            if source.is_file():
                source.replace(target)

    def set_aside(self, key: RunKey, destination: "RunStore") -> list[RunRecord]:
        """Move a run's records and every file it left to `destination`, so the batch runs it again.

        The moved records are returned; an empty list means the batch holds no such run and nothing changed.
        """
        records: list[RunRecord] = self.load_records()
        moved: list[RunRecord] = [record for record in records if record.key == key]
        if not moved:
            return []
        destination.directory.mkdir(parents=True, exist_ok=True)
        for record in moved:
            destination.append(record)
        for source, target in zip(self._session_files(key.run_id), destination._session_files(key.run_id), strict=True):
            if source.is_file():
                source.replace(target)
        self.move_judgment(key.run_id, destination)
        self._rewrite_records([record for record in records if record.key != key])
        return moved

    def write_metrics(self, run_id: str, metrics: RunMetrics) -> None:
        self.metrics_file(run_id).write_text(
            json.dumps(metrics.to_json(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        self.final_message_file(run_id).write_text(metrics.final_message, encoding="utf-8")

    def _rewrite_records(self, records: list[RunRecord]) -> None:
        """Replace the records file in one step, so a reader never sees it half written."""
        rewritten: Path = self._records_file.with_suffix(".jsonl.rewriting")
        rewritten.write_text(
            "".join(json.dumps(record.to_json(), ensure_ascii=False) + "\n" for record in records), encoding="utf-8"
        )
        rewritten.replace(self._records_file)

    def _session_files(self, run_id: str) -> tuple[Path, ...]:
        """What the session itself left: its transcript, its error output, and its changes to the work tree."""
        return (
            self.transcript_file(run_id),
            self.stderr_file(run_id),
            self.tree_changes_file(run_id),
            self.tree_status_file(run_id),
        )

    def _judgment_files(self, run_id: str) -> tuple[Path, ...]:
        return (
            self.metrics_file(run_id),
            self.final_message_file(run_id),
            self.grade_file(run_id),
            self.grading_error_file(run_id),
        )

    @property
    def _identity_file(self) -> Path:
        return self._suite_dir / "suite.json"

    @property
    def _records_file(self) -> Path:
        return self._suite_dir / "records.jsonl"

    def _run_file(self, folder: str, run_id: str, extension: str) -> Path:
        directory: Path = self._suite_dir / folder
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"{run_id}.{extension}"


def _model_spend(payload: dict[str, object]) -> ModelSpend:
    # Records stored before token counts were kept by billed kind hold flat totals that cannot
    # be priced, so they read as having no token counts.
    return ModelSpend(
        model=str(payload["model"]),
        tokens=_optional_token_counts(payload.get("tokens")),
        main_conversation_tokens=_optional_token_counts(payload.get("main_conversation_tokens")),
        cost_usd=_optional_number(payload["cost_usd"]) or 0.0,
        cost_basis=_optional_text(payload["cost_basis"]),
    )


def _optional_token_counts(value: object) -> TokenCounts | None:
    if value is None:
        return None
    payload: dict[str, object] = _mapping(value)
    return TokenCounts(
        input_tokens=_integer(payload["input_tokens"]),
        output_tokens=_integer(payload["output_tokens"]),
        cache_read_tokens=_integer(payload["cache_read_tokens"]),
        cache_write_5m_tokens=_integer(payload["cache_write_5m_tokens"]),
        cache_write_1h_tokens=_integer(payload["cache_write_1h_tokens"]),
    )


def _mapping(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError(f"expected an object, got {type(value).__name__}")
    return value


def _items(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ValueError(f"expected a list, got {type(value).__name__}")
    return value


def _integer(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"expected a whole number, got {value!r}")
    return value


def _optional_integer(value: object) -> int | None:
    return None if value is None else _integer(value)


def _optional_number(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"expected a number, got {value!r}")
    return float(value)


def _optional_text(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError(f"expected text, got {value!r}")
    return value
