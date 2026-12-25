#!/usr/bin/env python3
"""Tool definitions and local executors for the DeepSeek Workspace agent."""

from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
    ".cache",
    ".mypy_cache",
    ".pytest_cache",
}

WORKSPACE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files and folders inside the workspace (read-only).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Folder path relative to workspace root (default '.').",
                    },
                    "depth": {
                        "type": "integer",
                        "description": "Recursion depth 1-4 (default 2).",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a text file inside the workspace with line numbers (read-only).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to workspace root."},
                    "start_line": {"type": "integer", "description": "First line (1-based, optional)."},
                    "end_line": {"type": "integer", "description": "Last line (inclusive, optional)."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Search workspace text files with a regular expression (read-only).",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Regular expression to search for."},
                    "path": {"type": "string", "description": "Folder to search (default '.')."},
                    "case_sensitive": {"type": "boolean", "description": "Case sensitive search (default false)."},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file in the workspace. Requires user confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to workspace root."},
                    "content": {"type": "string", "description": "Full new file content."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace text in an existing workspace file. Requires user confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to workspace root."},
                    "old_text": {"type": "string", "description": "Exact text to replace."},
                    "new_text": {"type": "string", "description": "Replacement text."},
                    "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)."},
                },
                "required": ["path", "old_text", "new_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a shell command in the workspace directory. Requires user confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to execute."},
                    "timeout": {"type": "integer", "description": "Timeout in seconds (default 30, max 120)."},
                },
                "required": ["command"],
            },
        },
    },
]

TOOL_NAMES = {t["function"]["name"] for t in WORKSPACE_TOOLS}
CONFIRM_TOOLS = {"write_file", "edit_file", "run_command"}


def tool_requires_confirmation(name: str) -> bool:
    return name in CONFIRM_TOOLS


def parse_arguments(raw) -> tuple[dict | None, str]:
    if raw is None or raw == "":
        return {}, ""
    if isinstance(raw, dict):
        return raw, ""
    if not isinstance(raw, str):
        return None, "Tool arguments must be a JSON object string."
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        return None, f"Invalid JSON arguments: {exc}"
    if not isinstance(data, dict):
        return None, "Tool arguments must be a JSON object."
    return data, ""


def _resolve_path(workspace: str, raw_path) -> tuple[Path, str]:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("Missing path.")
    workspace_root = Path(workspace).resolve()
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        candidate = workspace_root / candidate
    resolved = candidate.resolve()
    try:
        rel = resolved.relative_to(workspace_root)
    except ValueError as exc:
        raise ValueError("Path is outside the workspace.") from exc
    return resolved, rel.as_posix() or "."


def _strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def _tool_list_files(workspace: str, args: dict) -> str:
    base, base_rel = _resolve_path(workspace, args.get("path", "."))
    if not base.exists():
        return f"Error: path does not exist: {base_rel}"
    if not base.is_dir():
        return f"Error: not a directory: {base_rel}"
    try:
        depth = int(args.get("depth", 2) or 2)
    except (TypeError, ValueError):
        depth = 2
    depth = max(1, min(4, depth))
    entries: list[str] = []
    truncated = False
    root = Path(workspace).resolve()

    def inside_root(path: Path) -> bool:
        try:
            path.resolve().relative_to(root)
            return True
        except (ValueError, OSError):
            return False

    def walk(directory: Path, rel_prefix: str, level: int) -> None:
        nonlocal truncated
        if level > depth or truncated:
            return
        try:
            children = sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError as exc:
            entries.append(f"Error reading {rel_prefix}: {exc}")
            return
        for child in children:
            if len(entries) >= 300:
                truncated = True
                return
            rel = f"{rel_prefix}/{child.name}" if rel_prefix and rel_prefix != "." else child.name
            if not inside_root(child):
                entries.append(rel + "  (outside workspace; skipped)")
                continue
            try:
                is_dir = child.is_dir()
            except OSError:
                is_dir = False
            if is_dir:
                if child.name in IGNORED_DIRS:
                    entries.append(rel + "/  (skipped)")
                    continue
                entries.append(rel + "/")
                walk(child, rel, level + 1)
            else:
                entries.append(rel)

    walk(base, base_rel, 1)
    if not entries:
        return "(empty directory)"
    output = "\n".join(entries)
    if truncated:
        output += "\n... (truncated at 300 entries)"
    return output


