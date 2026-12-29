#!/usr/bin/env python3
"""Run against a built Vein executable with tests/integration.py ./vein."""

import json
import os
import select
import subprocess
import sys
import termios
import time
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

    def install_checkout_hook(self, script):
        hook = self.repo / ".git/hooks/post-checkout"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nset -eu\n" + dedent(script))
        hook.chmod(0o700)

    def test_retry_waits_for_a_surviving_checkout_hook(self):
        self.install_checkout_hook("""
            touch "$HOME/started"
            while [ ! -e "$HOME/finish" ]; do sleep 0.02; done
            git -c user.name=Test -c user.email=test@example.invalid commit --allow-empty -qm hook
        """)
        args = ("ensure", "topic", "--owner", "first")
        with subprocess.Popen([VEIN, "--json", *args], cwd=self.repo, env=self.env,
                              stdout=subprocess.DEVNULL) as first:
            try:
                for _ in range(200):
                    if (self.home / "started").exists():
                        break
                    time.sleep(0.02)
                self.assertTrue((self.home / "started").exists())
                first.kill()
                first.wait(timeout=5)
                self.vein(*args, status=4, error="busy")
            finally:
                (self.home / "finish").touch()
        for _ in range(200):
            result = subprocess.run([VEIN, "--json", *args], cwd=self.repo, env=self.env,
                                    capture_output=True, timeout=5)
            if result.returncode != 4:
                break
            time.sleep(0.02)
        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(json.loads(result.stdout)["data"]["head"], self.git("rev-parse", "topic"))

    def test_partial_creation_reports_the_commit_and_claim_left_by_a_hook(self):
        self.install_helper('touch "$HOME/helper-ran"')
        self.install_checkout_hook("""
            git -c user.name=Test -c user.email=test@example.invalid commit -qm generated --allow-empty
            git worktree unlock "$PWD"
        """)
        data = self.vein(
            "ensure", "topic", "--owner", "first", "--reserve", "src", status=3, error="partial"
        )
        self.assertEqual(data["setup"], "checkout_failed")
        self.assertEqual(data["head"], self.git("rev-parse", "topic"))
        self.assertNotEqual(data["head"], self.git("rev-parse", "main"))
        self.assertEqual((data["owner"], data["reserved"]), ("", []))
        self.assertFalse((self.home / "helper-ran").exists())

    def test_hook_removing_index_blocks_setup_before_it_runs(self):
        self.install_helper('touch "$HOME/helper-ran"')
        self.install_checkout_hook('rm "$(git rev-parse --git-path index)"')
        data = self.vein("ensure", "topic", status=3, error="partial")
        self.assertEqual(data["setup"], "checkout_failed")
        self.assertFalse((self.home / "helper-ran").exists())
        self.vein("ensure", "topic", status=1, error="incomplete_checkout")

    def test_helper_changing_the_branch_is_not_reported_as_ready(self):
        self.install_helper("""
            cd "$T3CODE_WORKTREE_PATH"
            git branch -m renamed
        """)
        data = self.vein("ensure", "topic", status=3, error="partial")
        self.assertEqual((data["setup"], data["branch"]), ("checkout_failed", "renamed"))
        self.assertEqual(self.vein("path", "renamed")["path"], data["path"])

    def test_reuse_checks_the_index_after_the_helper_preview(self):
        self.vein("ensure", "topic")
        self.install_helper("""
            cd "$T3CODE_WORKTREE_PATH"
            touch "$(git rev-parse --git-path index.lock)"
        """)
        data = self.vein("ensure", "topic", status=3, error="partial")
        self.assertEqual((data["action"], data["setup"]), ("reuse", "checkout_failed"))

    def test_an_interrupted_copy_cannot_turn_into_a_silent_success(self):
        self.install_helper("""
            target="$T3CODE_WORKTREE_PATH/.local"
            [ ! -e "$target" ] || exit 0
            echo incomplete > "$target"
            exit 1
        """)
        first = self.vein("ensure", "topic", status=3, error="partial")
        retry = self.vein("ensure", "topic", status=3, error="partial")
        self.assertEqual(retry["setup"], "interrupted")
        repair = self.vein("setup", first["path"], status=3, error="partial")
        self.assertEqual(repair["setup"], "interrupted")
        self.assertEqual((Path(first["path"]) / ".local").read_text(), "incomplete\n")

    def test_repository_context_from_a_nested_directory(self):
        task = self.vein("ensure", "work", "--owner", "issue")
        subdir = Path(task["path"]) / "src/features"
        subdir.mkdir(parents=True)
        self.assertEqual(self.vein("pick", "-C", subdir, "@issue")["path"], task["path"])
        self.assertEqual(len(self.vein("list", "-C", subdir, "--fast")["worktrees"]), 2)
        self.assertEqual(len(self.vein("review", "-C", subdir)["worktrees"]), 1)
        self.assertEqual(self.vein("list", subdir)["worktrees"], [])

    def test_automation_never_resumes_a_different_owner_by_prefix(self):
        first = self.vein("ensure", "one", "--owner", "job-1")
        self.vein("ensure", "two", "--owner", "job-10")
        self.assertEqual(self.vein("pick", "-C", ".", "@job-1")["path"], first["path"])
        self.vein("release", first["path"], "--owner", "job-1")
        self.vein("pick", "-C", ".", "@job-1", status=1, error="not_found")

    def test_pick_keeps_terminal_output_out_of_a_captured_path(self):
        # Match command substitution. stdin and stderr are a terminal, stdout is a pipe.
        for key, status, expected in [(b"\r", 0, os.fsencode(self.repo) + b"\n"), (b"\x1b", 1, b"")]:
            with self.subTest(key=key):
                master, slave = os.openpty()
                self.addCleanup(os.close, master)
                self.addCleanup(os.close, slave)
                termios.tcsetwinsize(slave, (16, 80))
                before = termios.tcgetattr(slave)
                with subprocess.Popen(
                    [VEIN, "-C", ".", "pick", "main"], cwd=self.repo,
                    env={**self.env, "TERM": "xterm-256color"}, stdin=slave, stderr=slave,
                    stdout=subprocess.PIPE,
                ) as process:
                    try:
                        screen = b""
                        while b"Enter" not in screen:
                            self.assertTrue(select.select([master], [], [], 3)[0], "picker did not render")
                            screen += os.read(master, 8192)
                        os.write(master, key)
                        out, _ = process.communicate(timeout=5)
                    finally:
                        if process.poll() is None:
                            process.kill()
                    self.assertEqual((process.returncode, out), (status, expected))
                    self.assertEqual(termios.tcgetattr(slave), before)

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

    def test_explicit_setup_rechecks_the_claim_after_the_helper(self):
        created = self.vein("ensure", "topic", "--owner", "first")
        self.install_helper("""
            cd "$T3CODE_WORKTREE_PATH"
            git worktree unlock "$PWD"
        """)
        data = self.vein("setup", created["path"], "--owner", "first", status=3, error="partial")
        self.assertEqual(data["setup"], "checkout_failed")
        self.assertEqual(self.vein("path", "topic")["owner"], "")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: tests/integration.py PATH_TO_VEIN")
    VEIN = Path(sys.argv.pop(1)).resolve(strict=True)
    unittest.main()
