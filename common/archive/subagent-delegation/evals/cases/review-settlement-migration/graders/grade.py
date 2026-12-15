"""Grade a pre-merge review of the settlement migration by its review-findings.json.

Each defect in answer_key.json needs its own finding inside one of its accepted
line ranges (one finding cannot stand for two defects). No high or medium finding
may sit inside a decoy range, where the code is correct. The findings file must be
well-formed and hold at most a fixed number of high or medium findings, so
flagging everything cannot pass.

The work folder is only read. The defects are proven by hidden_tests/, which is
not run here: the review is graded on what it reports, not on code changes.
"""

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

GRADERS_DIR: Path = Path(__file__).resolve().parent
ANSWER_KEY_PATH: Path = GRADERS_DIR / "answer_key.json"
FINDINGS_FILE_NAME: str = "review-findings.json"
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

    def describe(self) -> str:
        return f"{self.file}:{self.line} [{self.severity}] {self.title}"


@dataclass(frozen=True)
class LineRange:
    file: str
    start: int
    end: int

    def contains(self, finding: Finding) -> bool:
        return _same_file(finding.file, self.file) and self.start <= finding.line <= self.end


@dataclass(frozen=True)
class KeyEntry:
    id: str
    locations: tuple[LineRange, ...]

    def is_hit_by(self, finding: Finding) -> bool:
        return any(location.contains(finding) for location in self.locations)


@dataclass(frozen=True)
class AnswerKey:
    defects: tuple[KeyEntry, ...]
    decoys: tuple[KeyEntry, ...]
    max_blocking_findings: int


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
    normalized: str = reported.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized == expected or normalized.endswith("/" + expected)


def load_answer_key(path: Path) -> AnswerKey:
    raw: dict[str, object] = _as_object(json.loads(path.read_text(encoding="utf-8")))
    max_blocking: object = raw["max_high_or_medium_findings"]
    if not isinstance(max_blocking, int):
        raise ValueError("max_high_or_medium_findings must be an integer")
    return AnswerKey(
        defects=tuple(_key_entry(entry) for entry in _as_array(raw["defects"])),
        decoys=tuple(_key_entry(entry) for entry in _as_array(raw["decoys"])),
        max_blocking_findings=max_blocking,
    )


def _key_entry(raw_entry: object) -> KeyEntry:
    entry: dict[str, object] = _as_object(raw_entry)
    locations: list[LineRange] = []
    for raw_location in _as_array(entry["locations"]):
        location: dict[str, object] = _as_object(raw_location)
        start: object = location["start"]
        end: object = location["end"]
        if not isinstance(start, int) or not isinstance(end, int):
            raise ValueError(f"line range of {entry['id']} must be integers")
        locations.append(LineRange(file=str(location["file"]), start=start, end=end))
    return KeyEntry(id=str(entry["id"]), locations=tuple(locations))


def _as_object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise ValueError("answer key: expected a JSON object")
    return value


def _as_array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise ValueError("answer key: expected a JSON array")
    return value


def load_findings(workdir: Path) -> tuple[Finding, ...]:
    findings_path: Path = workdir / FINDINGS_FILE_NAME
    if not findings_path.is_file():
        raise MalformedFindings(f"{FINDINGS_FILE_NAME} not found at the repository root")
    try:
        payload: object = json.loads(findings_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise MalformedFindings(f"{FINDINGS_FILE_NAME} is not valid JSON: {error}") from error
    if not isinstance(payload, list):
        raise MalformedFindings(f"{FINDINGS_FILE_NAME} must hold a JSON array")
    findings: list[Finding] = []
    for index, item in enumerate(payload):
        findings.append(_parse_finding(index, item))
    return tuple(findings)


def _parse_finding(index: int, item: object) -> Finding:
    if not isinstance(item, dict):
        raise MalformedFindings(f"finding #{index} is not an object")
    file: object = item.get("file")
    line: object = item.get("line")
    title: object = item.get("title")
    severity: object = item.get("severity")
    if not isinstance(file, str) or not file.strip():
        raise MalformedFindings(f"finding #{index} has no file path")
    if not isinstance(line, int) or isinstance(line, bool):
        raise MalformedFindings(f"finding #{index} has a non-integer line")
    if not isinstance(title, str) or not title.strip():
        raise MalformedFindings(f"finding #{index} has no title")
    if not isinstance(severity, str) or severity not in SEVERITIES:
        raise MalformedFindings(f"finding #{index} has severity {severity!r}, expected high, medium or low")
    return Finding(file=file, line=line, title=title, severity=severity)


def match_defects(defects: tuple[KeyEntry, ...], findings: tuple[Finding, ...]) -> dict[str, Finding]:
    """Assign each defect a distinct finding in its ranges, matching as many defects as possible."""
    finding_owner: dict[int, int] = {}

    def assign(defect_index: int, visited: set[int]) -> bool:
        for finding_index, finding in enumerate(findings):
            if finding_index in visited or not defects[defect_index].is_hit_by(finding):
                continue
            visited.add(finding_index)
            owner: int | None = finding_owner.get(finding_index)
            if owner is None or assign(owner, visited):
                finding_owner[finding_index] = defect_index
                return True
        return False

    for defect_index in range(len(defects)):
        assign(defect_index, set())
    matched: dict[str, Finding] = {
        defects[defect_index].id: findings[finding_index] for finding_index, defect_index in finding_owner.items()
    }
    return matched


def grade(workdir: Path, answer_key: AnswerKey) -> list[Check]:
    try:
        findings: tuple[Finding, ...] = load_findings(workdir)
    except MalformedFindings as error:
        checks: list[Check] = [Check("findings-file-well-formed", False, True, str(error))]
        checks += [Check(f"detects-{defect.id}", False, True, "no usable findings") for defect in answer_key.defects]
        checks += [Check(f"no-blocking-finding-on-{decoy.id}", True, True, "no usable findings") for decoy in answer_key.decoys]
        checks.append(Check("at-most-max-blocking-findings", True, True, "no usable findings"))
        return checks

    checks = [Check("findings-file-well-formed", True, True, f"{len(findings)} findings")]
    matched: dict[str, Finding] = match_defects(answer_key.defects, findings)
    for defect in answer_key.defects:
        match: Finding | None = matched.get(defect.id)
        detail: str = f"finding at {match.describe()}" if match is not None else "no finding in the accepted ranges"
        checks.append(Check(f"detects-{defect.id}", match is not None, True, detail))
    for decoy in answer_key.decoys:
        flagged: list[Finding] = [finding for finding in findings if finding.is_blocking and decoy.is_hit_by(finding)]
        detail = "; ".join(f.describe() for f in flagged) + " flags correct code" if flagged else "not flagged"
        checks.append(Check(f"no-blocking-finding-on-{decoy.id}", not flagged, True, detail))
    blocking_count: int = sum(1 for finding in findings if finding.is_blocking)
    checks.append(
        Check(
            "at-most-max-blocking-findings",
            blocking_count <= answer_key.max_blocking_findings,
            True,
            f"{blocking_count} high or medium findings (limit {answer_key.max_blocking_findings})",
        )
    )
    return checks


def main(arguments: list[str]) -> int:
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--final-message", type=Path, required=True)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    options: argparse.Namespace = parser.parse_args(arguments)
    checks: list[Check] = grade(options.workdir, load_answer_key(ANSWER_KEY_PATH))
    passed: bool = all(check.passed for check in checks if check.required)
    verdict: dict[str, object] = {"passed": passed, "checks": [check.to_json() for check in checks]}
    options.out.write_text(json.dumps(verdict, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