def _tool_read_file(workspace: str, args: dict) -> str:
    path, rel = _resolve_path(workspace, args.get("path"))
    if not path.exists():
        return f"Error: file does not exist: {rel}"
    if not path.is_file():
        return f"Error: not a file: {rel}"
    try:
        if path.stat().st_size > 2_000_000:
            return f"Error: file too large (>2MB): {rel}"
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"Error reading {rel}: {exc}"
    if "\x00" in text:
        return f"Error: binary file: {rel}"
    lines = text.splitlines()
    total = len(lines)
    try:
        start = int(args.get("start_line", 1) or 1)
    except (TypeError, ValueError):
        start = 1
    try:
        end_raw = args.get("end_line")
        end = int(end_raw) if end_raw is not None else start + 399
    except (TypeError, ValueError):
        end = start + 399
    start = max(1, start)
    end = max(start, min(total if total else 1, end, start + 599))
    numbered = [f"{i}: {lines[i - 1]}" for i in range(start, min(end, total) + 1)]
    header = f"File: {rel} (lines {start}-{min(end, total)} of {total})"
    if not numbered:
        return header + "\n(no lines in range)"
    return header + "\n" + "\n".join(numbered)


def _tool_search_files(workspace: str, args: dict) -> str:
    pattern = args.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        return "Error: missing pattern."
    flags = 0 if args.get("case_sensitive") else re.IGNORECASE
    try:
        regex = re.compile(pattern, flags)
    except re.error as exc:
        return f"Error: invalid regular expression: {exc}"
    base, base_rel = _resolve_path(workspace, args.get("path", "."))
    if not base.exists():
        return f"Error: path does not exist: {base_rel}"
    results: list[str] = []
    scanned_files = 0
    truncated = False
    root = Path(workspace).resolve()
    targets = [base] if base.is_file() else [base]
    for target in targets:
        if target.is_file():
            files = [target]
            walk_files = False
        else:
            files = []
            walk_files = True
            for dirpath, dirnames, filenames in os.walk(target):
                dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
                for name in sorted(filenames):
                    files.append(Path(dirpath) / name)
        for file_path in files:
            if truncated:
                break
            try:
                resolved_file = file_path.resolve()
                rel = resolved_file.relative_to(root).as_posix()
                if walk_files and resolved_file.stat().st_size > 512_000:
                    continue
            except (OSError, ValueError):
                continue
            scanned_files += 1
            if scanned_files > 4000:
                truncated = True
                break
            try:
                data = resolved_file.read_bytes()
            except OSError:
                continue
            if b"\x00" in data:
                continue
            text = data.decode("utf-8", errors="replace")
            for lineno, line in enumerate(text.splitlines(), 1):
                if regex.search(line):
                    snippet = line.strip()
                    if len(snippet) > 220:
                        snippet = snippet[:217] + "..."
                    results.append(f"{rel}:{lineno}: {snippet}")
                    if len(results) >= 100:
                        truncated = True
                        break
        if truncated:
            break
    if not results:
        return "(no matches)"
    output = "\n".join(results)
    if truncated:
        output += "\n... (truncated)"
    return output


def _tool_write_file(workspace: str, args: dict) -> str:
    path, rel = _resolve_path(workspace, args.get("path"))
    content = args.get("content")
    if not isinstance(content, str):
        return "Error: content must be a string."
    if path.exists() and path.is_dir():
        return f"Error: target is a directory: {rel}"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as exc:
        return f"Error writing {rel}: {exc}"
    return f"Wrote {len(content)} chars to {rel}"


def _tool_edit_file(workspace: str, args: dict) -> str:
    path, rel = _resolve_path(workspace, args.get("path"))
    old_text = args.get("old_text")
    new_text = args.get("new_text")
    if not isinstance(old_text, str) or not old_text:
        return "Error: old_text must be a non-empty string."
    if not isinstance(new_text, str):
        return "Error: new_text must be a string."
    if not path.exists():
        return f"Error: file does not exist: {rel}"
    if not path.is_file():
        return f"Error: not a file: {rel}"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return f"Error reading {rel}: {exc}"
    count = text.count(old_text)
    if count == 0:
        return f"Error: old_text not found in {rel}."
    replace_all = bool(args.get("replace_all", False))
    if count > 1 and not replace_all:
        return (
            f"Error: old_text appears {count} times in {rel}; provide more context "
            "or set replace_all=true."
        )
    updated = text.replace(old_text, new_text) if replace_all else text.replace(old_text, new_text, 1)
    try:
        path.write_text(updated, encoding="utf-8")
    except OSError as exc:
        return f"Error writing {rel}: {exc}"
    return f"Edited {rel}: replaced {count if replace_all else 1} occurrence(s)."


