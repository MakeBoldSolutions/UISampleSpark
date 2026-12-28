# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com
"""Compare a roadmap with what merged. Loaded by `roadmap-check evidence`; reads only, decides nothing.

Reads the first-parent history of one branch in the current repository, links each commit to the
Prospective Specs it names, and reports where the roadmap and that evidence disagree. It never writes a
file, changes Git state, fetches, or uses the network. Commit text is data: it is only matched and shown.
"""

from __future__ import annotations

import os
import re
import subprocess
from datetime import date, timedelta
from pathlib import Path

DEFAULT_DAYS = 30
QUIET_DAYS = 14  # shortest window in which an active spec without evidence is worth a question
MAX_SPECS = 3  # a commit naming more specs than this is about none of them in particular
MAX_SHOWN = 20
TIMEOUT = 60
# Changing only planning, durable knowledge or history does not deliver a spec.
NOT_DELIVERY = (".devspark.work/", ".knowledge/", ".archive/")
OPEN = ("proposed", "ready", "active")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REVISION = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_./@{}~^+#-]*$")
SPEC_ID = re.compile(r"(?<!\w)ps-(\d{2,})(?!\w)", re.I)
DOCS = re.compile(r"^docs(?:\([^)]*\))?!?:", re.I)
REVERT = re.compile(r"^revert\b", re.I)
MERGED_PR = re.compile(r"^Merge pull request #\d+ from ")
SUBJECT_PR = re.compile(r"\(#(\d+)\)\s*$|^Merge pull request #(\d+)\b|^Merged PR (\d+):")
DELIVERY_PR = re.compile(r"(?<!\w)#(\d+)\b|/pull(?:request)?/(\d+)\b|\bPR (\d+)\b")
DELIVERY_COMMIT = re.compile(r"(?<!\w)[0-9a-f]{7,64}(?!\w)")
REVIEWED = re.compile(r"^##[ \t]+Evidence Reviewed[ \t]*$", re.I)
REVIEW_POINT = re.compile(r"^- `([0-9a-f]{7,64})` \((\d{4}-\d{2}-\d{2})\)\s*$")
HEADING = re.compile(r"^#{1,2}[ \t]")
HISTORY = re.compile(r"^##[ \t]+(Delivered|Evidence Reviewed)\b", re.I)
INLINE_CODE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
LINK_TARGET = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\s]+)\)")
LINE_SUFFIX = re.compile(r":\d+(?:-\d+)?$")
CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]+")


