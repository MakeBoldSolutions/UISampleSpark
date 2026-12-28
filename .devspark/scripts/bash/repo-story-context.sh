#!/usr/bin/env bash
# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com
# Build repository history context for /devspark.repo-story
# Usage:
#   repo-story-context.sh [--output <path>] [--months <n>] [--scope <full|velocity|quality|business|team>] [--compare-baseline YYYY-MM] [--stdout]

set -euo pipefail

# Multi-app support
source "$(dirname "${BASH_SOURCE[0]}")/common.sh" 2>/dev/null || true
parse_app_context "$@" 2>/dev/null || true
if [[ -n "${DEVSPARK_APP_ID:-}" || "${DEVSPARK_REPO_SCOPE:-false}" == "true" ]]; then
    resolve_app_scope 2>/dev/null || true
    print_scope_summary >&2
fi

OUTPUT_PATH=".knowledge/guides/repo-story/history.json"
PRINT_STDOUT=false
MONTHS=12
SCOPE="full"
COMPARE_BASELINE=""

while [[ $# -gt 0 ]]; do
  case "$1" in
	--output=*|--months=*|--scope=*|--compare-baseline=*)
	  flag_name="${1%%=*}"
	  flag_value="${1#*=}"
	  shift
	  set -- "$flag_name" "$flag_value" "$@"
	  ;;
	--output)
	  OUTPUT_PATH="$2"
	  shift 2
	  ;;
	--months)
	  MONTHS="$2"
	  shift 2
	  ;;
	--scope)
	  SCOPE="$2"
	  shift 2
	  ;;
	--compare-baseline)
	  COMPARE_BASELINE="$2"
	  shift 2
	  ;;
	--stdout)
	  PRINT_STDOUT=true
	  shift
	  ;;
	--help|-h)
	  cat <<'EOF'
Usage: repo-story-context.sh [--output <path>] [--months <n>] [--scope <full|velocity|quality|business|team>] [--compare-baseline YYYY-MM] [--stdout]

Generates a history.json file with full-repository historical context:
- commit timeline
- contributor trends
- tag milestones
- README evolution
- file change hotspots
- commit-audit metrics (velocity, quality, governance)

Options:
	--output <path>           Output JSON path (default: .knowledge/guides/repo-story/history.json)
	--months <n>              Audit window in months from now (default: 12)
	--scope <name>            full | velocity | quality | business | team
	--compare-baseline YYYY-MM Optional baseline month override
	--stdout                  Also print generated JSON to stdout (status goes to stderr)

Values may also be given as --name=value.
EOF
	  exit 0
	  ;;
	*)
	  echo "Unknown option: $1" >&2
	  exit 1
	  ;;
  esac
done

if [[ ! "$MONTHS" =~ ^[0-9]+$ ]] || [[ "$MONTHS" -lt 1 ]]; then
	echo "ERROR: --months must be a positive integer." >&2
	exit 1
fi

case "$SCOPE" in
  full|velocity|quality|business|team) ;;
  *)
	echo "ERROR: --scope must be one of: full, velocity, quality, business, team." >&2
	exit 1
	;;
esac

if ! git rev-parse --show-toplevel >/dev/null 2>&1; then
  echo "ERROR: Not inside a git repository." >&2
  exit 1
fi

REPO_ROOT=$(git rev-parse --show-toplevel)
cd "$REPO_ROOT"

PYTHON_CMD=""
if command -v python3 >/dev/null 2>&1; then
  PYTHON_CMD="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_CMD="python"
else
  echo "ERROR: python3/python is required to generate JSON output." >&2
  exit 1
fi

"$PYTHON_CMD" - "$REPO_ROOT" "$OUTPUT_PATH" "$MONTHS" "$SCOPE" "$COMPARE_BASELINE" <<'PY'
# Fields and rules match repo-story-context.ps1; change both together. Contributors appear only
# as roles: names and emails never reach the output.
import calendar
import collections
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

