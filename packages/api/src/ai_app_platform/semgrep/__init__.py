"""Semgrep rules for an application's API, held with the API platform package.

The `security-checks` reusable workflow runs every rule file in this folder, at the package version the
application's lock file pins, alongside its other Semgrep rulesets. Each rule implements a rule in the
template's specifications and names it in its message.

To run them locally, from the application's root:

    rules="$(uv run --project apps/api python -c 'from ai_app_platform.semgrep import RULES; print(RULES)')"
    semgrep scan --config "$rules"
"""

from pathlib import Path

RULES = Path(__file__).parent
