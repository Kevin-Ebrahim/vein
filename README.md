# Vein

A keyboard-driven Git worktree manager for Linux, written in Blood. Browse projects, resume an agent’s checkout, and see which branches are touching the same files. Vein reads Git’s worktree registry and needs no daemon.

## Start

Build with Blood 0.0.26 and Git on Linux. The package pins the compiler and its dependencies. Vein uses util-linux `flock` during creation and local setup, and GNU `du` for disk usage.

```sh
blood build
./vein                    # Browse ~/Dev
./vein .                  # Focus on this repository
./vein list . --fast --json
./vein help ensure
```

Run `vein` once it is on your PATH. You can also pass a directory containing repositories up to two levels deep. Discovery skips hidden folders, `node_modules` and `worktrees` directories. Git supplies linked checkouts even outside the scan root. Only open trusted projects. Git can run local hooks and filters.

## Get around

| Keys | Action |
| --- | --- |
| ↑ ↓ or j k · g G | Move through rows · first or last |
| ← → | Jump between projects |
| / · Ctrl-U | Search by project, branch, path or @owner · clear input |
| Enter · t | Open Neovim · start a subshell in the checkout |
| Space · s | Inspect history, changes and removal blockers · measure disk usage |
| o · O | Compare this checkout with its peers · compare all pairs in its repository |
| c | Review linked checkouts in the current filter for cleanup |
| n · b | Create from the selected commit · reopen an unused local branch |
| d | Preview one removal. Only a fresh y press confirms |
| r · ? · Esc · q | Refresh · search actions · go back · quit |

In the all-pairs view, press ← or → to jump to either side. In cleanup, use Space to inspect a candidate before pressing d. A clean Git status can still hide protected files.

To change directories **in the current Bash shell**, source the optional helper from this checkout. It leaves your shell configuration alone.

```bash
source shell/vein.bash
vein_cd                    # Type to search. Enter selects. Esc cancels.
vein_cd @job-7
```

## Coordinate work

```sh
vein -C . list --fast --json
vein overlap src/search --json
vein ensure feat/search --from main --owner job-7 --reserve src/search --json
vein -C . pick @job-7 --json
vein overlap --all --json
```

Use the returned `data.path` for subsequent work. A claim is a cooperative Git worktree lock. It survives a crashed agent. A reservation records intent before edits appear in Git. Other Vein reservations cannot claim overlapping paths. Plain Git and editors can still write them. [Agent guide and recovery](docs/agents.md).

## Lifecycle and safety

- `feat/search` goes under `~/Dev/worktrees/<repo>/feat-search`. New worktrees start at a commit and exclude uncommitted changes. Existing branches retain their own tips.
- When the primary checkout opts in with `.worktreeinclude`, Vein invokes `t3-worktree-include`. Use root-anchored patterns and verify the file is ignored in both checkouts. Existing local values are preserved.
- Removal keeps the branch. Vein refuses primary, detached, unborn, missing, unverified, locked or changed checkouts. It checks ignored and unindexed files, hidden index flags, submodules, nested repositories, active Git operations, mounts, private history and visible Linux working directories. It repeats these checks before calling Git without force.
- Review open editors and external workspaces yourself. Unsaved buffers and some processes are invisible. Checks cannot prevent unrelated writers racing the final Git command. Stop other writers before confirming.
- Upstream distance is local and reflects the last fetch. A behind label means the linked commit is a strict ancestor of the primary commit. Overlap identifies shared paths. It cannot predict every merge conflict.

## Repository guide

| Directory | Responsibility |
| --- | --- |
| [src/main.blood](src/main.blood) | Routing, terminal startup and launching a selection |
| [src/worktrees](src/worktrees) | Git state, location verification, claims, setup, comparison and removal |
| [src/cli](src/cli) | Arguments, help and versioned responses |
| [src/tui](src/tui) | Browser, keyboard handling, asynchronous reads and rendering |
| [tests](tests) | Blood regression tests and executable tests in disposable Git repositories |
| [shell](shell) | Optional Bash integration |

Run `blood check`, `blood test`, `blood lint`, `blood build`, then `python3 tests/integration.py ./vein`. The executable tests use Python 3.11+ and an isolated home directory.