repo_root = pathlib.Path(sys.argv[1])
output_path = pathlib.Path(sys.argv[2])
months = int(sys.argv[3])
scope = sys.argv[4]


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo_root, check=True, encoding="utf-8", errors="replace",
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
    ).stdout.strip()


def git_safe(*args: str) -> str:
    """Git output, or "" when the command fails (an unset config key, a missing ref)."""
    try:
        return git(*args)
    except subprocess.CalledProcessError:
        return ""


def lines(text: str) -> list[str]:
    return [line for line in text.split("\n") if line.strip()]


def ranked(counter: collections.Counter) -> list[tuple[str, int]]:
    return sorted(counter.items(), key=lambda item: (-item[1], item[0]))


now = dt.datetime.now()
month_index = now.year * 12 + now.month - 1 - months
year, month = divmod(month_index, 12)
start = now.replace(year=year, month=month + 1, day=min(now.day, calendar.monthrange(year, month + 1)[1]))
since_date = start.strftime("%Y-%m-%d")
window = ("--all", f"--since={since_date}")

default_branch = re.sub(r"^refs/remotes/origin/", "", git_safe("symbolic-ref", "refs/remotes/origin/HEAD"))
if not default_branch:
    default_branch = next(
        (name for name in ("main", "master") if git_safe("show-ref", "--verify", f"refs/heads/{name}")),
        None,
    ) or git("rev-parse", "--abbrev-ref", "HEAD")


def letter_label(index: int) -> str:
    label = ""
    index += 1
    while index > 0:
        index, rem = divmod(index - 1, 26)
        label = chr(ord("A") + rem) + label
    return label


commits_by_email: collections.Counter = collections.Counter()
commits_by_month: collections.Counter = collections.Counter()
commits_by_year: collections.Counter = collections.Counter()
author_months: list[tuple[str, str]] = []
for line in lines(git_safe("log", *window, "--date=format:%Y-%m", "--format=%ad%x09%ae")):
    commit_month, _, email = line.partition("\t")
    email = email.strip().lower()
    commits_by_month[commit_month] += 1
    commits_by_year[commit_month[:4]] += 1
    if email:
        commits_by_email[email] += 1
        author_months.append((commit_month, email))

role_by_email = {}
role_assignments = []
for index, (email, count) in enumerate(ranked(commits_by_email)):
    role = "Lead Architect" if index == 0 else f"Developer {letter_label(index - 1)}"
    role_by_email[email] = role
    role_assignments.append({"role": role, "commits": count})


def role_id(email: str) -> str:
    return role_by_email.get(email.strip().lower(), "External Contributor")


monthly_by_role: dict[str, dict[str, int]] = {}
for commit_month, email in author_months:
    roles = monthly_by_role.setdefault(commit_month, {})
    roles[role_id(email)] = roles.get(role_id(email), 0) + 1

COMMIT_FORMAT = "%H%x09%ad%x09%ae%x09%s"


def commit_rows(text: str) -> list[dict[str, str]]:
    rows = []
    for line in lines(text):
        parts = line.split("\t", 3)
        if len(parts) == 4:
            rows.append({"sha": parts[0], "date": parts[1], "role": role_id(parts[2]), "subject": parts[3]})
    return rows


def commit_meta(sha: str) -> dict[str, str]:
    parts = (git("show", "-s", "--date=iso-strict", f"--format={COMMIT_FORMAT}", sha) + "\t\t\t").split("\t", 3)
    return {"sha": parts[0], "date": parts[1], "role": role_id(parts[2]), "subject": parts[3].rstrip("\t")}


first_commit = commit_meta(lines(git("rev-list", "--max-parents=0", "HEAD"))[-1].strip())
latest_commit = commit_meta(git("rev-parse", "HEAD"))
span_days = None
try:
    first_date, latest_date = (
        dt.datetime.fromisoformat(item["date"].replace("Z", "+00:00")) for item in (first_commit, latest_commit)
    )
    span_days = max(0, (latest_date - first_date).days)
