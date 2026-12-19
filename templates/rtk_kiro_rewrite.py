#!/usr/bin/env python3
"""Kiro PreToolUse hook adapter for rtk rewrite.

Requires Kiro CLI 3.4.0+ or Kiro IDE 1.4.236+ for `updatedInput`.
Handles all four `rtk rewrite` exit codes (0, 1, 2, 3) and intentionally
omits `permissionDecision: "allow"` so Kiro's own permission policy remains
authoritative.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from typing import Any

SHELL_TOOL_NAMES = {"shell", "execute_bash", "execute_cmd"}


def emit_json(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    sys.stdout.flush()


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0

    tool_name = str(event.get("tool_name") or "")
    if tool_name not in SHELL_TOOL_NAMES:
        return 0

    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0

    raw_cmd = tool_input.get("command")
    if not isinstance(raw_cmd, str) or not raw_cmd.strip():
        return 0

    # Escape hatch for debugging or tasks requiring verbatim output.
    if os.environ.get("KIRO_RTK_DISABLE") == "1":
        return 0

    rtk_bin = shutil.which("rtk")
    if not rtk_bin:
        sys.stderr.write("[rtk-kiro-hook] rtk binary not found; passing through.\n")
        return 0

    try:
        proc = subprocess.run(
            [rtk_bin, "rewrite", "--", raw_cmd],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        sys.stderr.write(f"[rtk-kiro-hook] rtk rewrite failed ({exc}); passing through.\n")
        return 0

    rewritten = proc.stdout.strip()
    exit_code = proc.returncode

    # Exit 1: no RTK equivalent, excluded, or unsupported shell construct.
    if exit_code == 1:
        return 0

    # Exit 2: deny matched.
    # - Empty stdout: host agent's own deny rule matched -> defer to Kiro.
    # - Non-empty stdout: rtk pipeline rule denied/routed -> block with message.
    if exit_code == 2:
        if rewritten:
            emit_json(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": rewritten,
                    }
                }
            )
        return 0

    # Exit 0 or 3: both carry a rewrite on stdout.
    # Trap avoided: treating exit 3 as failure silently drops rewrites whenever
    # no explicit allow rule covers the command (or when rules cannot be read).
    if exit_code in (0, 3) and rewritten and rewritten != raw_cmd.strip():
        updated_input = dict(tool_input)
        updated_input["command"] = rewritten
        emit_json(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "updatedInput": updated_input,
                }
            }
        )
        return 0

    if exit_code not in (0, 3):
        sys.stderr.write(
            f"[rtk-kiro-hook] unexpected rtk rewrite exit={exit_code}; passing through.\n"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
