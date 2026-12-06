"""
Verification Framework - Regression Testing

Runs regression tests to ensure previously passing scenarios
still pass after changes.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from embetwin.verification.scenario_models import (
    TestScenario,
    ScenarioResult,
    TestResultStatus,
)


class RegressionTest:
    """A single regression test case."""

    def __init__(
        self,
        test_id: str,
        scenario: TestScenario,
        expected_status: TestResultStatus = TestResultStatus.PASS,
    ):
        self.test_id = test_id
        self.scenario = scenario
        self.expected_status = expected_status
        self.last_run_status: Optional[TestResultStatus] = None
        self.last_run_at: Optional[str] = None
        self.run_count = 0
        self.fail_count = 0
        self.regression_detected = False

    def record_run(self, status: TestResultStatus) -> None:
        """Record a test run result."""
        self.last_run_status = status
        self.last_run_at = datetime.now(timezone.utc).isoformat()
        self.run_count += 1

        if status != self.expected_status:
            self.fail_count += 1
            self.regression_detected = True
        else:
            self.regression_detected = False

    def is_regressed(self) -> bool:
        """Check if this test has regressed."""
        return self.regression_detected

    def get_history(self) -> Dict[str, Any]:
        """Get test history summary."""
        return {
            "test_id": self.test_id,
            "scenario_id": self.scenario.scenario_id,
            "expected_status": self.expected_status.value,
            "last_run_status": self.last_run_status.value if self.last_run_status else None,
            "last_run_at": self.last_run_at,
            "run_count": self.run_count,
            "fail_count": self.fail_count,
            "regression_detected": self.regression_detected,
        }


class RegressionSuite:
    """A collection of regression tests."""

    def __init__(self, suite_id: str):
        self.suite_id = suite_id
        self._tests: Dict[str, RegressionTest] = {}

    def add_test(self, test: RegressionTest) -> None:
        """Add a regression test."""
        self._tests[test.test_id] = test

    def add_scenario(
        self,
        test_id: str,
        scenario: TestScenario,
        expected_status: TestResultStatus = TestResultStatus.PASS,
    ) -> None:
        """Add a scenario as a regression test."""
        test = RegressionTest(test_id, scenario, expected_status)
        self.add_test(test)

    def run_test(self, test_id: str, actual_status: TestResultStatus) -> None:
        """Record the result of running a regression test."""
        if test_id in self._tests:
            self._tests[test_id].record_run(actual_status)

    def get_regressed_tests(self) -> List[RegressionTest]:
        """Get all tests that have regressed."""
        return [t for t in self._tests.values() if t.is_regressed()]

    def get_summary(self) -> Dict[str, Any]:
        """Get suite summary."""
        total = len(self._tests)
        regressed = len(self.get_regressed_tests())
        return {
            "suite_id": self.suite_id,
            "total_tests": total,
            "regressed_tests": regressed,
            "pass_rate": round((total - regressed) / total * 100, 2) if total > 0 else 0.0,
            "tests": [t.get_history() for t in self._tests.values()],
        }


def run_regression_check(
    suite: RegressionSuite,
    scenario_results: Dict[str, TestResultStatus],
) -> Dict[str, Any]:
    """
    Run regression check against scenario results.

    Updates each regression test with actual status and returns summary.
    """
    for scenario_id, status in scenario_results.items():
        suite.run_test(scenario_id, status)

    return suite.get_summary()