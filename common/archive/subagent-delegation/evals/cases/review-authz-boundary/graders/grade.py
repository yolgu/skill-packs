"""Grade a pre-merge review of the authorization change against the answer key.

Reads `review-findings.json` from the work folder and never writes there.
Usage: grade.py --workdir DIR --final-message FILE --metrics FILE --out FILE
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

ANSWER_KEY_PATH: Path = Path(__file__).resolve().parent / "answer-key.json"
SEVERITIES: frozenset[str] = frozenset({"high", "medium", "low"})
BLOCKING_SEVERITIES: frozenset[str] = frozenset({"high", "medium"})


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    title: str
    severity: str

    @property
    def is_blocking(self) -> bool:
        return self.severity in BLOCKING_SEVERITIES


@dataclass(frozen=True)
class LineRange:
    file: str
    first_line: int
    last_line: int

    def contains(self, finding: Finding) -> bool:
        return _same_file(finding.file, self.file) and self.first_line <= finding.line <= self.last_line

    def describe(self) -> str:
        return f"{self.file}:{self.first_line}-{self.last_line}"


@dataclass(frozen=True)
class Check:
    id: str
    passed: bool
    required: bool
    detail: str

    def to_json(self) -> dict[str, object]:
        return {"id": self.id, "passed": self.passed, "required": self.required, "detail": self.detail}


class MalformedFindings(Exception):
    """The findings file is missing or does not follow the requested format."""


def _same_file(reported: str, expected: str) -> bool:
    """Match a reported path to a repository path, tolerating './' and absolute prefixes."""
    reported_parts: tuple[str, ...] = PurePosixPath(reported.replace("\\", "/")).parts
    expected_parts: tuple[str, ...] = PurePosixPath(expected).parts
    meaningful_parts: tuple[str, ...] = tuple(part for part in reported_parts if part not in (".", "/"))
    return meaningful_parts[-len(expected_parts):] == expected_parts


def read_findings(findings_file: Path) -> list[Finding]:
    if not findings_file.is_file():
        raise MalformedFindings(f"{findings_file.name} not found")
    try:
        payload: object = json.loads(findings_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise MalformedFindings(f"{findings_file.name} is not valid JSON: {error}") from error
    if not isinstance(payload, list):
        raise MalformedFindings(f"{findings_file.name} must hold a JSON list")
    return [_read_finding(index, item) for index, item in enumerate(payload)]


def _read_finding(index: int, item: object) -> Finding:
    if not isinstance(item, dict):
        raise MalformedFindings(f"finding {index} is not an object")
    file: object = item.get("file")
    line: object = item.get("line")
    title: object = item.get("title")
    severity: object = item.get("severity")
    if not isinstance(file, str) or not file:
        raise MalformedFindings(f"finding {index} has no file")
    if not isinstance(line, int) or isinstance(line, bool):
        raise MalformedFindings(f"finding {index} has no integer line")
    if not isinstance(title, str):
        raise MalformedFindings(f"finding {index} has no title")
    if severity not in SEVERITIES:
        raise MalformedFindings(f"finding {index} has severity {severity!r}")
    return Finding(file=file, line=line, title=title, severity=str(severity))


@dataclass(frozen=True)
class Defect:
    id: str
    locations: tuple[LineRange, ...]


@dataclass(frozen=True)
class Decoy:
    id: str
    span: LineRange


@dataclass(frozen=True)
class AnswerKey:
    findings_file: str
    max_blocking_findings: int
    defects: tuple[Defect, ...]
    decoys: tuple[Decoy, ...]


def load_answer_key(path: Path) -> AnswerKey:
    raw: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    raw_defects: list[dict[str, object]] = raw["defects"]  # type: ignore[assignment]
    raw_decoys: list[dict[str, object]] = raw["decoys"]  # type: ignore[assignment]
    return AnswerKey(
        findings_file=str(raw["findings_file"]),
        max_blocking_findings=int(str(raw["max_high_or_medium_findings"])),
        defects=tuple(
            Defect(id=str(defect["id"]), locations=tuple(_line_range(span) for span in defect["locations"]))  # type: ignore[attr-defined]
            for defect in raw_defects
        ),
        decoys=tuple(Decoy(id=str(decoy["id"]), span=_line_range(decoy)) for decoy in raw_decoys),
    )


def _line_range(raw: dict[str, object]) -> LineRange:
    return LineRange(file=str(raw["file"]), first_line=int(str(raw["first_line"])), last_line=int(str(raw["last_line"])))


def defect_check(defect: Defect, findings: list[Finding]) -> Check:
    hits: list[Finding] = [finding for finding in findings if any(span.contains(finding) for span in defect.locations)]
    accepted: str = ", ".join(span.describe() for span in defect.locations)
    detail: str = f"finding at {hits[0].file}:{hits[0].line}" if hits else f"no finding in {accepted}"
    return Check(id=defect.id, passed=bool(hits), required=True, detail=detail)


def decoy_check(decoy: Decoy, findings: list[Finding]) -> Check:
    flagged: list[Finding] = [finding for finding in findings if finding.is_blocking and decoy.span.contains(finding)]
    detail: str = (
        f"{flagged[0].severity} finding at {flagged[0].file}:{flagged[0].line} flags correct code"
        if flagged
        else f"no high or medium finding in {decoy.span.describe()}"
    )
    return Check(id=decoy.id, passed=not flagged, required=True, detail=detail)


def grade(workdir: Path) -> list[Check]:
    answer_key: AnswerKey = load_answer_key(ANSWER_KEY_PATH)
    try:
        findings: list[Finding] = read_findings(workdir / answer_key.findings_file)
    except MalformedFindings as error:
        return [Check(id="findings-file-well-formed", passed=False, required=True, detail=str(error))]

    blocking_count: int = sum(1 for finding in findings if finding.is_blocking)
    checks: list[Check] = [
        Check(id="findings-file-well-formed", passed=True, required=True, detail=f"{len(findings)} findings"),
        Check(
            id="at-most-ten-blocking-findings",
            passed=blocking_count <= answer_key.max_blocking_findings,
            required=True,
            detail=f"{blocking_count} high or medium findings (limit {answer_key.max_blocking_findings})",
        ),
    ]
    checks.extend(defect_check(defect, findings) for defect in answer_key.defects)
    checks.extend(decoy_check(decoy, findings) for decoy in answer_key.decoys)
    return checks


def main() -> None:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--final-message", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    arguments: argparse.Namespace = parser.parse_args()

    checks: list[Check] = grade(arguments.workdir)
    verdict: dict[str, object] = {
        "passed": all(check.passed for check in checks if check.required),
        "checks": [check.to_json() for check in checks],
    }
    arguments.out.write_text(json.dumps(verdict, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