except ValueError:
    pass

readme_commits = []
if (repo_root / "README.md").exists():
    readme_commits = commit_rows(
        git_safe("log", *window, "--follow", "--date=iso-strict", f"--pretty=format:{COMMIT_FORMAT}", "--", "README.md")
    )

changed_paths = [line.strip() for line in lines(git_safe("log", *window, "--name-only", "--pretty=format:"))]


def extension(path: str) -> str:
    suffix = path.rsplit("/", 1)[-1].rpartition(".")
    return suffix[2].lower() if suffix[1] and suffix[2] else "(no-ext)"


tags = []
for line in lines(git_safe("for-each-ref", "refs/tags", "--sort=creatordate",
                           "--format=%(refname:short)%09%(creatordate:iso-strict)%09%(objectname:short)")):
    parts = line.split("\t", 2)
    if len(parts) == 3:
        tags.append({"tag": parts[0], "date": parts[1], "sha": parts[2]})

SUBJECT_TYPES = (
    ("features", r"feat|feature|^add\s|introduce"),
    ("fixes", r"fix|bug|hotfix|patch"),
    ("docs", r"doc|readme|guide|wiki"),
    ("refactor", r"refactor|restructure|cleanup"),
    ("tests", r"test|spec|coverage"),
    ("ci_build", r"ci|build|workflow|pipeline"),
    ("chore", r"chore|deps|bump|upgrade"),
)
subjects = [line.lower() for line in lines(git_safe("log", *window, "--pretty=format:%s"))]
subject_types = {name: 0 for name, _ in SUBJECT_TYPES} | {"other": 0}
for subject in subjects:
    subject_types[next((name for name, pattern in SUBJECT_TYPES if re.search(pattern, subject)), "other")] += 1


def count_subjects(pattern: str) -> int:
    return sum(1 for subject in subjects if re.search(pattern, subject))


merges = []
for line in lines(git_safe("log", *window, "--merges", "--format=%H%x09%s"))[:40]:
    sha, _, subject = line.partition("\t")
    stats = [row.split("\t") for row in lines(git_safe("show", "--numstat", "--format=", sha))]
    stats = [row for row in stats if len(row) >= 3]
    additions = sum(int(row[0]) for row in stats if row[0].isdigit())
    deletions = sum(int(row[1]) for row in stats if row[1].isdigit())
    merges.append({
        "sha": sha, "subject": subject, "files_changed": len(stats),
        "additions": additions, "deletions": deletions, "total_lines": additions + deletions,
    })
merges.sort(key=lambda item: -item["total_lines"])

tracked = [path.lower() for path in git_safe("ls-files", "-z").split("\0") if path]


def has_language(suffix: str) -> bool:
    return any(path.endswith(suffix) for path in tracked)


constitution_path = next(
    (repo_root / name for name in (".knowledge/governance/constitution.md", ".specify/memory/constitution.md")
     if (repo_root / name).exists()),
    None,
)
constitution = constitution_path.read_text(encoding="utf-8", errors="replace") if constitution_path else ""
version = re.search(r"\*\*Version\*\*:\s*([^\s|]+)", constitution)

