"""
Verification Framework - Report Generator

Generates verification reports from test results and coverage metrics.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime, timezone
import hashlib
import json

from embetwin.core.models import SystemModel
from embetwin.verification.scenario_models import (
    VerificationPlan,
    VerificationReport,
    ScenarioResult,
    TestResultStatus,
)
from embetwin.verification.coverage import calculate_coverage


class VerificationReportGenerator:
    """
    Generates comprehensive verification reports.

    Combines scenario results, coverage metrics, failure diagnostics,
    and assumptions into a complete report.
    """

    def __init__(self, model: SystemModel):
        self.model = model

    def generate_report(
        self,
        report_id: str,
        plan_id: str,
        scenario_results: List[ScenarioResult],
        trace_entries_by_scenario: Dict[str, List[Dict[str, Any]]] = None,
        failures: List[Dict[str, Any]] = None,
        assumptions: List[str] = None,
        limitations: List[str] = None,
    ) -> VerificationReport:
        """Generate a complete verification report."""
        trace_entries_by_scenario = trace_entries_by_scenario or {}
        failures = failures or []
        assumptions = assumptions or []
        limitations = limitations or []

        # Calculate coverage
        coverage = calculate_coverage(
            self.model,
            scenario_results,
            trace_entries_by_scenario,
        )

        report = VerificationReport(
            report_id=report_id,
            model_id=self.model.system_id,
            model_version=self.model.version,
            plan_id=plan_id,
            coverage=coverage,
            failures=failures,
            assumptions=assumptions,
            limitations=limitations,
        )

        # Add scenarios via add_scenario_result to update counts
        for sr in scenario_results:
            report.add_scenario_result(sr)

        # Compute hash
        report.compute_hash()

        return report

    def generate_markdown(self, report: VerificationReport) -> str:
        """Generate a markdown-formatted verification report."""
        summary = report.get_summary()

        lines = [
            "# Verification Report",
            "",
            f"**Report ID:** {report.report_id}",
            f"**Model ID:** {report.model_id}",
            f"**Model Version:** {report.model_version}",
            f"**Plan ID:** {report.plan_id}",
            f"**Created:** {report.created_at}",
            f"**Report Hash:** {report.report_hash or 'N/A'}",
            "",
            "## Summary",
            "",
            f"- Total Scenarios: {summary['total_scenarios']}",
            f"- Passed: {summary['passed']}",
            f"- Failed: {summary['failed']}",
            f"- Inconclusive: {summary['inconclusive']}",
            f"- Not Run: {summary['not_run']}",
            f"- Blocked: {summary['blocked']}",
            f"- Pass Rate: {summary['pass_rate']:.1f}%",
            "",
            "## Scenario Results",
            "",
        ]

        for result in report.scenario_results:
            lines.extend([
                f"### {result.scenario_name} ({result.scenario_id})",
                f"- Status: {result.status.value}",
                f"- Assertions: {result.assertion_count}",
                f"  - Passed: {result.passed_count}",
                f"  - Failed: {result.failed_count}",
                f"  - Inconclusive: {result.inconclusive_count}",
                f"- Execution Time: {result.execution_time_ms:.1f} ms",
                "",
            ])

            for ar in result.assertions:
                lines.extend([
                    f"  - Assertion {ar.assertion_id}: {ar.status.value}",
                    f"    Expected: {ar.expected_value}, Actual: {ar.actual_value}",
                    f"    Oracle: {ar.oracle_type.value if ar.oracle_type else 'N/A'}",
                    f"    Message: {ar.message}",
                ])
                if ar.failure_classification:
                    lines.append(f"    Classification: {ar.failure_classification.value}")
                lines.append("")

        lines.extend([
            "## Coverage Metrics",
            "",
        ])

        # Structural coverage
        sc = report.coverage.get("structural_coverage", {})
        lines.append("### Structural Coverage")
        for key, val in sc.items():
            if isinstance(val, dict) and "percentage" in val:
                lines.append(f"- {key}: {val['covered']}/{val['total']} ({val['percentage']}%)")
        lines.append("")

        # Behavioral coverage
        bc = report.coverage.get("behavioral_coverage", {})
        lines.append("### Behavioral Coverage")
        for key, val in bc.items():
            if isinstance(val, dict) and "percentage" in val:
                lines.append(f"- {key}: {val['covered']}/{val['total']} ({val['percentage']}%)")
        lines.append("")

        # Requirements coverage
        rc = report.coverage.get("requirements", {})
        lines.append("### Requirements Coverage")
        lines.append(f"- Total: {rc.get('total', 0)}")
        lines.append(f"- Passed: {rc.get('passed', 0)}")
        lines.append(f"- Failed: {rc.get('failed', 0)}")
        lines.append(f"- Inconclusive: {rc.get('inconclusive', 0)}")
        lines.append(f"- Not Tested: {rc.get('not_tested', 0)}")
        lines.append("")

        # Failures
        if report.failures:
            lines.extend([
                "## Failures",
                "",
            ])
            for failure in report.failures:
                lines.append(f"- {failure.get('scenario_id', 'unknown')}: {failure.get('message', 'no message')}")
            lines.append("")

        # Assumptions
        if report.assumptions:
            lines.extend([
                "## Assumptions",
                "",
            ])
            for assumption in report.assumptions:
                lines.append(f"- {assumption}")
            lines.append("")

        # Limitations
        if report.limitations:
            lines.extend([
                "## Limitations",
                "",
            ])
            for limitation in report.limitations:
                lines.append(f"- {limitation}")
            lines.append("")

        return "\n".join(lines)

    def save_report(
        self,
        report: VerificationReport,
        output_dir: str,
        include_markdown: bool = True,
    ) -> Dict[str, str]:
        """Save verification report to files."""
        import os

        report_dir = os.path.join(output_dir, "verification_runs", report.report_id)
        os.makedirs(report_dir, exist_ok=True)

        saved_files = {}

        # Save JSON report
        json_path = os.path.join(report_dir, "verification_report.json")
        with open(json_path, "w") as f:
            json.dump(report.model_dump(), f, indent=2, default=str)
        saved_files["json"] = json_path

        # Save markdown report
        if include_markdown:
            md_path = os.path.join(report_dir, "verification_report.md")
            with open(md_path, "w") as f:
                f.write(self.generate_markdown(report))
            saved_files["markdown"] = md_path

        # Save coverage
        coverage_path = os.path.join(report_dir, "coverage.json")
        with open(coverage_path, "w") as f:
            json.dump(report.coverage, f, indent=2, default=str)
        saved_files["coverage"] = coverage_path

        # Save test results
        results_path = os.path.join(report_dir, "test_results.json")
        results_data = [
            {
                "scenario_id": sr.scenario_id,
                "scenario_name": sr.scenario_name,
                "status": sr.status.value,
                "passed": sr.passed_count,
                "failed": sr.failed_count,
                "inconclusive": sr.inconclusive_count,
                "execution_time_ms": sr.execution_time_ms,
            }
            for sr in report.scenario_results
        ]
        with open(results_path, "w") as f:
            json.dump(results_data, f, indent=2, default=str)
        saved_files["results"] = results_path

        return saved_files


# ============================================================================
# Convenience Function
# ============================================================================

def generate_verification_report(
    report_id: str,
    plan_id: str,
    model: SystemModel,
    scenario_results: List[ScenarioResult],
    trace_entries_by_scenario: Dict[str, List[Dict[str, Any]]] = None,
    failures: List[Dict[str, Any]] = None,
    assumptions: List[str] = None,
    limitations: List[str] = None,
    output_dir: Optional[str] = None,
) -> VerificationReport:
    """Convenience function to generate and optionally save a verification report."""
    generator = VerificationReportGenerator(model)
    report = generator.generate_report(
        report_id=report_id,
        plan_id=plan_id,
        scenario_results=scenario_results,
        trace_entries_by_scenario=trace_entries_by_scenario,
        failures=failures,
        assumptions=assumptions,
        limitations=limitations,
    )

    if output_dir:
        generator.save_report(report, output_dir)

    return report