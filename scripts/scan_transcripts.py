"""Scan Claude Code JSONL transcripts for non-auto-allowed bash commands.

Usage:
    python scripts/scan_transcripts.py [--limit N] [--top N]

This helps identify candidates to add to the Claude Code allowlist so that
read-only commands stop prompting for permission.
"""

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Scan Claude Code transcripts for allowlist candidates."
    )
    p.add_argument(
        "--limit",
        type=int,
        default=50,
        metavar="N",
        help="Number of most-recent JSONL files to scan (default: 50)",
    )
    p.add_argument(
        "--top",
        type=int,
        default=30,
        metavar="N",
        help="Number of top results to display (default: 30)",
    )
    p.add_argument(
        "--projects-dir",
        type=Path,
        default=None,
        metavar="PATH",
        help="Path to Claude Code projects directory (default: ~/.claude/projects)",
    )
    return p


def scan(projects_dir: Path, limit: int, top: int) -> None:
    jsonl_files: list[Path] = []
    for root, dirs, files in os.walk(str(projects_dir)):
        for f in files:
            if f.endswith(".jsonl"):
                jsonl_files.append(Path(root) / f)

    jsonl_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    jsonl_files = jsonl_files[:limit]

    commands: list[str] = []
    for jf in jsonl_files:
        try:
            with open(str(jf), encoding="utf-8", errors="ignore") as fh:
                for line in fh:
                    try:
                        obj = json.loads(line)
                        msg = obj.get("message", {})
                        if msg.get("role") != "assistant":
                            continue
                        for block in msg.get("content", []):
                            if (
                                block.get("type") == "tool_use"
                                and block.get("name") == "Bash"
                            ):
                                cmd = block.get("input", {}).get("command", "")
                                if cmd:
                                    commands.append(cmd)
                    except Exception:
                        pass
        except Exception:
            pass

    print(f"Total bash calls scanned: {len(commands)}", file=sys.stderr)

    # Tokens auto-allowed by Claude Code - skip these entirely
    AUTO_SKIP = {
        "cal", "uptime", "cat", "head", "tail", "wc", "stat", "strings",
        "hexdump", "od", "nl", "id", "uname", "free", "df", "du", "locale",
        "groups", "nproc", "basename", "dirname", "realpath", "cut", "paste",
        "tr", "column", "tac", "rev", "fold", "expand", "unexpand", "fmt",
        "comm", "cmp", "numfmt", "readlink", "diff", "true", "false", "sleep",
        "type", "expr", "seq", "tsort", "pr", "echo", "ls", "cd", "pwd",
        "whoami", "alias", "sort", "grep", "egrep", "fgrep", "find", "sed",
        "rg", "jq", "uniq", "date", "which", "ps", "file", "tree", "tput",
        "xargs", "test",
        # git and gh are auto-allowed for read-only subcommands
        "git", "gh",
        # always read-only
        "man", "help",
    }

    # Interpreters/shells/package runners - never allowlist with wildcard
    NO_WILDCARD = {
        "python", "python3", "python.exe", "node", "bun", "deno", "ruby",
        "perl", "php", "lua", "bash", "sh", "zsh", "fish", "eval", "exec",
        "ssh", "npx", "bunx", "uvx", "pyright", "tsc",
    }

    # Mutating commands - skip entirely
    MUTATING = {
        "pip", "npm", "yarn", "pnpm", "cargo", "go", "make", "just",
        "rm", "del", "rmdir", "touch", "tee", "write",
        "powershell", "pwsh", "taskkill", "schtasks",
        "docker", "kubectl", "helm",
        "cp", "ln", "chmod", "chown", "chgrp",
        "export",
        "kill", "pkill", "killall",
        "apt", "apt-get", "brew", "choco", "winget", "scoop",
        "pip3",
    }

    def strip_env(cmd: str) -> str:
        cmd = cmd.strip()
        while re.match(r"^[A-Za-z_][A-Za-z_0-9]*=\S*\s+", cmd):
            cmd = re.sub(r"^[A-Za-z_][A-Za-z_0-9]*=\S*\s+", "", cmd).strip()
        return cmd

    def get_tokens(cmd: str) -> list[str]:
        cmd = strip_env(cmd)
        return cmd.split() if cmd else []

    interesting: Counter = Counter()

    for raw in commands:
        first_line = raw.split("\n")[0]
        subcmds = re.split(r"\|{1,2}|&&|;", first_line)
        for sub in subcmds:
            sub = sub.strip()
            if not sub:
                continue
            tokens = get_tokens(sub)
            if not tokens:
                continue
            tok0 = tokens[0]
            base = re.sub(r"^.*[/\\]", "", tok0)
            base = re.sub(r"\.[a-z]+$", "", base)
            base_lower = base.lower()

            if base_lower in AUTO_SKIP or tok0 in AUTO_SKIP:
                continue
            if base_lower in NO_WILDCARD or tok0 in NO_WILDCARD:
                continue
            if base_lower in MUTATING or tok0 in MUTATING:
                continue
            if not tok0 or tok0.startswith("-") or tok0.startswith("#") or tok0.isdigit():
                continue

            tok1 = tokens[1] if len(tokens) > 1 else ""
            pair = tok0 if not tok1 or tok1.startswith("-") else tok0 + " " + tok1
            interesting[pair] += 1

    print("Non-auto-allowed commands (sorted by frequency):")
    for pair, count in interesting.most_common(top):
        print(f"{count:5d}  {pair}")


def main() -> None:
    args = build_arg_parser().parse_args()
    projects_dir = args.projects_dir or (Path.home() / ".claude" / "projects")
    if not projects_dir.is_dir():
        print(f"Projects directory not found: {projects_dir}", file=sys.stderr)
        sys.exit(1)
    scan(projects_dir=projects_dir, limit=args.limit, top=args.top)


if __name__ == "__main__":
    main()