def _tool_run_command(workspace: str, args: dict, cancel_event=None) -> str:
    command = args.get("command")
    if not isinstance(command, str) or not command.strip():
        return "Error: missing command."
    try:
        timeout = int(args.get("timeout", 30) or 30)
    except (TypeError, ValueError):
        timeout = 30
    timeout = max(1, min(120, timeout))
    shell_bin = "/bin/bash" if os.path.exists("/bin/bash") else "/bin/sh"
    env = os.environ.copy()
    env.setdefault("PAGER", "cat")
    env.setdefault("GIT_PAGER", "cat")
    env["TERM"] = "dumb"
    output_parts: list[str] = []
    reader_done = threading.Event()
    try:
        proc = subprocess.Popen(
            [shell_bin, "-c", command],
            cwd=workspace,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
            env=env,
        )

        def read_output() -> None:
            try:
                if proc.stdout is not None:
                    for line in proc.stdout:
                        output_parts.append(line)
            except Exception:
                pass
            finally:
                reader_done.set()

        threading.Thread(target=read_output, daemon=True).start()
        cancelled = False
        timed_out = False
        start = time.monotonic()
        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break
            if time.monotonic() - start >= timeout:
                timed_out = True
                break
            time.sleep(0.05)
        if proc.poll() is None:
            try:
                os.killpg(os.getpgid(proc.pid), 15)
            except (OSError, ProcessLookupError):
                try:
                    proc.terminate()
                except OSError:
                    pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(proc.pid), 9)
                except (OSError, ProcessLookupError):
                    try:
                        proc.kill()
                    except OSError:
                        pass
                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
        reader_done.wait(1.0)
        code = proc.poll()
        output = "".join(output_parts)
        if cancelled:
            output += "\n[command cancelled by user]"
        elif timed_out:
            output += f"\n[command timed out after {timeout}s]"
    except Exception as exc:  # noqa: BLE001 - subprocess errors vary
        return f"Error running command: {exc}"
    output = _strip_ansi(output or "")
    if len(output) > 12_000:
        output = output[:12_000] + "\n... (output truncated)"
    return f"exit code: {code}\n{output.rstrip()}"


TOOL_EXECUTORS = {
    "list_files": _tool_list_files,
    "read_file": _tool_read_file,
    "search_files": _tool_search_files,
    "write_file": _tool_write_file,
    "edit_file": _tool_edit_file,
    "run_command": _tool_run_command,
}


MAX_WRITE_DIFF_LINES = 40


