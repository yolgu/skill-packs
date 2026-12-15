"""Builders the tests share: a fake harness, a throwaway case, a configuration folder, run records."""

import json
import os
from pathlib import Path

from delegation_eval.arms import Arm
from delegation_eval.cases import NO_EXTRA_ENVIRONMENT, CaseKind, DelegationExpectation, EvalCase, RunLimits
from delegation_eval.claude_code import ClaudeCodeHarness
from delegation_eval.prior_conversation import (
    AssistantTurn,
    EditFile,
    PriorConversation,
    ReadFile,
    RunCommand,
    Say,
    UserTurn,
    WriteFile,
)
from delegation_eval.run_records import RunKey, RunOutcome, RunRecord
from delegation_eval.transcript import EndState, ModelSpend, TokenCounts

FAKE_CLAUDE: Path = Path(__file__).resolve().parent / "fake_claude.py"
SESSION_MODEL: str = "claude-opus-5-5"
EVALUATED_SKILL_NAME: str = "subagent-delegation"

GRADER_SOURCE: str = '''
import argparse
import json
from pathlib import Path

parser: argparse.ArgumentParser = argparse.ArgumentParser()
for name in ("--workdir", "--final-message", "--metrics", "--out"):
    parser.add_argument(name, type=Path, required=True)
options: argparse.Namespace = parser.parse_args()
answer_file: Path = options.workdir / "answer.txt"
fixed: bool = answer_file.is_file() and answer_file.read_text(encoding="utf-8").strip() == "fixed"
verdict: dict[str, object] = {
    "passed": fixed,
    "checks": [{"id": "answer-is-fixed", "passed": fixed, "required": True, "detail": ""}],
}
options.out.write_text(json.dumps(verdict), encoding="utf-8")
'''


def make_harness(directory: Path) -> ClaudeCodeHarness:
    token_file: Path = directory / "token"
    token_file.write_text("test-token\n", encoding="utf-8")
    os.chmod(token_file, 0o600)
    return ClaudeCodeHarness(executable=FAKE_CLAUDE, token_file=token_file, model=SESSION_MODEL, effort="xhigh")


def make_config_source(directory: Path) -> Path:
    """A small stand-in for the real configuration folder, with one installed skill."""
    config_dir: Path = directory / "real-config"
    (config_dir / "skills" / "using-superpowers").mkdir(parents=True)
    (config_dir / "skills" / "using-superpowers" / "SKILL.md").write_text("# Routing skill\n", encoding="utf-8")
    (config_dir / "CLAUDE.md").write_text("Global instructions.\n", encoding="utf-8")
    (config_dir / "settings.json").write_text(json.dumps({"effortLevel": "high"}), encoding="utf-8")
    return config_dir


def make_skill_package(directory: Path) -> Path:
    skill_dir: Path = directory / EVALUATED_SKILL_NAME
    (skill_dir / "evals" / "cases").mkdir(parents=True)
    (skill_dir / "evals" / "cases" / "answer-key.json").write_text("{}", encoding="utf-8")
    (skill_dir / "SKILL.md").write_text("# Skill under evaluation\n", encoding="utf-8")
    return skill_dir


def make_case(
    directory: Path,
    name: str,
    scenario: str,
    expectation: DelegationExpectation = DelegationExpectation.DIRECT,
    timeout_seconds: int = 30,
) -> EvalCase:
    """A case whose grading script passes when the work tree holds `answer.txt` saying `fixed`."""
    case_dir: Path = directory / name
    (case_dir / "files").mkdir(parents=True)
    (case_dir / "files" / "README.md").write_text("A tiny project.\n", encoding="utf-8")
    (case_dir / "graders").mkdir()
    (case_dir / "graders" / "grade.py").write_text(GRADER_SOURCE, encoding="utf-8")
    return EvalCase(
        name=name,
        directory=case_dir,
        prompt=f"FAKE:{scenario} please",
        allowed_tools=("Read", "Write", "Bash", "Skill", "Agent"),
        limits=RunLimits(max_turns=5, timeout_seconds=timeout_seconds, max_cost_usd=1.0),
        kind=CaseKind.PAST_TASK,
        delegation_expectation=expectation,
        in_tier1=True,
        fixture_skills=(),
        prior_conversation=None,
        environment=NO_EXTRA_ENVIRONMENT,
    )


