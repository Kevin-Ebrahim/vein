# Vein for coding agents

Start with `vein help --json` for discovery or `vein help ensure --json` for one operation. Use a public task ID, never a secret. IDs are case-sensitive. Use a distinct one per assignment.

## Acquire and verify a workspace

1. Run `vein -C . list --fast --json` to enumerate this repository and its linked checkouts. Without a root or `-C`, list, review and pick search `~/Dev`. Fast scans leave change counts and ancestry null.
2. Run `vein overlap src/search tests/search --json`. Inspect `data.hits` even on exit 0. Resolve shared work with the owner. Paths are literal and repository-relative.
3. Preview with `vein ensure feat/search --from main --owner job-7 --reserve src/search --reserve tests/search --dry-run --json`. Omit `--dry-run` to acquire. A preview never holds a reservation. Only other reservations block `--reserve`. Unreserved work can still overlap.
4. Check `data.action` (create, attach or reuse), `data.path`, `data.head`, `data.owner`, `data.reserved` and `data.setup`. Run `vein inspect "$workspace" --json` at the returned path before editing. Reuse can return a dirty checkout. Preserve previous edits.
5. Run `vein -C "$workspace" overlap --json` to compare that checkout with siblings. Use `vein overlap --all --json` to find interactions between other workers from a clean primary. Each pair is checked once. Check `data.skipped` for missing coverage.

Overlap compares uncommitted work, untracked files, net changes since each pair’s common ancestor and declared intentions. A match can be a shared path, a file blocking a directory, or a reservation. Read `ours` and `theirs` for the working, committed and reserved flags and the matching scope. Ignored files are excluded. A directory can count as one item in list or inspect, while overlap expands untracked files.

## Recovery

Use the same task ID and branch on retry. `vein -C . pick @job-7 --json` requires an exact owner match. `vein path feat/search --json` finds a registered branch. A missing checkout can still have a live reservation. Check the mount and registration before recovering it. Do not expire claims by age.

An existing unlocked checkout requires explicit adoption with `vein claim "$workspace" --owner job-7 --json` after inspection. A competing claim or reservation returns the other checkout in `error.path` and ownership details in `error.conflict`. A matching retry keeps existing reservations. To change them, coordinate first and release the old claim. Ownership is advisory and visible in `git worktree list --verbose`.

When setup is pending or failed, check the primary’s `.worktreeinclude`, ignore rules, `flock` and `t3-worktree-include`. Retry with `vein setup "$workspace" --owner job-7 --json`. For interrupted setup, verify ignored destinations before retrying. The helper skips existing files, including partial copies. Preserve local overrides. After reviewing, clear only the empty `vein-setup-pending` marker in the linked checkout’s private Git directory. For checkout_failed, inspect Git state and hooks. A later successful reuse cannot prove a previous hook completed.

## Release and remove

Run `vein release "$workspace" --owner job-7 --json` to give up the claim. This preserves the checkout. Use `vein review . --json` for a read-only cleanup survey. Check external workspaces and preserve any unique history. Only remove when authorized, from outside the checkout.

```sh
vein remove "$workspace" --json
# Review the result. Pass the exact data.confirm value in a separate call.
vein remove "$workspace" --confirm "$receipt" --json
```

Never infer deletion permission from a clean status or an old preview. Confirm the registration is gone with `vein -C . list --fast --json`. The local branch remains.

## Machine contract

Every `--json` response is one object on stdout with `version` (1), `ok`, `command`, `data` and `error`. Use `error.code` for decisions. Message wording can change. Null facts are unknown or inapplicable. Keep paths as single arguments and use `--` before option-like operands.

| Exit | Caller action |
| --- | --- |
| 0 | Read the results, including hits and setup state |
| 1 | Inspect the refusal, its path and hint before changing anything |
| 2 | Correct the arguments with `vein help COMMAND` |
| 3 | Partial result. Preserve returned data and resolve incomplete coverage or setup |
| 4 | Another operation is active. Retry the same request with bounded backoff |
