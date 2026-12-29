#!/usr/bin/env python3
"""Run against a built Vein executable with tests/integration.py ./vein."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent


class VeinCLI(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="vein tests ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.repo = self.home / "primary repo"
        self.repo.mkdir()
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{self.bin}:{os.defpath}",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "VEIN_BIN": str(VEIN),
        }
        self.git("init", "-b", "main")
        (self.repo / ".gitignore").write_text(".local\n")
        self.git("add", ".gitignore")
        self.git(
            "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "commit", "-m", "Initial commit",
        )

    def git(self, *args):
        return subprocess.run(
            ["git", *args], cwd=self.repo, env=self.env, check=True,
            stdout=subprocess.PIPE, text=True, timeout=15,
        ).stdout.strip()

    def vein(self, command, *args, status=0, error=None):
        result = subprocess.run(
            [VEIN, "--json", command, *args], cwd=self.repo, env=self.env,
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, status, result)
        reply = json.loads(result.stdout)
        self.assertEqual(reply["version"], 1)
        self.assertEqual(reply["command"], command)
        self.assertIs(reply["ok"], status == 0)
        if error:
            self.assertEqual(reply["error"]["code"], error)
        return reply["data"]

    def install_helper(self, script):
        (self.repo / ".worktreeinclude").write_text("/.local\n")
        helper = self.bin / "t3-worktree-include"
        helper.write_text("#!/bin/sh\nset -eu\n" + dedent(script))
        helper.chmod(0o700)

    def test_lifecycle_through_symlinked_workspace(self):
        storage = self.home / "workspace storage"
        storage.mkdir()
        (self.home / "Dev").symlink_to(storage)
        created = self.vein("ensure", "feat/test", "--owner", "first", "--from", "main")
        path = storage / "worktrees" / self.repo.name / "feat-test"
        self.assertEqual(created["path"], str(path))
        self.assertEqual(self.git("-C", path, "branch", "--show-current"), "feat/test")
        self.assertEqual(self.vein("path", "feat/test")["owner"], "first")
        self.vein("release", path, "--owner", "first")
        preview = self.vein("remove", path)
        self.assertTrue(path.is_dir())
        self.vein("remove", path, "--confirm", preview["confirm"])
        self.assertFalse(path.exists())
        self.assertEqual(self.git("rev-parse", "refs/heads/feat/test"), created["head"])

    def test_duplicate_agent_during_setup(self):
        # Start the second process inside setup so the two requests always overlap.
        self.install_helper("""
            cd "$T3CODE_WORKTREE_PATH"
            status=0
            "$VEIN_BIN" --json ensure topic --owner second > "$HOME/reply" || status=$?
            echo "$status" > "$HOME/exit"
        """)
        self.vein("ensure", "topic", "--owner", "first")
        duplicate = json.loads((self.home / "reply").read_text())
        self.assertEqual(int((self.home / "exit").read_text()), 4, duplicate)
        self.assertEqual(duplicate["error"]["code"], "busy")
        self.vein("ensure", "topic", "--owner", "second", status=1, error="claimed")
        self.assertEqual(self.vein("path", "topic")["owner"], "first")

    def test_failed_setup_can_resume_without_recreating_the_worktree(self):
        self.install_helper("""
            target="$T3CODE_WORKTREE_PATH/.local"
            [ ! -e "$target" ] || exit 0
            if [ "${1:-}" = --dry-run ]; then
                echo .local
            else
                cp "$T3CODE_PROJECT_ROOT/.local" "$target"
            fi
        """)
        # The source file is missing during the first attempt.
        request = ("ensure", "topic", "--owner", "first")
        failed = self.vein(*request, status=3, error="partial")
        self.assertEqual(failed["setup"], "failed")
        path = self.home / "Dev/worktrees" / self.repo.name / "topic"
        self.assertEqual(failed["path"], str(path))
        (self.repo / ".local").write_text("fixture")
        pending = self.vein(*request, status=3, error="partial")
        self.assertEqual((pending["action"], pending["setup"]), ("reuse", "pending"))
        self.vein("setup", path, "--owner", "second", status=1, error="claimed")
        self.assertFalse((path / ".local").exists())
        self.assertEqual(self.vein("setup", path, "--owner", "first")["setup"], "ready")
        self.assertEqual((path / ".local").read_text(), "fixture")
        self.assertEqual(self.vein(*request)["setup"], "ready")

    def test_multiple_registrations_do_not_silently_pick_one_checkout(self):
        self.git("worktree", "add", "-q", "-b", "topic", self.home / "one")
        self.git("worktree", "add", "-q", "--force", self.home / "two", "topic")
        for command in ("path", "ensure"):
            with self.subTest(command=command):
                self.vein(command, "topic", status=1, error="ambiguous")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: tests/integration.py PATH_TO_VEIN")
    VEIN = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
