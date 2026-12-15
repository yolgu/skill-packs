"""Reads case folders written in the layout described in `evals/cases/README.md`."""

from collections.abc import Sequence
from pathlib import Path

import yaml

from delegation_eval.cases import (
    FILES_DIR_NAME,
    FIXTURE_SKILL_TEMPLATE_FILE,
    NO_EXTRA_ENVIRONMENT,
    SEARCH_PATH_VARIABLE,
    CaseEnvironment,
    CaseKind,
    DelegationExpectation,
    EvalCase,
    FixtureSkill,
    RunLimits,
)
from delegation_eval.prior_conversation import (
    AssistantStep,
    AssistantTurn,
    EditFile,
    FileTimeline,
    PriorConversation,
    PriorConversationError,
    ReadFile,
    RunCommand,
    Say,
    Turn,
    UserTurn,
    WriteFile,
)

SETTINGS_FENCE: str = "---"
PROMPT_SETTING_KEYS: frozenset[str] = frozenset({"tags", "max_turns", "timeout_seconds", "allowed_tools"})
EVAL_SETTING_KEYS: frozenset[str] = frozenset(
    {"kind", "delegation_expectation", "tier1", "max_cost_usd", "fixture_skills", "environment"}
)
ENVIRONMENT_KEYS: frozenset[str] = frozenset({"path", "variables"})
FIXTURE_SKILL_KEYS: frozenset[str] = frozenset({"template_dir", "skill_name"})
PRIOR_CONVERSATION_DIR: str = "prior-conversation"
CONVERSATION_FILE: str = "conversation.yaml"
BEFORE_DIR: str = "before"
CONVERSATION_KEYS: frozenset[str] = frozenset({"turns"})
RUN_STEP_REQUIRED_KEYS: frozenset[str] = frozenset({"command", "output"})
RUN_STEP_KEYS: frozenset[str] = RUN_STEP_REQUIRED_KEYS | {"creates"}
EDIT_STEP_KEYS: frozenset[str] = frozenset({"path", "old", "new"})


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
    if not (case_dir / FILES_DIR_NAME).is_dir():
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
            prior_conversation=_prior_conversation(case_dir),
            environment=_environment(eval_settings.get("environment"), case_dir),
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


def _environment(raw_environment: object, case_dir: Path) -> CaseEnvironment:
    """A case that names no environment needs nothing beyond what every run already has."""
    if raw_environment is None:
        return NO_EXTRA_ENVIRONMENT
    if not isinstance(raw_environment, dict) or not set(raw_environment) <= ENVIRONMENT_KEYS:
        raise CaseFormatError(f"environment takes only {sorted(ENVIRONMENT_KEYS)}: {case_dir}")
    return CaseEnvironment(
        path_entries=_tool_folders(raw_environment.get("path", []), case_dir),
        variables=_environment_variables(raw_environment.get("variables", {}), case_dir),
    )


def _tool_folders(raw_entries: object, case_dir: Path) -> tuple[Path, ...]:
    """A folder that is missing would let the machine's own tool answer in its place, so it is an error."""
    if not isinstance(raw_entries, list) or not all(isinstance(entry, str) for entry in raw_entries):
        raise CaseFormatError(f"environment.path must be a list of folders: {case_dir}")
    folders: tuple[Path, ...] = tuple(Path(entry) for entry in raw_entries)
    for folder in folders:
        if not folder.is_absolute():
            raise CaseFormatError(f"environment.path entries must be absolute: {folder} ({case_dir})")
        if not folder.is_dir():
            raise CaseFormatError(f"environment.path entry not found: {folder} ({case_dir})")
    return folders


def _environment_variables(raw_variables: object, case_dir: Path) -> dict[str, str]:
    if not isinstance(raw_variables, dict):
        raise CaseFormatError(f"environment.variables must map names to values: {case_dir}")
    for name, value in raw_variables.items():
        if not isinstance(name, str) or not isinstance(value, str):
            raise CaseFormatError(f"environment variable '{name}' must have a text name and a text value: {case_dir}")
    if SEARCH_PATH_VARIABLE in raw_variables:
        raise CaseFormatError(f"add folders to the search path with environment.path, not as a variable: {case_dir}")
    return dict(raw_variables)


def _prior_conversation(case_dir: Path) -> PriorConversation | None:
    conversation_dir: Path = case_dir / PRIOR_CONVERSATION_DIR
    if not conversation_dir.is_dir():
        return None
    conversation_file: Path = conversation_dir / CONVERSATION_FILE
    settings: dict[str, object] = _read_yaml_mapping(conversation_file, CONVERSATION_KEYS)
    conversation: PriorConversation = PriorConversation(
        turns=_turns(settings.get("turns"), conversation_file),
        before_dir=conversation_dir / BEFORE_DIR,
        after_dir=case_dir / FILES_DIR_NAME,
    )
    _require_files_match(conversation, conversation_file)
    return conversation


def _turns(raw_turns: object, source: Path) -> tuple[Turn, ...]:
    if not isinstance(raw_turns, list) or not raw_turns:
        raise CaseFormatError(f"'turns' must be a list with at least one turn: {source}")
    turns: tuple[Turn, ...] = tuple(_turn(raw_turn, source) for raw_turn in raw_turns)
    for index, turn in enumerate(turns):
        if isinstance(turn, UserTurn) != (index % 2 == 0):
            raise CaseFormatError(f"turns must alternate between user and assistant, starting with the user: {source}")
    if not isinstance(turns[-1], AssistantTurn):
        raise CaseFormatError(f"the conversation must end with an assistant turn; the run's request comes next: {source}")
    return turns


