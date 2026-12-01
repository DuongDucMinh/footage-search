"""Return a bounded PostToolUse advisory for Markdown trailing whitespace."""

import json
import os
import sys
from pathlib import Path

MAX_REPORTED_LINES = 10


def edited_markdown(event, project_dir):
    if not isinstance(event, dict) or not project_dir:
        return None
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    file_path = tool_input.get("file_path")
    if not isinstance(file_path, str) or not file_path:
        return None

    root = Path(project_dir).resolve()
    target = (root / file_path).resolve()
    if target.suffix.lower() == ".md" and target.is_relative_to(root) and target.is_file():
        return target
    return None


def trailing_whitespace(path):
    flagged = []
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if line.rstrip("\r\n").endswith((" ", "\t")):
                flagged.append(str(number))
                if len(flagged) > MAX_REPORTED_LINES:
                    break
    return flagged


def main():
    try:
        target = edited_markdown(json.load(sys.stdin), os.environ.get("CLAUDE_PROJECT_DIR"))
        flagged = trailing_whitespace(target) if target else []
    except (OSError, RuntimeError, ValueError):
        return

    if not flagged:
        return

    line_list = ", ".join(flagged[:MAX_REPORTED_LINES])
    more = " (more lines omitted)" if len(flagged) > MAX_REPORTED_LINES else ""
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": (
                f"Markdown trailing whitespace at lines {line_list}{more}. "
                "Keep any intentional Markdown line breaks."
            ),
        },
    }))


if __name__ == "__main__":
    main()
