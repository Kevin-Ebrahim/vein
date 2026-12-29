# Vein

A keyboard-driven Git worktree manager written in Blood. Vein reads Git's worktree registry on each scan and keeps no separate database.

## Run

Build with Blood 0.0.26 and Git on Linux. The package pins the compiler and its dependencies.

```sh
blood build --dev
./vein                    # Browse ~/Dev
./vein ~/Dev/pleat        # Focus on a single checkout and its worktrees
./vein list ~/Dev         # Print a plain-text inventory
```

Pass a repository or a directory containing repositories up to two levels deep. Discovery skips hidden directories, node_modules and worktrees folders. Git supplies the linked checkouts, including those outside the search root. Only open trusted repositories. Git can run local hooks and filters.

## Keys

| Key | Action |
| --- | --- |
| ↑ ↓ or j k | Move the selection |
| g / G | Jump to the first or last result |
| / | Filter by repository, branch or path. Enter accepts and Esc clears |
| Space | Inspect the selected worktree. Space or Esc returns to the filtered list |
| Enter | Open the checkout in Neovim |
| t | Start a shell in the checkout. Use exit to return to the original shell |
| n | Create a branch and worktree from the selected commit |
| b | Choose an existing local branch. Type to filter, use ↑ ↓ to select and Enter to add its worktree |
| d | Request removal. Only y confirms |
| s | Measure disk usage with du |
| r | Rescan and keep the selection if possible |
| ? / q | Show help or quit |

## Worktree details

Press Space to see the latest commit, ahead and behind counts relative to the primary checkout, upstream tracking, disk usage, removal blockers and file paths. Use ↑ ↓ or j k to scroll, g / G for the first or last line and r to refresh the selected checkout. Disk usage and ignored paths are loaded on demand. Upstream status uses local Git refs and reflects the last fetch for remote branches.

Changed paths use Git’s two status columns for the index and working tree. `??` marks untracked files. Ignored paths appear separately. The change count is the number of Git status entries with rename detection off. An untracked directory can count as one entry. A `behind` label means the linked commit is a strict ancestor of the primary checkout's current commit. Vein does not contact a remote or check PR status.

## Creating and removing worktrees

New branches such as `feat/search` go under `~/Dev/worktrees/<repo>/feat-search`. The new checkout starts at the selected commit and excludes uncommitted changes. Use `b` to reopen a branch after removal. The picker excludes branches already checked out and starts the worktree at the chosen branch’s own tip. Neither action overwrites an existing destination. If the primary checkout has a `.worktreeinclude`, Vein calls the optional `t3-worktree-include` helper. A helper failure leaves the new checkout in place.

Removal keeps the branch. Vein refuses primary, locked, detached, missing and dirty checkouts. After confirmation it checks the registration, branch and commit again, checks for ignored and untracked files, then asks Git to remove the checkout without force. A checkout marked clean can still contain ignored files and be protected.

## Code guide

Vein is one Blood package. Start at [src/main.blood](src/main.blood) to see how it selects a terminal or plain output.

- [src/worktrees](src/worktrees) reads Git state and owns checkout operations. Follow `parse_trees` in [inventory.blood](src/worktrees/inventory.blood) from NUL-delimited records to rows. Compare it with `inventory`, which declares filesystem and process effects.
- [src/tui](src/tui) handles keyboard input and renders the browser, branch picker and details.
- [tests](tests) exercises the workflows using disposable repositories and Blood’s terminal test harness.

Run `blood check`, `blood test` and `blood lint` from the repository root.