def _turn(raw_turn: object, source: Path) -> Turn:
    speaker, body = _single_entry(raw_turn, "a turn", source)
    if speaker == "user":
        if not isinstance(body, str) or not body.strip():
            raise CaseFormatError(f"a user turn must be text: {source}")
        return UserTurn(text=body.strip())
    if speaker == "assistant":
        return AssistantTurn(steps=_steps(body, source))
    raise CaseFormatError(f"a turn is 'user' or 'assistant', not '{speaker}': {source}")


def _steps(raw_steps: object, source: Path) -> tuple[AssistantStep, ...]:
    """An assistant turn reads as text, tool calls, and closing text; text never follows text."""
    if not isinstance(raw_steps, list) or not raw_steps:
        raise CaseFormatError(f"an assistant turn must list at least one step: {source}")
    steps: tuple[AssistantStep, ...] = tuple(_step(raw_step, source) for raw_step in raw_steps)
    if not isinstance(steps[-1], Say):
        raise CaseFormatError(f"an assistant turn must end with 'say': {source}")
    if any(isinstance(first, Say) and isinstance(second, Say) for first, second in zip(steps, steps[1:])):
        raise CaseFormatError(f"two 'say' steps in a row; join them into one: {source}")
    return steps


def _step(raw_step: object, source: Path) -> AssistantStep:
    kind, body = _single_entry(raw_step, "a step", source)
    match kind:
        case "say":
            return Say(text=_step_text(body, kind, source).strip())
        case "read":
            return ReadFile(path=_tree_path(_step_text(body, kind, source), source))
        case "write":
            return WriteFile(path=_tree_path(_step_text(body, kind, source), source))
        case "edit":
            return _edit_step(body, source)
        case "run":
            return _run_step(body, source)
        case _:
            raise CaseFormatError(f"a step is 'say', 'read', 'write', 'edit' or 'run', not '{kind}': {source}")


def _step_text(body: object, kind: str, source: Path) -> str:
    if not isinstance(body, str) or not body.strip():
        raise CaseFormatError(f"a '{kind}' step must be text: {source}")
    return body


def _edit_step(body: object, source: Path) -> EditFile:
    """`old` and `new` are taken exactly as written, because an edit matches text character for character."""
    if not isinstance(body, dict) or set(body) != EDIT_STEP_KEYS:
        raise CaseFormatError(f"an 'edit' step needs exactly {sorted(EDIT_STEP_KEYS)}: {source}")
    old: object = body["old"]
    new: object = body["new"]
    if not isinstance(old, str) or not old or not isinstance(new, str) or old == new:
        raise CaseFormatError(f"an 'edit' step replaces text 'old' with a different text 'new': {source}")
    return EditFile(path=_tree_path(_step_text(body["path"], "edit path", source), source), old=old, new=new)


def _run_step(body: object, source: Path) -> RunCommand:
    if not isinstance(body, dict) or not RUN_STEP_REQUIRED_KEYS <= set(body) <= RUN_STEP_KEYS:
        raise CaseFormatError(
            f"a 'run' step needs {sorted(RUN_STEP_REQUIRED_KEYS)} and may list the files it 'creates': {source}"
        )
    created: object = body.get("creates", [])
    if not isinstance(created, list) or not all(isinstance(path, str) for path in created):
        raise CaseFormatError(f"'creates' must be a list of paths: {source}")
    return RunCommand(
        command=_step_text(body["command"], "run command", source).strip(),
        output=str(body["output"] or "").rstrip("\n"),
        created_paths=tuple(_tree_path(path, source) for path in created),
    )


def _single_entry(raw_entry: object, what: str, source: Path) -> tuple[str, object]:
    if not isinstance(raw_entry, dict) or len(raw_entry) != 1:
        raise CaseFormatError(f"{what} must be a single key with its content: {source}")
    key, body = next(iter(raw_entry.items()))
    return str(key), body


def _tree_path(raw_path: str, source: Path) -> str:
    path: Path = Path(raw_path.strip())
    if path.is_absolute() or ".." in path.parts:
        raise CaseFormatError(f"'{raw_path}' must be a path inside the work tree: {source}")
    return path.as_posix()


def _require_files_match(conversation: PriorConversation, source: Path) -> None:
    """Applying the steps to the earlier files must work step by step and end at the case's tree."""
    timeline: FileTimeline = FileTimeline(conversation)
    try:
        for step in conversation.steps:
            match step:
                case ReadFile():
                    timeline.text_read(step)
                case WriteFile():
                    timeline.apply_write(step)
                case EditFile():
                    timeline.apply_edit(step)
                case RunCommand():
                    timeline.apply_command(step)
        timeline.require_final_tree()
    except PriorConversationError as error:
        raise CaseFormatError(f"{error}: {source}") from error
    if conversation.before_dir.is_dir():
        for before_file in sorted(path for path in conversation.before_dir.rglob("*") if path.is_file()):
            relative_path: str = before_file.relative_to(conversation.before_dir).as_posix()
            if relative_path not in conversation.changed_paths:
                raise CaseFormatError(f"'{relative_path}' has an earlier version but no step changes it: {source}")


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
