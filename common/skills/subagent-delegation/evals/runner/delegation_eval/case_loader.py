"""Reads case folders written in the layout described in `evals/cases/README.md`."""

from collections.abc import Sequence
from pathlib import Path

import yaml

from delegation_eval.cases import (
    FIXTURE_SKILL_TEMPLATE_FILE,
    CaseKind,
    DelegationExpectation,
    EvalCase,
    FixtureSkill,
    RunLimits,
)

SETTINGS_FENCE: str = "---"
PROMPT_SETTING_KEYS: frozenset[str] = frozenset({"tags", "max_turns", "timeout_seconds", "allowed_tools"})
EVAL_SETTING_KEYS: frozenset[str] = frozenset(
    {"kind", "delegation_expectation", "tier1", "max_cost_usd", "fixture_skills"}
)
FIXTURE_SKILL_KEYS: frozenset[str] = frozenset({"template_dir", "skill_name"})


class CaseFormatError(Exception):
    """A case folder does not follow the layout."""


def discover_cases(roots: Sequence[Path]) -> tuple[EvalCase, ...]:
    """Load every case under the given folders; public and private folders merge into one set."""
    cases: dict[str, EvalCase] = {}
    for root in roots:
        if not root.is_dir():
            raise CaseFormatError(f"case folder not found: {root}")
        for case_dir in sorted(path for path in root.iterdir() if (path / "prompt.md").is_file()):
            case: EvalCase = load_case(case_dir)
            if case.name in cases:
                raise CaseFormatError(f"case name used twice: {case.name} ({cases[case.name].directory}, {case_dir})")
            cases[case.name] = case
    return tuple(cases.values())


def load_case(case_dir: Path) -> EvalCase:
    prompt_settings, prompt = _read_prompt(case_dir / "prompt.md")
    eval_settings: dict[str, object] = _read_yaml_mapping(case_dir / "eval.yaml", EVAL_SETTING_KEYS)
    _require_matching_name(case_dir)
    if not (case_dir / "files").is_dir():
        raise CaseFormatError(f"no files folder: {case_dir}")
    try:
        return EvalCase(
            name=case_dir.name,
            directory=case_dir,
            prompt=prompt,
            allowed_tools=_text_list(prompt_settings, "allowed_tools", case_dir),
            limits=RunLimits(
                max_turns=_positive_integer(prompt_settings, "max_turns", case_dir),
                timeout_seconds=_positive_integer(prompt_settings, "timeout_seconds", case_dir),
                max_cost_usd=_positive_number(eval_settings, "max_cost_usd", case_dir),
            ),
            kind=CaseKind(_text(eval_settings, "kind", case_dir)),
            delegation_expectation=DelegationExpectation(_text(eval_settings, "delegation_expectation", case_dir)),
            in_tier1=_boolean(eval_settings, "tier1", case_dir),
            fixture_skills=_fixture_skills(eval_settings.get("fixture_skills", []), case_dir),
        )
    except ValueError as error:
        raise CaseFormatError(f"{case_dir}: {error}") from error


def _read_prompt(prompt_file: Path) -> tuple[dict[str, object], str]:
    """Split the settings block from the request text that follows it."""
    lines: list[str] = prompt_file.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != SETTINGS_FENCE:
        raise CaseFormatError(f"prompt.md must start with a settings block: {prompt_file}")
    try:
        closing_index: int = next(index for index, line in enumerate(lines[1:], start=1) if line.strip() == SETTINGS_FENCE)
    except StopIteration as error:
        raise CaseFormatError(f"settings block is not closed: {prompt_file}") from error
    settings: dict[str, object] = _parse_yaml_mapping("\n".join(lines[1:closing_index]), prompt_file, PROMPT_SETTING_KEYS)
    prompt: str = "\n".join(lines[closing_index + 1:]).strip()
    if not prompt:
        raise CaseFormatError(f"prompt.md has no request text: {prompt_file}")
    return settings, prompt


def _read_yaml_mapping(yaml_file: Path, allowed_keys: frozenset[str]) -> dict[str, object]:
    if not yaml_file.is_file():
        raise CaseFormatError(f"file not found: {yaml_file}")
    return _parse_yaml_mapping(yaml_file.read_text(encoding="utf-8"), yaml_file, allowed_keys)


def _parse_yaml_mapping(text: str, source: Path, allowed_keys: frozenset[str]) -> dict[str, object]:
    try:
        parsed: object = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise CaseFormatError(f"not valid YAML: {source}") from error
    if not isinstance(parsed, dict):
        raise CaseFormatError(f"expected key-value settings: {source}")
    unknown_keys: set[object] = set(parsed) - allowed_keys
    if unknown_keys:
        raise CaseFormatError(f"unknown keys {sorted(map(str, unknown_keys))}: {source}")
    return parsed


def _require_matching_name(case_dir: Path) -> None:
    case_file: Path = case_dir / "case.yaml"
    if not case_file.is_file():
        raise CaseFormatError(f"file not found: {case_file}")
    described: object = yaml.safe_load(case_file.read_text(encoding="utf-8"))
    if not isinstance(described, dict) or described.get("name") != case_dir.name:
        raise CaseFormatError(f"case.yaml name must equal the folder name: {case_file}")


def _fixture_skills(raw_skills: object, case_dir: Path) -> tuple[FixtureSkill, ...]:
    if not isinstance(raw_skills, list):
        raise CaseFormatError(f"fixture_skills must be a list: {case_dir}")
    skills: list[FixtureSkill] = []
    for raw_skill in raw_skills:
        if not isinstance(raw_skill, dict) or set(raw_skill) != FIXTURE_SKILL_KEYS:
            raise CaseFormatError(f"a fixture skill needs exactly {sorted(FIXTURE_SKILL_KEYS)}: {case_dir}")
        template_dir: Path = case_dir / _text(raw_skill, "template_dir", case_dir)
        if not (template_dir / FIXTURE_SKILL_TEMPLATE_FILE).is_file():
            raise CaseFormatError(f"fixture skill has no {FIXTURE_SKILL_TEMPLATE_FILE}: {template_dir}")
        skills.append(FixtureSkill(template_dir=template_dir, skill_name=_text(raw_skill, "skill_name", case_dir)))
    return tuple(skills)


def _text(settings: dict[str, object], key: str, case_dir: Path) -> str:
    value: object = settings.get(key)
    if not isinstance(value, str) or not value:
        raise CaseFormatError(f"'{key}' must be text: {case_dir}")
    return value


def _text_list(settings: dict[str, object], key: str, case_dir: Path) -> tuple[str, ...]:
    value: object = settings.get(key)
    if not isinstance(value, list) or not value or not all(isinstance(item, str) for item in value):
        raise CaseFormatError(f"'{key}' must be a list of names: {case_dir}")
    return tuple(value)


def _boolean(settings: dict[str, object], key: str, case_dir: Path) -> bool:
    value: object = settings.get(key)
    if not isinstance(value, bool):
        raise CaseFormatError(f"'{key}' must be true or false: {case_dir}")
    return value


def _positive_integer(settings: dict[str, object], key: str, case_dir: Path) -> int:
    value: object = settings.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise CaseFormatError(f"'{key}' must be a positive whole number: {case_dir}")
    return value


def _positive_number(settings: dict[str, object], key: str, case_dir: Path) -> float:
    value: object = settings.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise CaseFormatError(f"'{key}' must be a positive number: {case_dir}")
    return float(value)
