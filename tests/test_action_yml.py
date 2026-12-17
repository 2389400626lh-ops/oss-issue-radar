"""Tests that action.yml has no GitHub Actions expressions outside input defaults and runs.

Run from the repository root with: python -m unittest
"""

from pathlib import Path
import re
import unittest

ACTION_YML = Path(__file__).resolve().parent.parent / "action.yml"
TOP_LEVEL_KEY = re.compile(r"^([A-Za-z0-9_-]+)\s*:")
DEFAULT_LINE = re.compile(r"^\s+default\s*:")


def find_disallowed_expressions(text):
    """Return (line_number, line) pairs for '${{' outside input default: and runs:."""
    section = None
    in_default_block = False
    default_indent = 0
    bad = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(stripped)
        if indent == 0:
            match = TOP_LEVEL_KEY.match(line)
            if match:
                section = match.group(1)
            in_default_block = False
        elif in_default_block and indent <= default_indent:
            in_default_block = False

        if section == "runs":
            continue

        if section == "inputs" and DEFAULT_LINE.match(line):
            value = line.split(":", 1)[1].strip()
            if value in ("|", ">", "|-", ">-", "|+", ">+"):
                in_default_block = True
                default_indent = indent
            continue

        if in_default_block:
            continue

        if "${{" in line:
            bad.append((lineno, line))
    return bad


class ActionYmlExpressionTests(unittest.TestCase):
    def test_action_yml_has_no_disallowed_expressions(self):
        text = ACTION_YML.read_text(encoding="utf-8")
        self.assertEqual(find_disallowed_expressions(text), [])

    def test_catches_expression_in_input_description(self):
        broken = (
            "name: OSS Issue Radar\n"
            "inputs:\n"
            "  token:\n"
            "    description: Token\n"
            "    default: ${{ github.token }}\n"
            "  webhook-url:\n"
            "    description: >\n"
            "      Pass ${{ secrets.RADAR_WEBHOOK }} to post a summary.\n"
            "    default: \"\"\n"
            "runs:\n"
            "  using: composite\n"
            "  steps:\n"
            "    - env:\n"
            "        WEBHOOK_URL: ${{ inputs.webhook-url }}\n"
        )
        self.assertEqual(
            find_disallowed_expressions(broken),
            [(8, "      Pass ${{ secrets.RADAR_WEBHOOK }} to post a summary.")],
        )


if __name__ == "__main__":
    unittest.main()
