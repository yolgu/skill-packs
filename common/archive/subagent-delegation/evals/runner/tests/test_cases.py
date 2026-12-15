import os
import unittest
from pathlib import Path

from delegation_eval.cases import NO_EXTRA_ENVIRONMENT, CaseEnvironment


class CaseEnvironmentTest(unittest.TestCase):
    def test_the_case_tools_come_first_on_the_search_path_and_its_variables_are_set(self) -> None:
        environment: CaseEnvironment = CaseEnvironment(
            path_entries=(Path("/opt/case/bin"), Path("/opt/jdk/bin")), variables={"JAVA_HOME": "/opt/jdk"}
        )

        applied: dict[str, str] = environment.applied_to({"PATH": "/usr/bin", "HOME": "/home/dev"})

        self.assertEqual(applied["PATH"], os.pathsep.join(["/opt/case/bin", "/opt/jdk/bin", "/usr/bin"]))
        self.assertEqual(applied["JAVA_HOME"], "/opt/jdk")
        self.assertEqual(applied["HOME"], "/home/dev")

    def test_a_base_without_a_search_path_gets_only_the_case_tools(self) -> None:
        environment: CaseEnvironment = CaseEnvironment(path_entries=(Path("/opt/case/bin"),), variables={})

        self.assertEqual(environment.applied_to({})["PATH"], "/opt/case/bin")

    def test_a_case_that_needs_nothing_extra_leaves_the_environment_as_it_was(self) -> None:
        base: dict[str, str] = {"PATH": "/usr/bin", "HOME": "/home/dev"}

        self.assertEqual(NO_EXTRA_ENVIRONMENT.applied_to(base), base)
        self.assertEqual(NO_EXTRA_ENVIRONMENT.applied_to({}), {})


if __name__ == "__main__":
    unittest.main()
