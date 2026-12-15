"""Grade every reference sample of the given case folders and report mismatches.

Usage: python3 check_cases.py <case folder or folder of cases> [...]
"""

import sys
from pathlib import Path

from delegation_eval.case_loader import CaseFormatError, load_case
from delegation_eval.cases import EvalCase
from delegation_eval.grading import GradingError
from delegation_eval.reference_samples import (
    ReferenceSampleError,
    ReferenceVerdict,
    discover_reference_samples,
    grade_reference_sample,
)


def find_case_dirs(root: Path) -> list[Path]:
    if (root / "prompt.md").is_file():
        return [root]
    return sorted(path for path in root.iterdir() if (path / "prompt.md").is_file())


def check_case(case_dir: Path) -> bool:
    """Print one line per sample and return whether every sample got its expected verdict."""
    case_is_sound: bool = True
    try:
        case: EvalCase = load_case(case_dir)
        for sample in discover_reference_samples(case_dir):
            verdict: ReferenceVerdict = grade_reference_sample(case_dir, sample, case.environment)
            status: str = "ok" if verdict.matches_expectation else "MISMATCH"
            failed_checks: list[str] = [check.id for check in verdict.result.checks if not check.passed]
            print(f"{status:8} {case_dir.name}/{sample.name}: passed={verdict.result.passed} failed_checks={failed_checks}")
            case_is_sound = case_is_sound and verdict.matches_expectation
    except (CaseFormatError, ReferenceSampleError, GradingError) as error:
        print(f"ERROR    {case_dir.name}: {error}")
        return False
    return case_is_sound


def main(arguments: list[str]) -> int:
    if not arguments:
        print(__doc__)
        return 2
    case_dirs: list[Path] = [case_dir for argument in arguments for case_dir in find_case_dirs(Path(argument).resolve())]
    if not case_dirs:
        print("no case folders found")
        return 2
    results: list[bool] = [check_case(case_dir) for case_dir in case_dirs]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
