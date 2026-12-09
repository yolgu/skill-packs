import importlib.util
import tempfile
import unittest
from pathlib import Path

YAML_IS_AVAILABLE: bool = importlib.util.find_spec("yaml") is not None

PROMPT: str = """---
tags: [subagent-delegation]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Bash, Agent]
---

이 테스트가 왜 실패하는지 찾아서 고쳐 주세요.
"""
CASE_YAML: str = 'schema_version: "1.1"\nname: {name}\nexpected_outcome: |\n  The failing test passes.\n'
EVAL_YAML: str = "kind: stall\ndelegation_expectation: worthwhile\ntier1: true\nmax_cost_usd: 8.0\nfixture_skills: []\n"


def write_case(root: Path, name: str = "sample-case", prompt: str = PROMPT, eval_yaml: str = EVAL_YAML) -> Path:
    case_dir: Path = root / name
    (case_dir / "files").mkdir(parents=True)
    (case_dir / "prompt.md").write_text(prompt, encoding="utf-8")
    (case_dir / "case.yaml").write_text(CASE_YAML.format(name=name), encoding="utf-8")
    (case_dir / "eval.yaml").write_text(eval_yaml, encoding="utf-8")
    return case_dir


@unittest.skipUnless(YAML_IS_AVAILABLE, "PyYAML is not installed; install runner/requirements.txt to run the case loader tests")
class CaseLoaderTest(unittest.TestCase):
    def setUp(self) -> None:
        self._scratch: tempfile.TemporaryDirectory[str] = tempfile.TemporaryDirectory()
        self.addCleanup(self._scratch.cleanup)
        self.root: Path = Path(self._scratch.name).resolve()

    def test_reads_limits_from_the_prompt_settings_and_the_rest_from_eval_yaml(self) -> None:
        from delegation_eval.case_loader import load_case
        from delegation_eval.cases import CaseKind, DelegationExpectation, EvalCase

        case: EvalCase = load_case(write_case(self.root))

        self.assertEqual(case.name, "sample-case")
        self.assertEqual(case.prompt, "이 테스트가 왜 실패하는지 찾아서 고쳐 주세요.")
        self.assertEqual(case.allowed_tools, ("Read", "Bash", "Agent"))
        self.assertEqual((case.limits.max_turns, case.limits.timeout_seconds, case.limits.max_cost_usd), (30, 600, 8.0))
        self.assertEqual((case.kind, case.delegation_expectation, case.in_tier1), (CaseKind.STALL, DelegationExpectation.WORTHWHILE, True))
        self.assertEqual(case.files_dir, self.root / "sample-case" / "files")

    def test_resolves_a_fixture_skill_and_requires_its_template_file(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, load_case

        eval_yaml: str = EVAL_YAML.replace(
            "fixture_skills: []", "fixture_skills:\n  - template_dir: skill-templates/coordinator\n    skill_name: coordinator"
        )
        case_dir: Path = write_case(self.root, eval_yaml=eval_yaml)
        with self.assertRaises(CaseFormatError):
            load_case(case_dir)

        (case_dir / "skill-templates" / "coordinator").mkdir(parents=True)
        (case_dir / "skill-templates" / "coordinator" / "SKILL.template.md").write_text("# Coordinator\n", encoding="utf-8")
        self.assertEqual(load_case(case_dir).fixture_skills[0].skill_name, "coordinator")

    def test_rejects_folders_that_break_the_layout(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, load_case

        broken: dict[str, Path] = {
            "unknown eval key": write_case(self.root, "unknown-key", eval_yaml=EVAL_YAML + "grader: x\n"),
            "unknown prompt setting": write_case(self.root, "unknown-setting", prompt=PROMPT.replace("max_turns: 30", "max_turns: 30\nmodel: opus")),
            "bad kind": write_case(self.root, "bad-kind", eval_yaml=EVAL_YAML.replace("kind: stall", "kind: puzzle")),
            "no request text": write_case(self.root, "no-request", prompt=PROMPT.split("이 테스트")[0]),
            "no settings block": write_case(self.root, "no-settings", prompt="그냥 요청문\n"),
        }
        name_mismatch: Path = write_case(self.root, "name-mismatch")
        (name_mismatch / "case.yaml").write_text(CASE_YAML.format(name="other-name"), encoding="utf-8")
        broken["name mismatch"] = name_mismatch

        for reason, case_dir in broken.items():
            with self.subTest(reason=reason):
                with self.assertRaises(CaseFormatError):
                    load_case(case_dir)

    def test_merges_several_folders_and_refuses_a_repeated_case_name(self) -> None:
        from delegation_eval.case_loader import CaseFormatError, discover_cases

        write_case(self.root / "public", "alpha")
        write_case(self.root / "private", "beta")
        self.assertEqual([case.name for case in discover_cases([self.root / "public", self.root / "private"])], ["alpha", "beta"])

        write_case(self.root / "private", "alpha")
        with self.assertRaises(CaseFormatError):
            discover_cases([self.root / "public", self.root / "private"])


if __name__ == "__main__":
    unittest.main()