def write_file_diff(workspace: str, raw_path, content) -> list[dict]:
    """Return display-friendly diff entries for a write_file operation."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        return [{"text": "(missing path)", "kind": "ctx"}]
    if not isinstance(content, str):
        return [{"text": "(content must be a string)", "kind": "ctx"}]
    try:
        path, _rel = _resolve_path(workspace, raw_path)
    except ValueError as exc:
        return [{"text": f"(diff unavailable: {exc})", "kind": "ctx"}]
    new_lines = content.splitlines()
    if not path.exists():
        entries = [
            {"text": "+" + line, "kind": "add"} for line in new_lines[:30]
        ]
        if len(new_lines) > 30:
            entries.append(
                {
                    "text": f"… ({len(new_lines) - 30} more added lines)",
                    "kind": "ctx",
                }
            )
        if not entries:
            entries = [{"text": "+ (empty file)", "kind": "add"}]
        return entries
    if not path.is_file():
        return [{"text": "(target is a directory)", "kind": "ctx"}]
    try:
        if path.stat().st_size > 200_000:
            return [
                {
                    "text": "(existing file is too large to diff; content will be replaced)",
                    "kind": "ctx",
                }
            ]
        old_text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [{"text": f"(diff unavailable: {exc})", "kind": "ctx"}]
    if "\x00" in old_text:
        return [{"text": "(existing file looks binary; diff unavailable)", "kind": "ctx"}]
    old_lines = old_text.splitlines()
    if old_lines == new_lines:
        return [{"text": "(no changes — content matches existing file)", "kind": "ctx"}]
    diff = list(
        difflib.unified_diff(old_lines, new_lines, lineterm="", n=2)
    )
    entries: list[dict] = []
    for line in diff:
        if line.startswith("---") or line.startswith("+++"):
            continue
        if line.startswith("@@"):
            kind = "hunk"
        elif line.startswith("-"):
            kind = "del"
        elif line.startswith("+"):
            kind = "add"
        else:
            kind = "ctx"
        entries.append({"text": line, "kind": kind})
        if len(entries) >= MAX_WRITE_DIFF_LINES:
            entries.append({"text": "… (diff truncated)", "kind": "ctx"})
            break
    return entries or [{"text": "(no changes)", "kind": "ctx"}]


def execute_tool(name: str, args: dict, workspace: str, cancel_event=None) -> str:
    executor = TOOL_EXECUTORS.get(name)
    if executor is None:
        return f"Error: unknown tool {name!r}."
    try:
        if name == "run_command":
            return executor(workspace, args, cancel_event=cancel_event)
        return executor(workspace, args)
    except Exception as exc:  # noqa: BLE001 - keep tool errors textual
        return f"Error: {exc}"


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def summarize_tool_call(name: str, args: dict) -> str:
    try:
        if name == "list_files":
            return f"list_files({args.get('path', '.')}, depth={args.get('depth', 2)})"
        if name == "read_file":
            rng = ""
            if args.get("start_line") is not None or args.get("end_line") is not None:
                rng = f", lines {args.get('start_line', 1)}-{args.get('end_line', '?')}"
            return f"read_file({args.get('path', '')}{rng})"
        if name == "search_files":
            return f"search_files({args.get('pattern', '')!r}, path={args.get('path', '.')})"
        if name == "write_file":
            content = str(args.get("content", ""))
            return f"write_file({args.get('path', '')}, {len(content)} chars)"
        if name == "edit_file":
            old = str(args.get("old_text", ""))
            new = str(args.get("new_text", ""))
            return f"edit_file({args.get('path', '')}, {len(old)} → {len(new)} chars)"
        if name == "run_command":
            return f"run_command({_truncate(str(args.get('command', '')), 120)!r})"
    except Exception:
        pass
    return f"{name}(...)"


def confirmation_preview(name: str, args: dict, workspace: str | None = None) -> list[str]:
    lines: list[str] = []
    if name == "write_file":
        path = args.get("path", "")
        content = str(args.get("content", ""))
        exists = False
        if workspace:
            try:
                target, _rel = _resolve_path(workspace, path)
                exists = target.exists() and target.is_file()
            except ValueError:
                exists = False
        lines.append(
            ("Overwrite existing file: " if exists else "Create new file: ")
            + str(path)
        )
        lines.append(f"Content: {len(content)} chars")
        lines.append("")
        if workspace:
            for entry in write_file_diff(workspace, path, content):
                lines.append("  " + entry.get("text", "")[:300])
        elif content:
            preview_lines = content.splitlines()
            for line in preview_lines[:8]:
                lines.append(line[:200])
            if len(preview_lines) > 8:
                lines.append(f"... ({len(preview_lines) - 8} more lines)")
    elif name == "edit_file":
        path = args.get("path", "")
        old_text = str(args.get("old_text", ""))
        new_text = str(args.get("new_text", ""))
        lines.append(f"Edit file: {path}")
        lines.append("")
        lines.append("Replace:")
        for line in old_text.splitlines()[:8] or [""]:
            lines.append("  - " + line[:200])
        if len(old_text.splitlines()) > 8:
            lines.append("  ... (more)")
        lines.append("With:")
        for line in new_text.splitlines()[:8] or [""]:
            lines.append("  + " + line[:200])
        if len(new_text.splitlines()) > 8:
            lines.append("  ... (more)")
    elif name == "run_command":
        command = str(args.get("command", ""))
        timeout = args.get("timeout", 30)
        lines.append("Run command in workspace:")
        lines.append("")
        for line in command.splitlines()[:12] or [""]:
            lines.append("  " + line[:300])
        if len(command.splitlines()) > 12:
            lines.append("  ...")
        lines.append("")
        lines.append(f"Timeout: {timeout}s")
    else:
        lines.append(f"{name}: {args}")
    return lines
