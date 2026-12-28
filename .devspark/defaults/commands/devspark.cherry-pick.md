---
description: Port one verified commit onto a fresh target-based branch with traceable cherry-pick and no automatic conflict resolution.
scripts:
  sh: .devspark/scripts/bash/release-branch.sh $ARGUMENTS --json
  ps: .devspark/scripts/powershell/release-branch.ps1 $ARGUMENTS -Json
---

## User Input

```text
$ARGUMENTS
```

Load the shared command preamble contract. Accept one commit or one merged PR and explicit
`--to <branch>`. Resolve a merged PR to its verified merged/squash commit; do not pass a PR
number or natural language to the helper. Refuse merge commits and multi-commit ranges.

1. Fetch the authorized remote's source and target refs read-only; ensure the local target is
   current or explicitly use `origin/<target>`. Require a clean worktree and no unfinished Git
   operation. Never stash or discard existing work.
2. Preview `release-branch.sh cherry-pick --source <sha> --to <target-ref> --dry-run`
   (PowerShell: `release-branch.ps1 cherry-pick --source <sha> --to <target-ref> -DryRun`).
   The helper compares ancestry and stable patch IDs against the target; if already applied,
   report it and stop without a new branch or PR.
3. Show the one-change plan, then rerun with `--yes` / `-Yes` only after confirmation.
   `new-branch --type work --base <target-sha>` creates a fresh `NNN-work-port-*` branch;
   the helper runs `git cherry-pick -x`. Never pick directly onto `main` or `release/*`.
4. On conflict the helper reports files and aborts the pick, leaving the fresh branch at its
   target base. Do not automatically resolve anything. A person may explicitly choose a manual
   retry and resolution, or defer with a tracked port item. Mark any manually resolved port
   for close review.
5. Compare source/picked patch IDs (the helper does this), review the diff, and run the target's
   required build/tests. Any patch mismatch stops PR creation until explicitly reviewed.
6. Only after verification and authorization, open a PR with explicit target base, source
   PR/SHA, picked SHA and verification. Do not push or open PRs merely because a pick succeeded.
   Report a port as open until merged, then update the canonical release history/port record.
   Record a not-needed decision with its reason; never silently lose an outstanding port.
