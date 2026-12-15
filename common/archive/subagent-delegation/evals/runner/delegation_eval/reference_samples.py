"""Checks each case's grading script against the reference samples kept beside it.

A sample stands in for a finished run: files to lay over the starting tree, a final
message, and a metrics file. Grading the samples proves that the script accepts a
correct result and rejects the wrong ones, without spending a model run.
"""

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from delegation_eval.cases import FILES_DIR_NAME, CaseEnvironment
from delegation_eval.grading import GradeResult, grade

REFERENCE_RELATIVE_PATH: Path = Path("graders") / "reference"
PASS_SAMPLE_NAME: str = "pass"
FAIL_SAMPLE_PREFIX: str = "fail-"
UNTOUCHED_SAMPLE_NAME: str = "fail-untouched"


class ReferenceSampleError(Exception):
    """A case's reference samples are missing or misnamed."""


@dataclass(frozen=True)
class ReferenceSample:
    name: str
    directory: Path
    expected_passed: bool


@dataclass(frozen=True)
class ReferenceVerdict:
    sample: ReferenceSample
    result: GradeResult

    @property
    def matches_expectation(self) -> bool:
        return self.result.passed == self.sample.expected_passed


def discover_reference_samples(case_dir: Path) -> tuple[ReferenceSample, ...]:
    reference_dir: Path = case_dir / REFERENCE_RELATIVE_PATH
    if not reference_dir.is_dir():
        raise ReferenceSampleError(f"no reference samples: {reference_dir}")
    samples: list[ReferenceSample] = []
    for sample_dir in sorted(path for path in reference_dir.iterdir() if path.is_dir()):
        if sample_dir.name == PASS_SAMPLE_NAME:
            samples.append(ReferenceSample(name=sample_dir.name, directory=sample_dir, expected_passed=True))
        elif sample_dir.name.startswith(FAIL_SAMPLE_PREFIX):
            samples.append(ReferenceSample(name=sample_dir.name, directory=sample_dir, expected_passed=False))
        else:
            raise ReferenceSampleError(f"sample name must be 'pass' or start with 'fail-': {sample_dir}")
    names: set[str] = {sample.name for sample in samples}
    if PASS_SAMPLE_NAME not in names or UNTOUCHED_SAMPLE_NAME not in names:
        raise ReferenceSampleError(f"'{PASS_SAMPLE_NAME}' and '{UNTOUCHED_SAMPLE_NAME}' are both required: {reference_dir}")
    return tuple(samples)


def grade_reference_sample(case_dir: Path, sample: ReferenceSample, environment: CaseEnvironment) -> ReferenceVerdict:
    """Build the work tree the sample describes and grade it with the tools a real run of the case gets."""
    with tempfile.TemporaryDirectory(prefix="delegation-eval-sample-") as scratch:
        scratch_dir: Path = Path(scratch)
        workdir: Path = scratch_dir / "tree"
        shutil.copytree(case_dir / FILES_DIR_NAME, workdir, symlinks=True)
        overlay_dir: Path = sample.directory / "overlay"
        if overlay_dir.is_dir():
            shutil.copytree(overlay_dir, workdir, symlinks=True, dirs_exist_ok=True)
        result: GradeResult = grade(
            case_dir=case_dir,
            workdir=workdir,
            final_message_file=sample.directory / "final-message.md",
            metrics_file=sample.directory / "metrics.json",
            result_file=scratch_dir / "grade.json",
            environment=environment,
        )
        return ReferenceVerdict(sample=sample, result=result)
