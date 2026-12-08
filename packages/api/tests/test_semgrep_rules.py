"""The Semgrep rules the package ships, which the security-checks workflow runs (ai_app_platform.semgrep)."""

from pathlib import Path

from ai_app_platform.semgrep import RULES

CASES = Path(__file__).parent / "semgrep"


def test_the_rules_are_in_the_package() -> None:
    assert (RULES / "query-in-database.yml").is_file()


def test_every_rule_has_its_test_cases() -> None:
    # The platform's pull request checks run `semgrep --test` on each rule with the cases of the same name.
    rules = {path.stem for path in RULES.glob("*.yml")}
    cases = {path.stem for path in CASES.glob("*.py")}
    assert rules
    assert rules == cases
