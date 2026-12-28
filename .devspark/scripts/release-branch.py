#!/usr/bin/env python3
"""Local release operations. Deployment evidence is verified read-only by the calling agent."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote


class ReleaseError(Exception):
    pass


def run(*args: str, data: str | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, input=data, capture_output=True, text=True, timeout=120)
    if check and result.returncode:
        raise ReleaseError(f"{args[0]} failed (exit {result.returncode}): {result.stderr.strip()}")
    return result


def git(*args: str) -> str:
    return run("git", *args).stdout.strip()


def commit(ref: str) -> str:
    return git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")


def ancestor(base: str, tip: str) -> bool:
    result = run("git", "merge-base", "--is-ancestor", base, tip, check=False)
    if result.returncode not in (0, 1):
        raise ReleaseError("cannot compare commit ancestry")
    return result.returncode == 0


def clean() -> None:
    if git("status", "--porcelain"):
        raise ReleaseError("clean worktree required; do not stash or discard changes automatically")
    for ref in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
        if run("git", "rev-parse", "-q", "--verify", ref, check=False).returncode == 0:
            raise ReleaseError(f"unfinished Git operation: {ref}")
    for directory in ("rebase-merge", "rebase-apply"):
        if Path(git("rev-parse", "--git-path", directory)).exists():
            raise ReleaseError("finish or abort the rebase first")


def branch_name(name: str) -> None:
    if name.startswith("-") or run("git", "check-ref-format", "--branch", name, check=False).returncode:
        raise ReleaseError("invalid branch name")


def tag_name(name: str) -> None:
    if name.startswith("-") or run("git", "check-ref-format", f"refs/tags/{name}", check=False).returncode:
        raise ReleaseError("invalid tag name")


def exists(ref: str) -> bool:
    return run("git", "show-ref", "--verify", "--quiet", ref, check=False).returncode == 0


def evidence(path: str, target: str | None) -> tuple[str, list[dict]]:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    remote = git("config", "--get", "remote.origin.url")
    repository = unquote(re.split(r"[\\/]", remote.rstrip("/\\"))[-1]).removesuffix(".git")
    if document.get("repository") != repository:
        raise ReleaseError("deployment evidence belongs to a different repository")
    rows = document.get("deployments")
    if not isinstance(rows, list) or not rows:
        raise ReleaseError("deployment evidence must contain non-empty deployments")
    if any(not isinstance(row, dict) for row in rows):
        raise ReleaseError("each deployment must be an object")
    selected = [row for row in rows if target is None or row.get("target") == target]
    if not selected:
        raise ReleaseError("requested target is absent from deployment evidence")
    names = [row.get("target") for row in selected]
    if len(set(names)) != len(names):
        raise ReleaseError("evidence must contain exactly one latest successful deployment per target")
    for row in selected:
        required = ("target", "deploymentId", "releaseId", "buildId", "sourceSha",
                    "commit", "timestamp", "timestampField")
        if any(not row.get(key) for key in required) or row.get("status") != "succeeded":
            raise ReleaseError("incomplete or unsuccessful deployment evidence")
        if row["timestampField"] not in ("completedOn", "lastModifiedOn"):
            raise ReleaseError("deployment timestamp provenance is required")
        if not all(re.fullmatch(r"[0-9a-f]{40}", row[key]) for key in ("sourceSha", "commit")):
            raise ReleaseError("deployment evidence requires full source and mapped commit SHAs")
        commit(row["commit"])
    bases = {row["commit"] for row in selected}
    if len(bases) != 1:
        raise ReleaseError("production targets differ; select an explicit --target")
    return bases.pop(), selected


def new_branch(args: argparse.Namespace, kind: str, base: str, name: str) -> dict:
    scripts = Path(__file__).resolve().parent
    if args.shell == "pwsh":
        command = ["pwsh", "-NoProfile", "-File", str(scripts / "powershell/new-branch.ps1"),
                   "-Type", kind, "-Base", base, "-ShortName", name, "-Json", "-Yes"]
    else:
        command = [shutil.which("bash") or "bash", (scripts / "bash/new-branch.sh").as_posix(), "--type", kind,
                   "--base", base, "--short-name", name, "--json", "--yes"]
    return json.loads(run(*command).stdout)


def release_ref(name: str) -> str:
    branch_name(name)
    if not name.startswith("release/"):
        raise ReleaseError("release branch must start with release/")
    return commit(f"refs/heads/{name}")


def approved(args: argparse.Namespace) -> bool:
    if not args.yes and not args.dry_run:
        raise ReleaseError("confirmation required: inspect --dry-run, then pass --yes when authorized")
    return args.yes and not args.dry_run


def cut(args: argparse.Namespace) -> dict:
    tag_name(args.tag)
    source = commit(f"refs/tags/{args.tag}")
    if not ancestor(source, commit("refs/heads/main")):
        raise ReleaseError("standard-release tag is not on main")
    name = f"release/{args.tag}"
    branch_name(name)
    if exists(f"refs/heads/{name}") or exists(f"refs/remotes/origin/{name}"):
        raise ReleaseError("release branch already exists; never move it")
    if approved(args):
        new_branch(args, "release", source, args.tag)
    return {"branch": name, "commit": source, "tag": args.tag}


def bootstrap(args: argparse.Namespace) -> dict:
    source, rows = evidence(args.evidence, args.target)
    name = f"release/{args.tag}"
    tag_name(args.tag)
    branch_name(name)
    for ref in (f"refs/tags/{args.tag}", f"refs/heads/{name}", f"refs/remotes/origin/{name}"):
        if exists(ref):
            raise ReleaseError(f"ref already exists: {ref}; never overwrite a release baseline")
    if approved(args):
        new_branch(args, "release", source, args.tag)
        git("tag", "-a", args.tag, source, "-m",
            f"Deployed release baseline; release {rows[0]['releaseId']}, build {rows[0]['buildId']}")
    return {"branch": name, "tag": args.tag, "commit": source, "deployments": rows}


def hotfix_start(args: argparse.Namespace) -> dict:
    base, rows = evidence(args.evidence, args.target)
    tip = release_ref(args.release)
    if not ancestor(base, tip):
        raise ReleaseError("deployed commit is not on the selected release branch")
    if tip != base and not args.allow_release_ahead:
        raise ReleaseError("release branch is ahead of deployment; review it and confirm --allow-release-ahead")
    for path in args.scope:
        if (PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts
                or "\\" in path or path in ("", ".", "/")):
            raise ReleaseError("--scope must name explicit repository-relative files or directories")
    result = {"base": base, "release": args.release, "releaseTip": tip, "deployments": rows,
              "scope": args.scope, "ports": {"main": {"status": "open"}}}
    if approved(args):
        branch = new_branch(args, "hotfix", base, args.name)
        result["branch"] = branch["BRANCH_NAME"]
        record = Path(".devspark.work/hotfixes") / f"{result['branch']}.json"
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        result["record"] = record.as_posix()
    return result


def hotfix_check(args: argparse.Namespace) -> dict:
    record_path = Path(args.record)
    record = json.loads(record_path.read_text(encoding="utf-8"))
    base, rows = evidence(args.evidence, args.target)
    if base != record["base"]:
        raise ReleaseError("deployment changed since hotfix start; re-evaluate the base")
    release_tip = release_ref(record["release"])
    if release_tip != record["releaseTip"] and args.action != "hotfix-finish" and not args.allow_release_ahead:
        raise ReleaseError("release branch changed; review its commits and confirm --allow-release-ahead")
    head = commit("HEAD")
    if not ancestor(base, head):
        raise ReleaseError("hotfix does not descend from its deployed base")
    changes = git("diff", "--name-only", base, head).splitlines()
    record_relative = record_path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    outside = [path for path in changes if path != record_relative and not any(
        path == scope.rstrip("/") or path.startswith(scope.rstrip("/") + "/") for scope in record["scope"]
    )]
    if outside:
        raise ReleaseError("changes outside confirmed scope: " + ", ".join(outside))
    commits = git("rev-list", f"{base}..{head}").splitlines()
    main_tips = [commit("refs/heads/main")]
    if exists("refs/remotes/origin/main"):
        main_tips.append(commit("refs/remotes/origin/main"))
    if any(ancestor(sha, main) for sha in commits for main in main_tips):
        raise ReleaseError("hotfix contains undeployed commits from main")
    if not any(path != record_relative for path in changes):
        raise ReleaseError("hotfix has no code or documentation change beyond its record")
    if args.action == "hotfix-finish":
        merged = commit(args.source)
        if git("branch", "--show-current") != record["release"] or not ancestor(merged, head):
            raise ReleaseError("finish requires the release branch containing the verified merged PR commit")
        if head != merged and not args.allow_release_ahead:
            raise ReleaseError("release branch has commits after the merged fix; review and confirm --allow-release-ahead")
        if len(git("rev-list", "--parents", "-n", "1", merged).split()) != 2:
            raise ReleaseError("finish requires the PR's single non-merge squash commit")
        original = git("diff", "--binary", base, commit(record["branch"]))
        expected = run("git", "patch-id", "--stable", data=original + "\n").stdout.split()
        if not expected or patch_id(merged) != expected[0]:
            raise ReleaseError("merged PR patch differs from the hotfix; stop for human review")
        tag_name(args.tag)
        if exists(f"refs/tags/{args.tag}"):
            raise ReleaseError("tag already exists; never move a release tag")
        if approved(args):
            git("tag", "-a", args.tag, head, "-m", f"Hotfix for {record['release']}")
    result = {"base": base, "commit": head, "release": record["release"],
              "changedFiles": changes, "deployments": rows, "ports": record["ports"]}
    if args.action == "hotfix-finish":
        result["tag"] = args.tag
    return result


def patch_id(sha: str) -> str:
    patch = git("show", "--format=", "--binary", sha)
    output = run("git", "patch-id", "--stable", data=patch + "\n").stdout.split()
    if not output:
        raise ReleaseError("empty commits cannot be cherry-picked")
    return output[0]


def cherry_pick(args: argparse.Namespace) -> dict:
    source = commit(args.source)
    if len(git("rev-list", "--parents", "-n", "1", source).split()) != 2:
        raise ReleaseError("select one non-merge, non-root commit; resolve a merged PR to its squash SHA")
    target = commit(args.to)
    source_patch = patch_id(source)
    log = git("log", "--no-merges", "--format=commit %H", "-p", "--binary", target)
    applied = run("git", "patch-id", "--stable", data=log + "\n").stdout.splitlines()
    if ancestor(source, target) or any(row.split()[0] == source_patch for row in applied):
        return {"status": "already-applied", "source": source, "target": target}
    result = {"status": "planned", "source": source, "target": target, "to": args.to}
    if approved(args):
        branch = new_branch(args, "work", target, f"port-{source[:8]}")
        result["branch"] = branch["BRANCH_NAME"]
        picked = run("git", "cherry-pick", "-x", source, check=False)
        if picked.returncode:
            conflicts = git("diff", "--name-only", "--diff-filter=U").splitlines()
            git("cherry-pick", "--abort")
            raise ReleaseError(f"cherry-pick aborted; no conflict resolution attempted; files: {', '.join(conflicts)}")
        result["commit"] = commit("HEAD")
        if patch_id(result["commit"]) != source_patch:
            raise ReleaseError("picked patch differs from source; stop for human review before PR")
        result["status"] = "picked"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shell", choices=("bash", "pwsh"), default="bash")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("cut", "bootstrap", "hotfix-start", "hotfix-check", "hotfix-finish", "cherry-pick"):
        command = sub.add_parser(name)
        for flag in ("json", "yes", "dry-run"):
            command.add_argument(f"--{flag}", action="store_true", default=argparse.SUPPRESS)
        if name in ("cut", "bootstrap", "hotfix-finish"):
            command.add_argument("--tag", required=True)
        if name in ("bootstrap", "hotfix-start", "hotfix-check", "hotfix-finish"):
            command.add_argument("--evidence", required=True)
            command.add_argument("--target")
        if name.startswith("hotfix-"):
            command.add_argument("--allow-release-ahead", action="store_true")
        if name in ("hotfix-check", "hotfix-finish"):
            command.add_argument("--record", required=True)
        if name == "hotfix-finish":
            command.add_argument("--source", required=True)
        if name == "hotfix-start":
            command.add_argument("--release", required=True)
            command.add_argument("--name", required=True)
            command.add_argument("--scope", action="append", required=True)
        if name == "cherry-pick":
            command.add_argument("--source", required=True)
            command.add_argument("--to", required=True)
    args = parser.parse_args()
    try:
        root = Path(git("rev-parse", "--show-toplevel")).resolve()
        if Path.cwd().resolve() != root:
            raise ReleaseError("run from the repository root")
        clean()
        handlers = {"cut": cut, "bootstrap": bootstrap, "hotfix-start": hotfix_start,
                    "hotfix-check": hotfix_check, "hotfix-finish": hotfix_check, "cherry-pick": cherry_pick}
        result = handlers[args.action](args)
        result["dryRun"] = args.dry_run
        result["pushed"] = False
        print(json.dumps(result, indent=2))
        return 0
    except (ReleaseError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
        print(f"[release-branch] {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
