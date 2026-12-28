---
description: Release one small fix from the verified deployed commit, never from newer main; then port it cleanly.
scripts:
  sh: .devspark/scripts/bash/release-branch.sh $ARGUMENTS --json
  ps: .devspark/scripts/powershell/release-branch.ps1 $ARGUMENTS -Json
---

## User Input

```text
$ARGUMENTS
```

Load the shared command preamble contract. This command has `start`, `pr`, and `finish`
steps; do not pass natural-language input straight to the helper. Translate confirmed choices
to the explicit helper arguments below. A quickfix is for a future standard release, not this.

## Deployment source of truth

Read only the configured release pipeline metadata: latest successful deployment **per target**
-> release instance -> pinned artifact -> build source SHA. Cross-check retained Build API data.
Preserve original and mapped SHAs when source history was migrated; verify the destination commit
exists in the repository. Never substitute `main`, latest build, release creation, or branch tip.
If a build was purged, identify the unavailable check explicitly and use the exact retained
artifact metadata only with confirmation. Missing or ambiguous evidence blocks the workflow.

Query all configured targets, all attempts, and paginate if needed. A rollback is a newer
deployment of an older build. Recover soft-deleted release evidence when available, distinguishing
`lastModifiedOn` from `completedOn`. Select a target explicitly if deployed commits differ.
Do not access or deploy production applications.

The helper takes a sanitized evidence JSON file using the schema in the release-management
guide. It validates the repository, successful records and full SHAs, **not** their authenticity
or freshness. Verify them against the service immediately before each step. Never treat a
hand-written JSON file as proof of deployment. Keep cumulative evidence and generated history in
the configured canonical docs repository; temporary query output is not a second deployment ledger.

## Start

1. Establish the exact deployed SHA and live `release/<version>` branch. Fetch authorized refs
   read-only. Keep the worktree clean; never stash, reset or overwrite unrelated work.
2. If the deployed legacy release has no tag/branch, offer a one-time bootstrap:
   `release-branch.sh bootstrap --tag <version> --evidence <file> --dry-run`.
   Show provenance and exact SHA; rerun with `--yes` only when approved. PowerShell uses
   `release-branch.ps1` with `-DryRun` / `-Yes`. This cuts from deployment evidence without
   running standard release, archiving, changing source files or bringing in `main`.
3. Agree one problem, explicit files/directories in scope, and verification. No opportunistic
   dependency updates, telemetry changes or refactoring.
4. Preview `release-branch.sh hotfix-start --release release/<version> --evidence <file>
   --name <slug> --scope <path> [--scope <path>] --dry-run`. Add `--target <name>` when needed.
   Confirm before `--yes`. The helper calls `new-branch --type hotfix --base <deployed-sha>`,
   creates `NNN-hotfix-<slug>` and its `.devspark.work/hotfixes/<branch>.json` record.
   Fill the problem and verification evidence into that record without removing provenance,
   scope or port status. Implement and verify only this fix; commit it and the record together.
5. If the live branch is ahead of deployment, show every additional commit. Stop unless explicitly
   confirmed with `--allow-release-ahead`; building that branch would include those commits too.

## PR

1. Refresh deployment evidence and remote release/main refs read-only. Run
   `release-branch.sh hotfix-check --record <record> --evidence <file>`.
   This rejects a changed deployed base, scope leaks and undeployed commits from `main`.
   Reconfirm changed scope or release-tip changes; never bypass a failed check.
2. Run the required targeted tests/build. Show the complete deployed-base-to-PR diff.
3. After approval, open the PR with `create-pr`'s explicit base set to the live release branch,
   not default `main`. Include deployment/build IDs, deployed SHA, scope and verification.
   Apply the normal reviewers, linked-work and validation policies to `release/*`; never bypass
   policies. Use an allowed squash merge so finish and one-commit ports have a single non-merge
   source SHA. If repository policy disallows that, stop for a process decision, not a bypass.
   Obtain the required independent approval. Retain the hotfix source branch through finish.

## Finish

1. Confirm the PR is merged and resolve its actual merged/squash SHA. Refresh evidence and refs,
   check out the live release branch, and run its required build/tests. Review its whole delta
   from the deployed SHA; stop on unrelated changes.
2. Choose the next patch/build tag under the repository's existing scheme. Never move a tag.
   Preview `release-branch.sh hotfix-finish --record <record> --evidence <file>
   --source <merged-sha> --tag <next-version> --dry-run`; then confirm before `--yes`.
   The helper checks merged patch identity and tags this release branch. It does not publish.
3. Resolve the release-branch build's exact ID and source SHA. Report its pinned artifact for
   authorized promotion; never deploy latest `main` or claim a deployment occurred.
4. Invoke `/devspark-cherry-pick <merged-sha> --to main` and separately for any newer candidate.
   Track each port as open, merged, or not needed with a reason in the canonical release history.
   A picked commit or open PR is not a merged port.
5. Update canonical generated release history from verified cumulative provenance; do not manually
   edit generated rows or drop retained history because upstream records expired. Preserve
   per-target state, source PR/SHA, tag, branch, build and deployment evidence.

Hotfix never archives, runs the standard Knowledge sweep, edits `main`'s CHANGELOG or bumps
`main`'s version files. Keep the live release branch open until all production targets supersede
it, then lock and retain it. Never merge `main` into it or merge the release branch back to `main`.
Push tags/branches or open PRs only with explicit authorization; never deploy production.