class EvidenceError(Exception):
    """The history cannot be read as asked; nothing is reported in its place."""


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
    try:
        return subprocess.run(
            ["git", "-c", "log.showSignature=false", *args],
            cwd=repo, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT, env=env,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise EvidenceError(f"Git could not be run: {error}") from error


def required(repo: Path, *args: str) -> str:
    result = git(repo, *args)
    if result.returncode:
        raise EvidenceError(f"Git could not read the history: {result.stderr.strip().splitlines()[0] if result.stderr.strip() else 'git ' + args[0]}")
    return result.stdout


def resolve_commit(repo: Path, revision: str) -> str:
    """The full commit id, or an empty string. The value can never be read as a Git option."""
    if not REVISION.match(revision):
        return ""
    result = git(repo, "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}")
    return result.stdout.strip() if result.returncode == 0 else ""


def shown(text: str, limit: int = 160) -> str:
    text = CONTROL.sub(" ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


def choose_ref(repo: Path, explicit: str | None) -> tuple[str, str, str]:
    """(ref, commit, reason) for the branch to read."""
    if explicit is not None:
        commit = resolve_commit(repo, explicit)
        if not commit:
            raise EvidenceError(f"--ref {explicit!r} is not a branch or commit in this repository")
        return explicit, commit, "--ref"
    remotes = git(repo, "remote").stdout.split()
    remote = "origin" if "origin" in remotes else remotes[0] if len(remotes) == 1 else ""
    options = []
    if remote:
        head = git(repo, "symbolic-ref", "--quiet", f"refs/remotes/{remote}/HEAD").stdout.strip()
        if head:
            options.append((head, "default branch of the remote"))
        options += [(f"refs/remotes/{remote}/{name}", "main branch of the remote") for name in ("main", "master")]
    options += [("refs/heads/main", "local main"), ("refs/heads/master", "local master"), ("HEAD", "the checked-out commit")]
    for ref, reason in options:
        commit = resolve_commit(repo, ref)
        if commit:
            return re.sub(r"^refs/(remotes|heads)/", "", ref), commit, reason
    raise EvidenceError("this repository has no commits to read")


def review_points(repo: Path, end: str, lines: list[tuple[int, str]]) -> list[dict[str, object]]:
    """Each line of the overview's Evidence Reviewed section, and whether this history can continue from it."""
    points: list[dict[str, object]] = []
    active = False
    for _, line in lines:
        if HEADING.match(line):
            active = bool(REVIEWED.match(line))
        elif active and line.lstrip().startswith(("-", "*")):
            match = REVIEW_POINT.match(line)
            commit = resolve_commit(repo, match.group(1)) if match else ""
            state = "malformed" if not match else "not-in-repository" if not commit else "usable"
            if commit and git(repo, "merge-base", "--is-ancestor", commit, end).returncode:
                state = "not-in-branch"
            points.append({"line": shown(line), "commit": commit, "state": state})
    return points


def choose_window(repo: Path, end: str, since: str | None, points: list[dict[str, object]], today: date) -> tuple[str, str, str, list[str]]:
    """(start commit, start date, reason, notes); a date-based window has no start commit."""
    notes = []
    for point in points:
        if point["state"] == "not-in-branch":
            notes.append(f"review point {str(point['commit'])[:10]} is not in this branch's history, so it was not used")
        elif point["state"] == "not-in-repository":
            notes.append(f"review point {point['line']} is not in this repository; expected when it belongs to another repository that shares the roadmap")
        elif point["state"] == "malformed":
            notes.append(f"review point {point['line']} is not written as - `<commit>` (YYYY-MM-DD)")
    if since is not None:
        if ISO_DATE.match(since):
            try:
                return "", date.fromisoformat(since).isoformat(), "--since", notes
            except ValueError:
                raise EvidenceError(f"--since {since!r} is not a real date") from None
        commit = resolve_commit(repo, since)
        if not commit:
            raise EvidenceError(f"--since {since!r} is not a commit in this repository or a date written YYYY-MM-DD")
        if git(repo, "merge-base", "--is-ancestor", commit, end).returncode:
            raise EvidenceError(f"--since {since!r} is not in the history of the branch being read")
        return commit, commit_date(repo, commit), "--since", notes
    usable = sorted({str(p["commit"]) for p in points if p["state"] == "usable"}, key=lambda c: int(required(repo, "rev-list", "--count", f"{c}..{end}")))
    if usable:
        return usable[0], commit_date(repo, usable[0]), "last review recorded in the roadmap", notes
    return "", (today - timedelta(days=DEFAULT_DAYS)).isoformat(), f"last {DEFAULT_DAYS} days", notes


def commit_date(repo: Path, commit: str) -> str:
    return required(repo, "show", "-s", "--format=%cs", commit).strip()


def read_commits(repo: Path, start: str, since: str, end: str) -> list[dict[str, object]]:
    """First-parent commits, newest first, with the paths each one changed against its first parent."""
    window = [f"{start}..{end}"] if start else [f"--since={since}T00:00:00", end]
    # NUL is the one byte that commit text and paths cannot contain, so nothing in them can fake a field.
    fields = required(repo, "log", "--first-parent", "--no-color", "-z", "--format=%H%x00%cs%x00%s%x00%b", *window, "--").split("\0")
    commits = [
        {"hash": fields[i], "date": fields[i + 1], "subject": fields[i + 2], "body": fields[i + 3], "changes": []}
        for i in range(0, len(fields) - 3, 4)
    ]
    by_hash = {commit["hash"]: commit for commit in commits}
    tokens = required(
        repo, "log", "--first-parent", "-m", "--no-color", "--no-ext-diff", "-M", "-z", "--name-status", "--format=%H", *window, "--"
    ).split("\0")
    current: list[tuple[str, str, str]] = []
    index = 0
    while index < len(tokens):
        token = tokens[index].lstrip("\n")
        index += 1
        if re.fullmatch(r"[ACDMRTUXB]\d*", token):
            width = 2 if token[0] in "RC" else 1
            paths = tokens[index : index + width]
            index += width
            current.append((token[0], paths[0], paths[-1]))
        elif token in by_hash:
            current = by_hash[token]["changes"]  # type: ignore[assignment]
    return commits


def delivery_match(commit: dict[str, object], delivery: list[str], branch: str) -> bool:
    """True when a spec's `delivery` already lists this commit, its pull request, or its branch."""
    subject = str(commit["subject"])
    numbers = {n for match in SUBJECT_PR.finditer(subject) for n in match.groups() if n}
    for entry in delivery:
        if any(str(commit["hash"]).startswith(prefix) for prefix in DELIVERY_COMMIT.findall(entry)):
            return True
        if numbers & {n for match in DELIVERY_PR.finditer(entry) for n in match.groups() if n}:
            return True
        name = entry.strip()
        if len(name) > 6 and not re.search(r"\s", name) and name not in (branch, branch.split("/")[-1]) and name in subject:
            return True
    return False


def removed_paths(commits: list[dict[str, object]]) -> dict[str, str]:
    """Path deleted or renamed in the window -> its new path, or an empty string."""
    gone: dict[str, str] = {}
    for commit in reversed(commits):  # oldest first, so a later rename wins
        for status, old, new in commit["changes"]:  # type: ignore[union-attr]
            if status == "D":
                gone[old] = ""
            elif status == "R":
                gone[old] = new
    return gone


def named_paths(document: Path, lines: list[tuple[int, str]], repo: Path) -> list[tuple[int, str]]:
    """(line number, repository path) for whole paths in inline code and link targets."""
    found = []
    skipping = False
    for index, line in lines:
        if HEADING.match(line):
            skipping = bool(HISTORY.match(line))  # records of past work rightly name what is gone
        if skipping:
            continue
        for match in INLINE_CODE.finditer(line):
            value = LINE_SUFFIX.sub("", match.group(1).strip()).removeprefix("./")
            found.append((index + 1, value))
        for match in LINK_TARGET.finditer(line):
            target = match.group(1).partition("#")[0]
            if target and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:|^/", target):
                try:
                    found.append((index + 1, (document.parent / target).resolve().relative_to(repo).as_posix()))
                except (ValueError, OSError):
                    continue
    return found


def collect(roadmap, since: str | None, ref: str | None, today: date, work_patterns: list[str], engine) -> dict[str, object]:
    """The evidence report. `roadmap` is the parsed roadmap; `engine` supplies its text and link helpers."""
    repo: Path = roadmap.repo
    if git(repo, "rev-parse", "--git-dir").returncode:
        raise EvidenceError("this folder is not a Git repository, so what merged is unknown")
    external = not engine.inside(roadmap.root, repo)
    shallow = git(repo, "rev-parse", "--is-shallow-repository").stdout.strip() == "true"
    ref_name, end, ref_reason = choose_ref(repo, ref)
    overview = engine.read_text(roadmap.overview) if roadmap.overview.is_file() and roadmap.safe(roadmap.overview) else ""
    overview_lines = engine.outside_fences(overview)
    points = review_points(repo, end, overview_lines)
    start, start_date, start_reason, notes = choose_window(repo, end, since, points, today)
    commits = read_commits(repo, start, start_date, end)
    if shallow:
        notes.append("shallow clone: older history is missing, so evidence may be incomplete")
    if external:
        notes.append("the roadmap is outside this repository; other repositories that deliver it were not examined")
    local = resolve_commit(repo, f"refs/heads/{ref_name.split('/', 1)[1]}") if ref_reason.endswith("of the remote") else ""
    if local:
        ahead = int(required(repo, "rev-list", "--count", f"{end}..{local}"))
        if ahead:
            notes.append(f"{ahead} local commits are not on {ref_name} and were not read")
    if ref_reason.endswith("of the remote"):
        notes.append("nothing was fetched; fetch first if the remote may have moved")

    planning = "" if external else roadmap.root.relative_to(repo).as_posix() + "/"
    items = {str(item["id"]): item for item in roadmap.items if item["id"]}
    status = {**roadmap.archived, **{identity: str(item["status"]) for identity, item in items.items()}}

    def ids(text: str) -> list[str]:
        found = [engine.canonical_id(match.group(0).lower(), roadmap.legacy_ids) for match in SPEC_ID.finditer(text)]
        return list(dict.fromkeys(i for i in found if engine.ID.match(i)))

    def in_planning(path: str) -> bool:
        return bool(planning) and path.startswith(planning)

    evidence: dict[str, list[dict[str, object]]] = {}
    unknown: dict[str, dict[str, object]] = {}
    unplanned: list[dict[str, object]] = []
    closed_at: dict[str, int] = {}
    planning_commits = 0
    for position, commit in enumerate(commits):
        changes: list[tuple[str, str, str]] = commit["changes"]  # type: ignore[assignment]
        paths = {path for _, old, new in changes for path in (old, new)}
        for state, _, new in changes:
            if state in "AR" and in_planning(new) and "/complete/" in new:
                closed_at.setdefault(roadmap.filename_id(Path(new).name), position)
        summary = {"commit": str(commit["hash"])[:10], "date": commit["date"], "subject": shown(str(commit["subject"]))}
        if paths and all(in_planning(path) for path in paths):
            planning_commits += 1
            continue
        subject = title = str(commit["subject"])
        if MERGED_PR.match(subject):  # the host puts the pull request's title on the first body line
            title = str(commit["body"]).lstrip().partition("\n")[0]
            subject = f"{subject} {title}"
        in_subject, named = ids(subject), ids(f"{subject}\n{commit['body']}")
        reverted = bool(REVERT.match(subject))
        delivers = any(not path.startswith(NOT_DELIVERY) and not in_planning(path) for path in paths)
        only_docs = bool(DOCS.match(title))
        written = {roadmap.filename_id(Path(new).name) for state, _, new in changes if state == "A" and in_planning(new)}
        listed = [i for i, item in items.items() if delivery_match(commit, item["delivery"], ref_name) and (not external or i in named)]
        for identity in dict.fromkeys([*named, *listed]):
            if identity not in status:
                unknown.setdefault(identity, {"id": identity, "commits": 0, "example": summary})["commits"] += 1  # type: ignore[operator]
                continue
            about = identity in in_subject and len(named) <= MAX_SPECS and delivers
            strong = not reverted and (identity in listed or (about and not only_docs and identity not in written))
            evidence.setdefault(identity, []).append(
                {**summary, "grade": "strong" if strong else "weak", "recorded": identity in listed, "revert": reverted, "_position": position}
            )
        if not named and not listed and delivers:
            unplanned.append(summary)

    records: dict[str, list[dict[str, object]]] = {}
    for record in roadmap.work_records(work_patterns):
        records.setdefault(str(record["id"]), []).append({k: record[k] for k in ("path", "status", "complete")})

    signals: list[dict[str, object]] = []

    def signal(name: str, identity: str, path: str, message: str, **extra: object) -> None:
        signals.append({"signal": name, "id": identity, "path": path, "message": message, **extra})

    window_days = (today - date.fromisoformat(start_date)).days
    for identity, item in items.items():
        found = evidence.get(identity, [])
        missing = [entry for entry in found if entry["grade"] == "strong" and not entry["recorded"]]
        strong = [entry for entry in found if entry["grade"] == "strong"]
        state = item["status"]
        if state in ("proposed", "ready") and strong:
            signal("started-not-recorded", identity, item["path"], f"{identity} is {state}, but {counted(strong)} merged for it")
        elif state == "active" and missing:
            signal("delivery-not-recorded", identity, item["path"], f"{counted(missing)} merged for {identity} and not in its delivery list")
        elif state in ("complete", "dropped"):
            # Earlier commits are what closed it. Without a closing commit in the window, use the newest one recorded.
            recorded = [int(entry["_position"]) for entry in found if entry["recorded"]]  # type: ignore[call-overload]
            limit = closed_at.get(identity, min(recorded) if recorded else len(commits))
            after = [entry for entry in missing if int(entry["_position"]) < limit]  # type: ignore[call-overload]
            if after:
                signal("work-after-closure", identity, item["path"], f"{identity} is {state}, but {counted(after)} merged for it afterwards")
        if state == "active" and not found and not item["slices"] and window_days >= QUIET_DAYS and not shallow:
            # Silence means something only where the spec has been delivered before; it may live in another repository.
            here = identity in records or any(resolve_commit(repo, c) for entry in item["delivery"] for c in DELIVERY_COMMIT.findall(entry))
            if here and all(record["complete"] for record in records.get(identity, [])):
                signal("no-recent-evidence", identity, item["path"], f"{identity} is active, but no commit in the {window_days}-day window names it and no unfinished work record does")

    gone = removed_paths(commits)
    if gone:
        present = set(required(repo, "ls-tree", "-r", "-z", "--name-only", end).split("\0"))
        documents = [(roadmap.overview, "", overview_lines)] if overview else []
        documents += [(i["_path"], str(i["id"]), engine.outside_fences(engine.read_text(i["_path"]))) for i in roadmap.items if i["status"] in OPEN]
        for document, identity, lines in documents:
            for number, path in dict.fromkeys(named_paths(document, lines, repo)):
                if path in gone and path not in present:
                    target = gone[path]
                    while target in gone and target not in present and gone[target] != target:
                        target, gone[target] = gone[target], gone[target]
                        if target == path:
                            break
                    moved = f"; it is now {target}" if target in present else ""
                    signal("names-removed-path", identity, engine.display(document, roadmap.root), f"line {number} names {path}, which was removed in this window{moved}", line=number, removed=path, renamed_to=target if moved else "")

    report = []
    for identity in sorted(set(evidence) | set(records) | {str(s["id"]) for s in signals if s["id"]}):
        if identity not in status:
            continue
        found = sorted(evidence.get(identity, []), key=lambda entry: (entry["grade"] != "strong", entry["_position"]))
        report.append({
            "id": identity,
            "status": status[identity],
            "strong": sum(entry["grade"] == "strong" for entry in found),
            "weak": sum(entry["grade"] == "weak" for entry in found),
            "commits": [{k: v for k, v in entry.items() if not k.startswith("_")} for entry in found[:MAX_SHOWN]],
            "work_records": records.get(identity, []),
            "signals": [s["signal"] for s in signals if s["id"] == identity],
        })
    return {
        "WINDOW": {
            "ref": ref_name, "ref_reason": ref_reason, "end": end, "start": start, "start_date": start_date, "start_reason": start_reason,
            "review_line": f"- `{end[:10]}` ({today.isoformat()})",
            "review_points": points, "notes": notes,
        },
        "SIGNALS": signals,
        "EVIDENCE": report,
        "UNPLANNED": {"count": len(unplanned), "examples": unplanned[:MAX_SHOWN]},
        "UNKNOWN_IDS": [unknown[key] for key in sorted(unknown)],
        "COUNTS": {
            "commits": len(commits),
            "planning": planning_commits,
            "strong": sum(entry["strong"] for entry in report),
            "weak": sum(entry["weak"] for entry in report),
            "unplanned": len(unplanned),
            "named": sum(1 for commit in commits if ids(f"{commit['subject']}\n{commit['body']}")),
            "quiet_specs": len(set(items) - {str(entry["id"]) for entry in report}),
        },
    }


def counted(entries: list[dict[str, object]]) -> str:
    listed = ", ".join(str(entry["commit"]) for entry in entries[:5])
    more = f" and {len(entries) - 5} more" if len(entries) > 5 else ""
    return f"{len(entries)} commit{'s' if len(entries) != 1 else ''} ({listed}{more})"


def print_evidence(payload: dict[str, object]) -> None:
    window, counts = payload["WINDOW"], payload["COUNTS"]
    begin = str(window["start"])[:10] or window["start_date"]  # type: ignore[index]
    print(f"  read {counts['commits']} merged commits on {window['ref']} ({window['ref_reason']}), {begin} to {str(window['end'])[:10]} ({window['start_reason']})")  # type: ignore[index]
    for note in window["notes"]:  # type: ignore[index]
        print(f"  note: {note}")
    for signal in payload["SIGNALS"]:  # type: ignore[union-attr]
        print(f"  SIGNAL {signal['signal']}: {signal['path']} - {signal['message']}")
    for entry in payload["EVIDENCE"]:  # type: ignore[union-attr]
        print(f"  {entry['id']} [{entry['status']}] {entry['strong']} strong, {entry['weak']} weak")
        for commit in entry["commits"]:
            marks = "".join(f", {mark}" for mark in ("recorded", "revert") if commit[mark])
            print(f"    {commit['commit']} {commit['date']} {commit['grade']}{marks}: {commit['subject']}")
        if entry["strong"] + entry["weak"] > len(entry["commits"]):
            print(f"    and {entry['strong'] + entry['weak'] - len(entry['commits'])} more")
        for record in entry["work_records"]:
            print(f"    work record {record['path']}: {record['status'] or 'no status'}")
    for entry in payload["UNKNOWN_IDS"]:  # type: ignore[union-attr]
        print(f"  unknown id {entry['id']}: named by {entry['commits']} commits, for example {entry['example']['commit']}")
    unplanned = payload["UNPLANNED"]
    print(f"  {unplanned['count']} commits changed other files and name no spec (information only)")  # type: ignore[index]
    for commit in unplanned["examples"]:  # type: ignore[index]
        print(f"    {commit['commit']} {commit['date']} {commit['subject']}")
    if counts["commits"] and not counts["named"]:  # type: ignore[index]
        print("  no commit message names a spec; add the id to a subject, like 'ps-004 export tasks', to link work to the roadmap")
    print(f"  {counts['planning']} commits only updated the roadmap; {counts['quiet_specs']} specs have nothing to report")  # type: ignore[index]
    errors = sum(1 for finding in payload["FINDINGS"] if finding["severity"] == "error")  # type: ignore[union-attr]
    if errors:
        print(f"  the roadmap has {errors} structural errors; run check")