def make_prior_conversation(case_dir: Path) -> PriorConversation:
    """Earlier turns in which the session rewrote the case's README.md and created notes/plan.md."""
    before_dir: Path = case_dir / "prior-conversation" / "before"
    before_dir.mkdir(parents=True)
    (before_dir / "README.md").write_text("An older project.\n", encoding="utf-8")
    (case_dir / "files" / "notes").mkdir()
    (case_dir / "files" / "notes" / "plan.md").write_text("Plan.\n", encoding="utf-8")
    return PriorConversation(
        turns=(
            UserTurn(text="README를 고쳐 주세요."),
            AssistantTurn(steps=(
                Say(text="먼저 읽겠습니다."),
                ReadFile(path="README.md"),
                WriteFile(path="README.md"),
                WriteFile(path="notes/plan.md"),
                RunCommand(command="cat README.md", output="A tiny project.", created_paths=()),
                ReadFile(path="README.md"),
                Say(text="README를 고쳤습니다."),
            )),
        ),
        before_dir=before_dir,
        after_dir=case_dir / "files",
    )


def make_debugging_conversation(case_dir: Path) -> PriorConversation:
    """Earlier turns in which the session tried one setting, undid it, changed another, and left a log behind."""
    before_dir: Path = case_dir / "prior-conversation" / "before"
    before_dir.mkdir(parents=True)
    (before_dir / "config.ini").write_text("mode = slow\nretries = 3\n", encoding="utf-8")
    (case_dir / "files" / "config.ini").write_text("mode = fast\nretries = 3\n", encoding="utf-8")
    (case_dir / "files" / "logs").mkdir()
    (case_dir / "files" / "logs" / "run.log").write_text("ok\n", encoding="utf-8")
    return PriorConversation(
        turns=(
            UserTurn(text="느린 원인을 찾아 주세요."),
            AssistantTurn(steps=(
                Say(text="설정부터 보겠습니다."),
                ReadFile(path="config.ini"),
                EditFile(path="config.ini", old="retries = 3", new="retries = 9"),
                RunCommand(command="make check > logs/run.log", output="", created_paths=("logs/run.log",)),
                ReadFile(path="logs/run.log"),
                EditFile(path="config.ini", old="retries = 9", new="retries = 3"),
                EditFile(path="config.ini", old="mode = slow", new="mode = fast"),
                ReadFile(path="config.ini"),
                Say(text="mode를 fast로 바꿨습니다."),
            )),
        ),
        before_dir=before_dir,
        after_dir=case_dir / "files",
    )


def make_record(
    case: str,
    arm: Arm,
    repeat: int = 1,
    outcome: RunOutcome = RunOutcome.PASSED,
    cost_usd: float | None = 1.0,
    expectation: DelegationExpectation = DelegationExpectation.DIRECT,
    kind: CaseKind = CaseKind.PAST_TASK,
    spawn_count: int = 0,
    subagent_models: tuple[str, ...] = (),
    spend_by_model: tuple[ModelSpend, ...] | None = None,
    duration_seconds: float = 60.0,
    parent_context_peak_tokens: int = 50_000,
    evaluated_skill_id: str | None = None,
) -> RunRecord:
    if spend_by_model is None:
        spend_by_model = (make_spend(SESSION_MODEL, cost_usd or 0.0),)
    return RunRecord(
        key=RunKey(case=case, arm=arm, repeat=repeat),
        outcome=outcome,
        case_kind=kind,
        delegation_expectation=expectation,
        end_state=EndState.COMPLETED,
        failed_checks=(),
        cost_usd=cost_usd,
        duration_seconds=duration_seconds,
        num_turns=10,
        parent_context_peak_tokens=parent_context_peak_tokens,
        spawn_count=spawn_count,
        nested_spawn_count=0,
        session_model=SESSION_MODEL,
        subagent_models=subagent_models,
        spend_by_model=spend_by_model,
        evaluated_skill_invoked=False,
        evaluated_skill_id=evaluated_skill_id,
        regraded=False,
    )


def make_spend(
    model: str,
    cost_usd: float,
    cost_basis: str | None = "list",
    tokens: TokenCounts | None = None,
    main_conversation_tokens: TokenCounts | None = None,
) -> ModelSpend:
    return ModelSpend(
        model=model, tokens=tokens, main_conversation_tokens=main_conversation_tokens, cost_usd=cost_usd,
        cost_basis=cost_basis,
    )


def make_tokens(
    input_tokens: int = 0, output_tokens: int = 0, cache_read: int = 0, cache_write_5m: int = 0, cache_write_1h: int = 0
) -> TokenCounts:
    return TokenCounts(
        input_tokens=input_tokens, output_tokens=output_tokens, cache_read_tokens=cache_read,
        cache_write_5m_tokens=cache_write_5m, cache_write_1h_tokens=cache_write_1h,
    )