total_in_window = int(git("rev-list", "--count", *window))
history = {
    "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    "audit_parameters": {
        "months": months,
        "scope": scope,
        "compare_baseline": sys.argv[5] or start.strftime("%Y-%m"),
        "since_date": since_date,
        "start_month": start.strftime("%Y-%m"),
        "end_month": now.strftime("%Y-%m"),
    },
    "repo": {
        "name": repo_root.name,
        "root": repo_root.as_posix(),
        "remote_origin": git_safe("config", "--get", "remote.origin.url"),
        "default_branch": default_branch,
    },
    "summary": {
        "total_commits": int(git("rev-list", "--count", "--all")),
        "total_commits_in_window": total_in_window,
        "total_contributors": len(role_assignments),
        "total_tags": len(tags),
        "history_span_days": span_days,
    },
    "timeline": {
        "first_commit": first_commit,
        "latest_commit": latest_commit,
        "commits_by_year": dict(sorted(commits_by_year.items())),
        "commits_by_month": dict(sorted(commits_by_month.items())),
    },
    "contributors": {
        "top": role_assignments[:25],
        "all_count": len(role_assignments),
        "monthly_by_role": dict(sorted(monthly_by_role.items())),
    },
    "contributor_census": {"role_assignments": role_assignments},
    "volume_metrics": {
        "total_commits": total_in_window,
        "monthly_commit_distribution": dict(sorted(commits_by_month.items())),
        "merged_pr_count": count_subjects(r"merged pr|merge pull request"),
        "file_types_top": [
            {"extension": name, "touched_files": count}
            for name, count in ranked(collections.Counter(map(extension, changed_paths)))[:20]
        ],
        "largest_merges": merges[:10],
    },
    "commit_message_metrics": {
        "conventional_commit_count": count_subjects(
            r"^(feat|fix|refactor|perf|test|docs|chore|ci|build)(\([^)]*\))?:\s.+$"
        ),
        "informal_commit_count": count_subjects(
            r"^(bug fix|fix|testing|cleanup|checkpoint|update|wip|temp|minor|misc)$"
        ),
        "spec_reference_commit_count": count_subjects(r"(spec|feature)\s+[0-9]|docs/specs/[0-9]"),
    },
    "test_metrics": {
        "test_file_count": sum(1 for path in tracked if re.search(r"(^|/)test|\.(test|spec)\.", path)),
        "test_related_commit_count": count_subjects(r"test|spec|coverage"),
    },
    "governance_maturity": {
        "constitution_path": constitution_path.relative_to(repo_root).as_posix() if constitution_path else "",
        "constitution_exists": constitution_path is not None,
        "constitution_version": version.group(1) if version else "",
        "constitution_amendment_count": len(
            re.findall(r"(?im)^##\s+amendment\b|CAP-\d{4}-\d{3}", constitution)
        ),
    },
    "milestones": {
        "tags": tags,
        "readme_evolution": {"total_readme_commits": len(readme_commits), "commits": readme_commits[:200]},
    },
    "change_patterns": {
        "subject_type_estimates": subject_types,
        "hotspots": [
            {"path": path, "changes": count} for path, count in ranked(collections.Counter(changed_paths))[:50]
        ],
    },
    "technical_signals": {
        "language_presence": {
            "python": has_language(".py"),
            "javascript": has_language(".js"),
            "typescript": has_language(".ts"),
            "powershell": has_language(".ps1"),
            "shell": has_language(".sh"),
            "markdown": has_language(".md"),
        },
        "has_pyproject_toml": (repo_root / "pyproject.toml").exists(),
        "has_package_json": (repo_root / "package.json").exists(),
        "has_dockerfile": any(path.rsplit("/", 1)[-1].startswith("dockerfile") for path in tracked),
        "has_github_actions": (repo_root / ".github" / "workflows").exists(),
    },
    "recent": {
        "commits": commit_rows(
            git_safe("log", *window, "-n", "40", "--date=iso-strict", f"--pretty=format:{COMMIT_FORMAT}")
        ),
    },
}

output_path = repo_root / output_path
output_path.parent.mkdir(parents=True, exist_ok=True)
output_path.write_text(json.dumps(history, indent=2), encoding="utf-8")
PY

if [[ "$PRINT_STDOUT" == true ]]; then
  cat "$OUTPUT_PATH"
  # Keep stdout parseable as JSON.
  echo "history.json written to: $OUTPUT_PATH" >&2
else
  echo "history.json written to: $OUTPUT_PATH"
fi
