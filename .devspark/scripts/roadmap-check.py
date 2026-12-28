#!/usr/bin/env python3
# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com
"""Structural consistency for an optional DevSpark roadmap.

Commands:
  check          Read-only. Resolve the roadmap root, list Prospective Specs, report findings.
  repair         Plan deterministic mechanical repairs (item placement, broken local links).
                 Writes nothing unless --apply is given, and never writes outside the roadmap root.
  locate <id>    Read-only. Report one Prospective Spec and the status of its dependencies.
  audit          Read-only. Compare Prospective Spec status with the work records that deliver it
                 (--work-root, repeatable; a directory of <branch>/work.md records or a glob). Reports
                 a spec whose closing work is Complete but whose status is still open, a Complete
                 record whose leftovers are not all done, left for a later slice of the same spec, moved to
                 another existing spec, tracked elsewhere, or dropped with a reason, a closed spec with a
                 later slice nobody settled, an umbrella whose slices are all resolved, and an active spec
                 whose scanned records are all Complete although none closes it.
  evidence       Read-only. List what merged on the default branch since the last recorded review (or
                 --since) for each spec, and signal where the roadmap disagrees. Signals are prompts for
                 a review: they never change the exit code. The code is in roadmap_evidence.py.

A Prospective Spec closes when its development work merges. Deployment, activation, approval and
monitoring never keep it open. An optional follow-ups.md in the roadmap root can hold that work as
`## fu-NNN: <title>` entries, each with an owner and a review date; `check` reports the overdue ones.

The roadmap root is --root, else `roadmap.root` in .devspark.work/devspark.json, else
.devspark.work/roadmap/. A missing roadmap is a normal state, never an error. Nothing here reads
the network, changes Git state, advances a status, or touches application files.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

DEFAULT_ROOT = ".devspark.work/roadmap"
STATUSES = ("proposed", "ready", "active", "complete", "dropped")  # ready remains valid for existing roadmaps
RESOLVED = {"complete", "dropped"}
FIELDS = {"id", "title", "status", "order", "depends_on", "blockers", "delivery", "slices"}
REQUIRED = ("id", "title", "status")
ID = re.compile(r"^ps-(\d{3,})$")
FILENAME = re.compile(r"^(ps-\d{3,})(?:-[a-z0-9][a-z0-9-]*)?\.md$")
LEGACY_ID = re.compile(r"^ps-(\d{2,})$", re.I)
LEGACY_FILENAME = re.compile(r"^(ps-\d{2,})(?:-[a-z0-9][a-z0-9-]*)?\.md$", re.I)
FRONTMATTER = re.compile(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
LINK = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\s]+)\)")
DELIVERED = re.compile(r"^- \[[^\]\n]*\]\(([^)\s]+)\) — (complete|dropped|unknown); archived(?: with release [^\r\n]+)?[ \t]*\r?$", re.M)
COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
DEFAULT_WORK = ".devspark.work/specs"
WORK_STATUS = re.compile(r"^\*\*Status\*\*:\s*(.+?)\s*$", re.M | re.I)
WORK_SOURCE = re.compile(r"^\*\*Source\*\*:.*?\b(ps-\d{2,})\b", re.M | re.I)
DISPOSITION = re.compile(r"^##[ \t]+Spec disposition[ \t]*\r?\n(.*?)(?=^##[ \t]|\Z)", re.M | re.S | re.I)
DISPOSITION_PS = re.compile(r"^\W*ps\W*:\W*(ps-\d{2,})\b", re.M | re.I)
DISPOSITION_CLOSES = re.compile(r"^\W*closes_ps\W*:\W*(yes|no)\b", re.M | re.I)
LEFTOVER_DONE = re.compile(r"^done\b", re.I)
LEFTOVER_MOVED = re.compile(r"^moved to (ps-\d{2,})\b", re.I)
LEFTOVER_DROPPED = re.compile(r"^dropped:\s*\S", re.I)
LEFTOVER_LATER = re.compile(r"^later slice\b", re.I)
LEFTOVER_TRACKED = re.compile(r"^tracked in\s+\S", re.I)
# Follow-up ids are lowercase only: `FU-123` can be a real id in another tracker.
LEFTOVER_FOLLOW_UP = re.compile(r"^(?i:tracked in)\s+(fu-\d+)\b")
FOLLOW_UPS = "follow-ups.md"
FOLLOW_UP_STATUSES = ("open", "blocked", "done", "dropped")
FOLLOW_UP_FIELDS = {"status", "owner", "review_by", "specs", "evidence", "reason"}
FOLLOW_UP_HEADING = re.compile(r"^##[ \t]+(fu-\d{3,})\b[ \t]*[:\u2013\u2014-]?[ \t]*(.*?)[ \t#]*$")
FOLLOW_UP_LOOKALIKE = re.compile(r"^#{1,6}[ \t]+(fu-\d+)\b", re.I)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^`]*)$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIMEOUT = 30
# Repository areas a roadmap root may never sit in: durable truth, history, framework-managed files,
# delivery records, and work areas that every release sweeps.
PROTECTED = (
    ".git",
    ".archive",
    ".knowledge",
    ".devspark",
    *(f".devspark.work/{area}" for area in ("specs", "quickfixes", "audit", "metrics", "pr-review", "telemetry")),
)


class UsageError(Exception):
    """The request cannot be evaluated; nothing was changed."""


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=repo, check=False, capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT
    )


def repository_root(explicit: str) -> Path:
    if explicit:
        return Path(explicit).resolve()
    try:
        result = git(Path.cwd(), "rev-parse", "--show-toplevel")
    except (OSError, subprocess.SubprocessError):
        return Path.cwd().resolve()
    return Path(result.stdout.strip()).resolve() if result.returncode == 0 and result.stdout.strip() else Path.cwd().resolve()


def configured_root(repo: Path) -> str:
    config = repo / ".devspark.work" / "devspark.json"
    if not config.is_file():
        return ""
    try:
        data = json.loads(config.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"roadmap-check: warning: {config.as_posix()} is not valid JSON ({error}); using the default roadmap root", file=sys.stderr)
        return ""
    section = data.get("roadmap") if isinstance(data, dict) else None
    if section is None:
        return ""
    root = section.get("root") if isinstance(section, dict) else None
    if not isinstance(root, str) or not root.strip():
        raise UsageError("devspark.json 'roadmap.root' must be a non-empty string")
    return root.strip()


def resolve_root(repo: Path, explicit: str) -> tuple[Path, str]:
    if explicit:
        value, source = explicit, "argument"
    else:
        value = configured_root(repo)
        source = "config" if value else "default"
        value = value or DEFAULT_ROOT
    path = Path(os.path.expanduser(value))
    resolved = (path if path.is_absolute() else repo / path).resolve()
    if resolved == repo or inside(repo, resolved):
        raise UsageError(f"roadmap root {value!r} must be a dedicated planning directory, not the repository root or above it")
    for protected in PROTECTED:
        if inside(resolved, repo / protected):
            raise UsageError(f"roadmap root {value!r} is inside {protected}/, which a roadmap must never write")
    return resolved, source


def inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def display(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix() if inside(path, root) else path.as_posix()


def read_text(path: Path) -> str:
    with path.open(encoding="utf-8", newline="") as stream:
        return stream.read()


def as_list(value: object) -> list[str] | None:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list) and all(isinstance(item, (str, int)) for item in value):
        return [str(item) for item in value]
    return None


def canonical_id(value: str, legacy: bool) -> str:
    match = LEGACY_ID.fullmatch(value) if legacy else None
    return f"ps-{int(match.group(1)):03d}" if match else value


def markdown_filename(value: object) -> bool:
    return isinstance(value, str) and value.endswith(".md") and Path(value).name == value and "\\" not in value


def roadmap_layout(root: Path) -> tuple[Path, Path, bool, bool, dict[Path, str]]:
    config = root / ".devspark-roadmap.json"
    if config.is_symlink():
        raise UsageError("roadmap layout configuration must not be a symbolic link")
    if not config.exists():
        return root / "roadmap.md", root / "vision.md", False, False, {}
    if not config.is_file():
        raise UsageError("roadmap layout configuration must be a regular file")
    try:
        layout = json.loads(read_text(config))
    except (OSError, ValueError) as error:
        raise UsageError(f"invalid roadmap layout configuration: {error}") from error
    allowed = {"overview", "vision", "legacy_ids", "preserve_paths", "supporting_files"}
    if not isinstance(layout, dict) or set(layout) - allowed:
        raise UsageError("roadmap layout has unsupported fields or is not an object")
    overview = layout.get("overview", "roadmap.md")
    if not markdown_filename(overview):
        raise UsageError("roadmap overview must be a Markdown filename directly inside the roadmap root")
    vision = layout.get("vision", "vision.md")
    if not markdown_filename(vision) or vision.lower() == overview.lower():
        raise UsageError("roadmap vision must be a Markdown filename directly inside the roadmap root, distinct from the overview")
    legacy = layout.get("legacy_ids", False)
    if not isinstance(legacy, bool):
        raise UsageError("roadmap layout legacy_ids must be a boolean")
    preserve_paths = layout.get("preserve_paths", False)
    if not isinstance(preserve_paths, bool):
        raise UsageError("roadmap layout preserve_paths must be a boolean")

    def item_path(value: object) -> Path:
        if not isinstance(value, str) or "\\" in value:
            raise UsageError("roadmap layout item paths must be relative Markdown paths")
        parts = value.split("/")
        if (
            len(parts) not in (2, 3)
            or parts[0] != "specs"
            or (len(parts) == 3 and parts[1] != "complete")
            or not parts[-1].endswith(".md")
            or parts[-1] in (".", "..", "README.md")
        ):
            raise UsageError(f"roadmap layout item path {value!r} must be a file in specs/ or specs/complete/")
        path = root.joinpath(*parts)
        if path.is_symlink() or not inside(path, root) or not path.is_file():
            raise UsageError(f"roadmap layout item {value!r} must be an existing regular file inside the roadmap root")
        return path

    declared = layout.get("supporting_files", {})
    if not isinstance(declared, dict) or any(not isinstance(value, str) for value in declared.values()):
        raise UsageError("roadmap layout supporting_files must map paths to Prospective Spec ids")
    supporting: dict[Path, str] = {}
    for name, identity in declared.items():
        path = item_path(name)
        identity = canonical_id(identity, legacy)
        if not ID.fullmatch(identity):
            raise UsageError(f"supporting file {name!r} must name a valid Prospective Spec id")
        supporting[path] = identity
    return root / overview, root / vision, legacy, preserve_paths, supporting


def planning_repository(repo: Path, root: Path) -> Path:
    if inside(root, repo) or not root.is_dir():
        return repo
    try:
        result = git(root, "rev-parse", "--show-toplevel")
    except (OSError, subprocess.SubprocessError):
        return repo
    candidate = Path(result.stdout.strip()).resolve() if result.returncode == 0 and result.stdout.strip() else repo
    return candidate if inside(root, candidate) else repo


def iso_date(value: object) -> date | None:
    """A YYYY-MM-DD date from YAML (already a date) or text; None for anything else."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, str) and ISO_DATE.match(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


def outside_fences(text: str) -> list[tuple[int, str]]:
    """(line index, line) for each line that is neither a code fence nor inside one."""
    found, fence = [], ""
    for index, line in enumerate(text.splitlines()):
        match = FENCE.match(line)
        if fence:
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence) and not match.group(2).strip():
                fence = ""
        elif match:
            fence = match.group(1)
        else:
            found.append((index, line))
    return found


def yaml_block(lines: list[str]) -> str | None:
    """The first closed ```yaml block in an entry, or None."""
    start, fence = -1, ""
    for index, line in enumerate(lines):
        match = FENCE.match(line)
        if not match:
            continue
        if not fence:
            fence = match.group(1)
            start = index + 1 if match.group(2).strip().lower() in ("yaml", "yml") else -1
        elif match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence) and not match.group(2).strip():
            if start >= 0:
                return "\n".join(lines[start:index])
            fence = ""
    return None


class Roadmap:
    """One read of the roadmap root; every command works from this snapshot."""

    def __init__(self, repo: Path, root: Path, source: str, as_of: date | None = None) -> None:
        self.repo = repo
        self.root = root
        self.source = source
        self.specs = root / "specs"
        self.complete = self.specs / "complete"
        self.overview, self.vision, self.legacy_ids, self.preserve_paths, self.supporting = roadmap_layout(root)
        self.archive = planning_repository(repo, root) / ".archive"
        self.items: list[dict[str, object]] = []
        self.findings: list[dict[str, object]] = []
        self.archived: dict[str, str] = {}
        self.delivered: dict[str, set[str]] = {}  # id -> archived file names in live Delivered records
        self.as_of = as_of or date.today()
        self.follow_ups: list[dict[str, object]] = []
        self.follow_ups_file = root / FOLLOW_UPS
        self.follow_ups_text = self.read_follow_ups()  # None while the roadmap does not use follow-ups
        self.follow_ups_readable = True
        self.present = self.overview.is_file() or self.vision.is_file() or self.specs.is_dir() or self.follow_ups_text is not None
        if self.present:
            self.load()
            self.check()

    def finding(self, code: str, severity: str, path: Path, message: str, repairable: bool = False) -> None:
        self.findings.append(
            {"code": code, "severity": severity, "path": display(path, self.root), "message": message, "repairable": repairable}
        )

    def safe(self, path: Path) -> bool:
        """A roadmap file the tools may read and write: a regular file that resolves inside the root."""
        return not path.is_symlink() and inside(path, self.root)

    def read_follow_ups(self) -> str | None:
        """The follow-ups text, or None when the file is absent, unsafe, or has no follow-up entry.

        A file that only shares the name is not DevSpark's: it is never reported, link-checked or rewritten.
        """
        path = self.follow_ups_file
        if FOLLOW_UPS in (self.overview.name.lower(), self.vision.name.lower()) or not path.is_file() or not self.safe(path):
            return None
        text = path.read_bytes().decode("utf-8", errors="replace")
        return text if any(FOLLOW_UP_HEADING.match(line) for _, line in outside_fences(text)) else None

    def documents(self) -> list[Path]:
        found = [path for path in (self.overview, self.vision) if path.is_file() and self.safe(path)]
        if self.follow_ups_text is not None and self.follow_ups_readable:
            found.append(self.follow_ups_file)
        return found + [item["_path"] for item in self.items] + list(self.supporting)  # type: ignore[misc]

    def filename_id(self, filename: str) -> str:
        match = (LEGACY_FILENAME if self.legacy_ids else FILENAME).fullmatch(filename)
        return canonical_id(match.group(1), self.legacy_ids) if match else ""

    def candidates(self) -> list[Path]:
        paths: list[Path] = []
        for folder in (self.specs, self.complete):
            if folder.is_dir():
                paths += [p for p in folder.glob("*.md") if p.is_file() and p.name.lower() != "readme.md" and p not in self.supporting]
        return sorted(paths, key=lambda p: p.as_posix())

    def load(self) -> None:
        for document in (self.overview, self.vision):
            if document.is_file() and not self.safe(document):
                self.finding("unsafe-path", "error", document, "is a symbolic link or resolves outside the roadmap root; it is never read or written")
        for path in self.candidates():
            if not self.safe(path):
                self.finding("unsafe-path", "error", path, "is a symbolic link or resolves outside the roadmap root; it is never read or written")
                continue
            item = self.parse(path)
            if item is not None:
                self.items.append(item)
        if self.follow_ups_file.is_symlink() and self.follow_ups_file not in (self.overview, self.vision):
            self.finding("unsafe-path", "error", self.follow_ups_file, "is a symbolic link or resolves outside the roadmap root; it is never read or written")
        self.items.sort(key=lambda item: (item["order"] if isinstance(item["order"], int) else 10**9, str(item["id"])))

    def parse(self, path: Path) -> dict[str, object] | None:
        match = FRONTMATTER.match(read_text(path))
        if not match:
            self.finding("malformed-metadata", "error", path, "no YAML frontmatter block")
            return None
        try:
            meta = yaml.safe_load(match.group(1))
        except yaml.YAMLError as error:
            self.finding("malformed-metadata", "error", path, f"frontmatter is not valid YAML: {str(error).splitlines()[0]}")
            return None
        if not isinstance(meta, dict):
            self.finding("malformed-metadata", "error", path, "frontmatter must be a mapping")
            return None
        for key in sorted(set(map(str, meta)) - FIELDS):
            self.finding("unsupported-field", "warning", path, f"unsupported metadata field '{key}'")
        missing = [key for key in REQUIRED if not str(meta.get(key) or "").strip()]
        if missing:
            self.finding("missing-field", "error", path, f"missing required metadata: {', '.join(missing)}")
        identity = canonical_id(str(meta.get("id") or "").strip(), self.legacy_ids)
        if identity and not ID.match(identity):
            self.finding("invalid-id", "error", path, f"id '{identity}' must look like ps-NNN")
        if identity and self.filename_id(path.name) != identity:
            self.finding("id-filename-mismatch", "error", path, f"file name must start with its id '{identity}'")
        status = str(meta.get("status") or "").strip().lower()
        if status and status not in STATUSES:
            self.finding("invalid-status", "error", path, f"status '{status}' is not one of {', '.join(STATUSES)}")
        order = meta.get("order")
        if order is not None and (isinstance(order, bool) or not isinstance(order, int)):
            self.finding("malformed-metadata", "error", path, "order must be an integer")
            order = None
        depends = as_list(meta.get("depends_on"))
        delivery = as_list(meta.get("delivery"))
        slices = as_list(meta.get("slices"))
        blockers = meta.get("blockers", [])
        if depends is None:
            self.finding("malformed-metadata", "error", path, "depends_on must be a list of ids")
        if delivery is None:
            self.finding("malformed-metadata", "error", path, "delivery must be a list of references")
        if slices is None:
            self.finding("malformed-metadata", "error", path, "slices must be a list of ids")
        if not isinstance(blockers, list) or not all(isinstance(value, str) and value.strip() for value in blockers):
            self.finding("malformed-metadata", "error", path, "blockers must be a list of non-empty descriptions")
            blockers = []
        return {
            "id": identity,
            "title": str(meta.get("title") or "").strip(),
            "status": status,
            "order": order,
            "depends_on": [canonical_id(value, self.legacy_ids) for value in (depends or [])],
            "blockers": blockers,
            "delivery": delivery or [],
            "slices": [canonical_id(value, self.legacy_ids) for value in (slices or [])],
            "path": display(path, self.root),
            "_path": path,
        }

    def load_follow_ups(self) -> None:
        """Parse each `## fu-NNN: <title>` entry and its YAML block, reporting whatever is not usable."""
        text, path = self.follow_ups_text, self.follow_ups_file
        if text is None:
            return
        try:
            read_text(path)
        except UnicodeDecodeError:
            self.follow_ups_readable = False
            self.finding("follow-up-malformed", "error", path, "the file with the fu-NNN entries is not valid UTF-8")
        lines = text.splitlines()
        headings = [(index, line) for index, line in outside_fences(text) if re.match(r"^#{1,6}[ \t]", line)]
        for position, (index, line) in enumerate(headings):
            heading, lookalike = FOLLOW_UP_HEADING.match(line), FOLLOW_UP_LOOKALIKE.match(line)
            if heading:
                end = next((i for i, other in headings[position + 1 :] if re.match(r"^#{1,2}[ \t]", other)), len(lines))
                self.follow_ups.append(self.parse_follow_up(heading.group(1), heading.group(2), lines[index + 1 : end]))
            elif lookalike:
                self.finding("follow-up-malformed", "error", path, f"{lookalike.group(1)} on line {index + 1} must be a level-two heading with a lowercase id of three or more digits, like '## fu-001: Title'")
        identities = [str(entry["id"]) for entry in self.follow_ups]
        for identity in sorted({i for i in identities if identities.count(i) > 1}):
            self.finding("follow-up-duplicate-id", "error", path, f"{identity} is used by more than one entry")

    def parse_follow_up(self, identity: str, title: str, lines: list[str]) -> dict[str, object]:
        path = self.follow_ups_file
        entry: dict[str, object] = {"id": identity, "title": title, "status": "", "owner": "", "review_by": "", "specs": [], "evidence": [], "reason": ""}

        def malformed(message: str) -> None:
            self.finding("follow-up-malformed", "error", path, f"{identity} {message}")

        block = yaml_block(lines)
        if block is None:
            malformed("needs a closed yaml block under its heading")
            return entry
        try:
            meta = yaml.safe_load(block)
        except (yaml.YAMLError, ValueError) as error:  # an impossible date is a ValueError
            malformed(f"has invalid YAML: {str(error).splitlines()[0]}")
            return entry
        if not isinstance(meta, dict):
            malformed("needs `field: value` lines in its yaml block")
            return entry
        for key in sorted(set(map(str, meta)) - FOLLOW_UP_FIELDS):
            self.finding("unsupported-field", "warning", path, f"{identity} has unsupported field '{key}'")
        wrong: set[str] = set()
        for key in ("status", "owner", "reason"):
            value = meta.get(key)
            if value is not None and not isinstance(value, str):
                malformed(f"{key} must be text")
                wrong.add(key)
            else:
                entry[key] = (value or "").strip()
        for key in ("specs", "evidence"):
            values = as_list(meta.get(key))
            if values is None:
                malformed(f"{key} must be a list")
                wrong.add(key)
            else:
                entry[key] = [value.strip() for value in values if value.strip()]
        entry["specs"] = [canonical_id(value, self.legacy_ids) for value in entry["specs"]]  # type: ignore[union-attr]
        for spec in [value for value in entry["specs"] if not ID.match(value)]:  # type: ignore[union-attr]
            malformed(f"specs entry '{spec}' must look like ps-NNN")
        if meta.get("review_by") not in (None, ""):
            reviewed = iso_date(meta["review_by"])
            if reviewed is None:
                malformed("review_by must be a date written YYYY-MM-DD")
                wrong.add("review_by")
            else:
                entry["review_by"] = reviewed.isoformat()
        status = str(entry["status"]).lower()
        entry["status"] = status
        if status and status not in FOLLOW_UP_STATUSES:
            self.finding("follow-up-invalid-status", "error", path, f"{identity} status '{status}' is not one of {', '.join(FOLLOW_UP_STATUSES)}")
        required = {
            "open": ("review_by",),
            "blocked": ("review_by", "reason"),
            "done": ("evidence",),
            "dropped": ("reason",),
        }.get(status, ())
        missing = [key for key in ("status", "owner", *required) if key not in wrong and not entry[key]]
        if missing:
            self.finding("follow-up-missing-field", "error", path, f"{identity} needs {', '.join(missing)}")
        return entry

    def check_follow_ups(self, known: set[str]) -> None:
        for entry in self.follow_ups:
            identity, specs = entry["id"], entry["specs"]
            for spec in specs:  # type: ignore[union-attr]
                if ID.match(spec) and spec not in known:
                    self.finding("follow-up-unknown-ps", "error", self.follow_ups_file, f"{identity} names {spec}, which is not in this roadmap")
            if entry["status"] in ("open", "blocked") and entry["review_by"] and str(entry["review_by"]) < self.as_of.isoformat():
                about = f", specs: {', '.join(specs)}" if specs else ""  # type: ignore[arg-type]
                self.finding("follow-up-overdue", "warning", self.follow_ups_file, f"{identity} '{entry['title']}' was due for review on {entry['review_by']} (owner: {entry['owner'] or 'none'}{about})")

    def check(self) -> None:
        self.load_follow_ups()
        self.archived = self.archived_ids()
        by_id: dict[str, list[dict[str, object]]] = {}
        for item in self.items:
            if item["id"]:
                by_id.setdefault(str(item["id"]), []).append(item)
        for identity, group in sorted(by_id.items()):
            if len(group) > 1:
                paths = ", ".join(str(item["path"]) for item in group)
                for item in group:
                    self.finding("duplicate-id", "error", item["_path"], f"id {identity} is used by more than one file: {paths}")  # type: ignore[arg-type]
            for item in group:
                # The same file name is the same item, for example while an interrupted release resumes.
                path = item["_path"]
                earlier = sorted(name for name in self.delivered.get(identity, ()) if name.lower() != path.name.lower())  # type: ignore[union-attr]
                if earlier:
                    self.finding("reused-archived-id", "error", path, f"id {identity} already belongs to archived {', '.join(earlier)}; ids are permanent, so give this item a new one")  # type: ignore[arg-type]
        for path, identity in self.supporting.items():
            if identity not in by_id and identity not in self.archived:
                self.finding("orphaned-supporting-file", "error", path, f"supporting file refers to missing item {identity}")
        for item in self.items:
            path: Path = item["_path"]  # type: ignore[assignment]
            for dependency in item["depends_on"]:  # type: ignore[union-attr]
                if dependency == item["id"]:
                    self.finding("dependency-cycle", "error", path, f"{item['id']} depends on itself")
                elif dependency not in by_id and dependency in self.archived:
                    if self.archived[dependency] == "dropped" and item["status"] not in RESOLVED:
                        self.finding("depends-on-dropped", "warning", path, f"depends on {dependency}, which was dropped")
                    elif self.archived[dependency] == "unknown" and item["status"] not in RESOLVED:
                        self.finding("unknown-dependency-status", "warning", path, f"depends on {dependency}, whose resolved status is not recorded in roadmap.md; confirm it from delivery evidence")
                elif dependency not in by_id:
                    self.finding("missing-dependency", "error", path, f"depends on {dependency}, which does not exist")
                elif all(other["status"] == "dropped" for other in by_id[dependency]) and item["status"] not in RESOLVED:
                    self.finding("depends-on-dropped", "warning", path, f"depends on {dependency}, which was dropped")
            for slice_id in item["slices"]:  # type: ignore[union-attr]
                if slice_id == item["id"]:
                    self.finding("slice-cycle", "error", path, f"{item['id']} lists itself as a slice")
                elif slice_id not in by_id and slice_id not in self.archived:
                    self.finding("missing-slice", "error", path, f"slice {slice_id} does not exist")
            wanted = self.complete if item["status"] in RESOLVED else self.specs
            if item["status"] in STATUSES and path.parent != wanted and not self.preserve_paths:
                where = "specs/complete/" if wanted == self.complete else "specs/"
                self.finding("misplaced-item", "error", path, f"a {item['status']} item belongs in {where}", repairable=True)
            self.check_tracking(item, path)
        self.check_cycles(by_id)
        self.check_follow_ups(set(by_id) | set(self.archived))
        self.check_links()

    def check_tracking(self, item: dict[str, object], path: Path) -> None:
        delivery: list[str] = item["delivery"]  # type: ignore[assignment]
        if item["status"] == "complete" and not delivery:
            self.finding("complete-without-delivery", "warning", path, "marked complete but records no delivery reference")
        if item["status"] in ("proposed", "ready") and delivery:
            self.finding("status-behind-delivery", "warning", path, f"status is {item['status']} but delivery references exist; confirm the status")
        for reference in delivery:
            if COMMIT.match(reference) and not self.commit_exists(reference):
                self.finding("unresolved-delivery-ref", "warning", path, f"delivery commit {reference} is not in this repository")

    def commit_exists(self, reference: str) -> bool:
        """True when Git confirms the commit, and also when Git cannot answer, so absence of Git is never a finding."""
        try:
            result = git(self.repo, "cat-file", "-e", f"{reference}^{{commit}}")
        except (OSError, subprocess.SubprocessError):
            return True
        if result.returncode == 0:
            return True
        return git(self.repo, "rev-parse", "--git-dir").returncode != 0

    def check_cycles(self, by_id: dict[str, list[dict[str, object]]]) -> None:
        graph = {identity: [d for d in group[0]["depends_on"] if d in by_id and d != identity] for identity, group in by_id.items()}  # type: ignore[union-attr]
        state: dict[str, int] = {}
        reported: set[tuple[str, ...]] = set()

        def visit(node: str, trail: list[str]) -> None:
            state[node] = 1
            trail.append(node)
            for nxt in graph[node]:
                if state.get(nxt) == 1:
                    cycle = trail[trail.index(nxt):]
                    start = cycle.index(min(cycle))
                    key = tuple(cycle[start:] + cycle[:start])
                    if key not in reported:
                        reported.add(key)
                        self.finding("dependency-cycle", "error", by_id[key[0]][0]["_path"], "dependency cycle: " + " -> ".join([*key, key[0]]))  # type: ignore[arg-type]
                elif state.get(nxt) is None:
                    visit(nxt, trail)
            trail.pop()
            state[node] = 2

        for node in sorted(graph):
            if node not in state:
                visit(node, [])

    def archived_ids(self) -> dict[str, str]:
        """Reserve linked historical ids; only explicit live Delivered records establish their status.

        Archived files are never opened. A bare history link has unknown status, even when its target
        exists. The overview retains each resolved id after any referring Prospective Spec is archived.
        """
        found: dict[str, str] = {}
        for document in self.documents():
            for target, _ in local_links(read_text(document)):
                identity = self.filename_id(Path(target).name)
                if identity and inside(document.parent / target, self.archive):
                    found.setdefault(identity, "unknown")
        overview = self.overview
        if overview in self.documents():
            records: dict[str, set[str]] = {}
            for match in DELIVERED.finditer(delivered_section(read_text(overview))):
                target, status = match.groups()
                identity = self.filename_id(Path(target).name)
                if identity and inside(overview.parent / target, self.archive):
                    records.setdefault(identity, set()).add(status)
                    self.delivered.setdefault(identity, set()).add(Path(target).name)
            for identity, statuses in records.items():
                found[identity] = next(iter(statuses)) if len(statuses) == 1 else "unknown"
                if len(statuses) > 1:
                    self.finding("conflicting-archived-status", "error", overview, f"{identity} has conflicting resolved statuses in Delivered")
        return found

    def check_links(self) -> None:
        for document in self.documents():
            for target, _ in local_links(read_text(document)):
                resolved = (document.parent / target).resolve()
                if inside(resolved, self.archive):
                    continue  # traceability into release history, which no command reads
                if not resolved.exists():
                    fixable = resolved.name in self.locations()
                    self.finding("broken-link", "error", document, f"link target {target} does not exist", repairable=fixable)

    def locations(self) -> dict[str, Path]:
        names: dict[str, list[Path]] = {}
        for item in self.items:
            names.setdefault(item["_path"].name, []).append(item["_path"])  # type: ignore[union-attr]
        return {name: paths[0] for name, paths in names.items() if len(paths) == 1}

    def requested_file(self, reference: str) -> Path:
        """The exact roadmap file a `.md` reference names; never another file that shares its id."""
        files = [item["_path"] for item in self.items] + list(self.supporting)
        requested = Path(reference)
        if requested.name == reference:
            matches = [path for path in files if path.name.lower() == reference.lower()]  # type: ignore[union-attr]
            if len(matches) > 1:
                raise UsageError(f"{reference} names more than one file in this roadmap; give its path")
        else:
            bases = (Path.cwd(), self.repo, self.root)
            existing = next((base / requested for base in bases if (base / requested).is_file()), None)
            matches = [path for path in files if existing and path.samefile(existing)]  # type: ignore[union-attr]
        if matches:
            return matches[0]  # type: ignore[return-value]
        identity = self.filename_id(requested.name)
        same_id = [str(item["path"]) for item in self.items if identity and item["id"] == identity]
        hint = f"; {identity} here is {', '.join(same_id)}" if same_id else ""
        raise LookupError(f"{reference} was not found under {self.root.as_posix()}{hint}. For another roadmap, pass its --root")

    def unblocked(self) -> list[str]:
        status = {str(item["id"]): item["status"] for item in self.items}
        broken = {f["path"] for f in self.findings if f["severity"] == "error"}
        return [
            str(item["id"])
            for item in self.items
            if item["status"] in ("proposed", "ready")
            and item["path"] not in broken
            and not item["blockers"]
            and all(status.get(d) == "complete" or (d not in status and self.archived.get(d) == "complete") for d in item["depends_on"])  # type: ignore[union-attr]
        ]

    def next_id(self) -> str:
        """One past the highest id in use or recorded in roadmap history, so an archived id is never reused."""
        found = [m.group(1) for item in self.items if (m := ID.match(str(item["id"])))]
        found += [identity[3:] for identity in self.archived]
        overview = self.overview
        if overview.is_file() and self.safe(overview):
            pattern = r"\bps-(\d{2,})\b" if self.legacy_ids else r"\bps-(\d{3,})\b"
            found += re.findall(pattern, read_text(overview), re.I if self.legacy_ids else 0)
        width = max([3, *(len(number) for number in found)])
        return f"ps-{(max(int(number) for number in found) + 1 if found else 1):0{width}d}"

    def next_follow_up_id(self) -> str:
        """One past the highest id written anywhere in the file, so an id a person removed is not reused."""
        found = re.findall(r"\bfu-(\d{3,})\b", self.follow_ups_text or "")
        width = max([3, *(len(number) for number in found)])
        return f"fu-{max([0, *map(int, found)]) + 1:0{width}d}"

    def record_files(self, patterns: list[str]) -> list[Path]:
        records: list[Path] = []
        for pattern in patterns or [DEFAULT_WORK]:
            base = pattern if os.path.isabs(pattern) else os.path.join(self.repo, pattern)
            for folder in sorted(glob.glob(base)):
                records += sorted(Path(folder).glob("*/work.md"))
        return records

    def work_records(self, patterns: list[str]) -> list[dict[str, object]]:
        """The spec each work record names, with the record's own status."""
        found: list[dict[str, object]] = []
        for record in self.record_files(patterns):
            text = read_text(record)
            section, status = DISPOSITION.search(text), WORK_STATUS.search(text)
            named = (DISPOSITION_PS.search(section.group(1)) if section else None) or WORK_SOURCE.search(text)
            if named:
                state = status.group(1).strip() if status else ""
                found.append({
                    "id": canonical_id(named.group(1).lower(), self.legacy_ids),
                    "path": os.path.relpath(record, self.repo).replace(os.sep, "/"),
                    "status": state,
                    "complete": state.lower().startswith("complete"),
                })
        return found

    def audit(self, patterns: list[str]) -> list[dict[str, str]]:
        """Compare spec status with the work records that deliver it. Reads only; never changes a status."""
        found: list[dict[str, str]] = []
        known = {str(item["id"]): str(item["status"]) for item in self.items}

        def status_of(identity: str) -> str:
            return known.get(identity) or self.archived.get(identity, "")

        def report(code: str, severity: str, where: str, message: str) -> None:
            found.append({"code": code, "severity": severity, "path": where, "message": message})

        records = self.record_files(patterns)
        referenced: set[str] = set()
        accounted: set[str] = set()  # specs an unfinished or closing record still accounts for
        closed: set[str] = set()  # specs a Complete record closes
        pending: dict[str, list[tuple[str, str]]] = {}  # spec -> (record, leftover) its own records left for later
        settled: dict[str, set[str]] = {}  # spec -> leftovers a Complete record finished or gave another owner
        mentioned: dict[str, set[str]] = {}  # spec -> leftovers a closing record names but fails to settle

        def key(leftover: str) -> str:
            return " ".join(leftover.lower().split())

        for record in records:
            where = os.path.relpath(record, self.repo).replace(os.sep, "/")
            text = read_text(record)
            status_match = WORK_STATUS.search(text)
            complete = bool(status_match) and status_match.group(1).strip().lower().startswith("complete")  # type: ignore[union-attr]
            section = DISPOSITION.search(text)
            source = WORK_SOURCE.search(text)
            if not section:
                if source:
                    named = canonical_id(source.group(1).lower(), self.legacy_ids)
                    referenced.add(named)
                    if not complete:
                        accounted.add(named)
                    else:
                        report("work-record-no-disposition", "warning", where, f"names {source.group(1).lower()} but has no Spec disposition section")
                continue
            body = section.group(1)
            ps_match, closes_match = DISPOSITION_PS.search(body), DISPOSITION_CLOSES.search(body)
            identity = canonical_id(ps_match.group(1).lower(), self.legacy_ids) if ps_match else ""
            closes = bool(closes_match) and closes_match.group(1).lower() == "yes"  # type: ignore[union-attr]
            if identity:
                referenced.add(identity)
                if closes or not complete:
                    accounted.add(identity)
                if not status_of(identity):
                    report("disposition-unknown-ps", "error", where, f"Spec disposition names {identity}, which is not in this roadmap")
            elif complete:
                report("disposition-incomplete", "error", where, "Spec disposition does not name a ps id")
            if complete and not closes_match:
                report("disposition-incomplete", "error", where, "Spec disposition needs closes_ps: yes or no")
            rows = [[cell.strip() for cell in line.strip().strip("|").split("|")] for line in body.splitlines() if line.strip().startswith("|")]
            rows = [row for row in rows[1:] if len(row) >= 2 and not set("".join(row)) <= set("-: ")]
            for row in rows:
                leftover, disposition = row[0], row[-1]
                if leftover.lower() in ("none", "none.", "-", "n/a"):
                    continue
                moved, handed = LEFTOVER_MOVED.match(disposition), LEFTOVER_FOLLOW_UP.match(disposition)
                if handed and handed.group(1) not in {entry["id"] for entry in self.follow_ups}:
                    report("leftover-target-missing", "error", where, f"leftover '{leftover}' is tracked in {handed.group(1)}, which is not in {display(self.follow_ups_file, self.root)}")
                if moved:
                    target = canonical_id(moved.group(1).lower(), self.legacy_ids)
                    if not status_of(target):
                        report("leftover-target-missing", "error", where, f"leftover '{leftover}' moves to {target}, which is not in this roadmap")
                    elif target == identity and closes:
                        report("leftover-moved-to-itself", "error", where, f"leftover '{leftover}' moves to {target}, the spec this record closes, so nothing would track it; finish it, move it to another spec, write 'tracked in <reference>' if it is not development, or drop it with a reason")
                        mentioned.setdefault(identity, set()).add(key(leftover))
                    elif target == identity:
                        pending.setdefault(identity, []).append((where, leftover))
                        report("leftover-moved-to-itself", "warning", where, f"leftover '{leftover}' moves to {target}, the spec this record already delivers; write 'later slice' if a later PR of this spec will do it, or move it to another spec")
                    elif complete:
                        settled.setdefault(identity, set()).add(key(leftover))
                elif LEFTOVER_LATER.match(disposition):
                    if closes:
                        report("later-slice-in-closing-record", "error", where, f"leftover '{leftover}' is left for a later slice, but this record closes the spec; finish it, give it another owner, or set closes_ps: no")
                        mentioned.setdefault(identity, set()).add(key(leftover))
                    else:
                        pending.setdefault(identity, []).append((where, leftover))
                elif any(form.match(disposition) for form in (LEFTOVER_DONE, LEFTOVER_DROPPED, LEFTOVER_TRACKED)):
                    if complete:
                        settled.setdefault(identity, set()).add(key(leftover))
                elif complete:
                    report("disposition-incomplete", "error", where, f"leftover '{leftover}' needs one of: done, later slice, moved to <ps id>, tracked in <reference>, dropped: <reason>")
            if complete and closes and identity:
                closed.add(identity)
            if complete and closes and identity and status_of(identity) and status_of(identity) not in RESOLVED:
                report("ps-closable", "error", where, f"closes {identity}, which is still {status_of(identity)}; close the spec")
        remaining = {
            identity: [(where, leftover) for where, leftover in rows if key(leftover) not in settled.get(identity, set())]
            for identity, rows in pending.items()
        }
        for identity in sorted(closed & set(remaining)):
            for where, leftover in remaining[identity]:
                if key(leftover) in mentioned.get(identity, set()):
                    continue  # already an error on the closing record
                report("later-slice-unsettled", "warning", where, f"leftover '{leftover}' was left for later work on {identity}, which another record closes without mentioning it; list it in the closing record with what happened to it")
        for item in self.items:
            identity = str(item["id"])
            slices: list[str] = item["slices"]  # type: ignore[assignment]
            if slices and item["status"] not in RESOLVED and all(status_of(s) in RESOLVED for s in slices):
                report("ps-open-after-slices", "error", str(item["path"]), f"{identity} is {item['status']} but every slice is resolved; close the umbrella")
            if records and item["status"] == "active" and not slices and identity not in referenced:
                report("ps-active-without-work", "warning", str(item["path"]), f"{identity} is active but no scanned work record names it")
            if item["status"] == "active" and not slices and identity in referenced and identity not in accounted:
                names = {key(leftover): leftover for _, leftover in remaining.get(identity, [])}
                state = f"still to do: {', '.join(repr(name) for name in names.values())}" if names else "no leftover remains for it, so it may be ready to close"
                report("ps-idle", "warning", str(item["path"]), f"{identity} is active, but every record that names it is Complete and none closes it; {state} (only the scanned work records were considered)")
        return found

    def payload(self, command: str) -> dict[str, object]:
        errors = [f for f in self.findings if f["severity"] == "error"]
        return {
            "COMMAND": command,
            "REPO_ROOT": self.repo.as_posix(),
            "ROADMAP_ROOT": self.root.as_posix(),
            "ROADMAP_FILE": display(self.overview, self.root),
            "VISION_FILE": display(self.vision, self.root),
            "VISION_PRESENT": self.vision.is_file() and self.safe(self.vision),
            "FOLLOW_UPS_FILE": display(self.follow_ups_file, self.root),
            "FOLLOW_UPS_PRESENT": self.follow_ups_text is not None,
            "FOLLOW_UPS": self.follow_ups,
            "NEXT_FOLLOW_UP_ID": self.next_follow_up_id(),
            "PRESERVE_PATHS": self.preserve_paths,
            "ROOT_SOURCE": self.source,
            "EXTERNAL": not inside(self.root, self.repo),
            "PRESENT": self.present,
            "ITEMS": [{k: v for k, v in item.items() if not k.startswith("_")} for item in self.items],
            "FINDINGS": sorted(self.findings, key=lambda f: (str(f["path"]), str(f["code"]), str(f["message"]))),
            "UNBLOCKED": self.unblocked() if self.present else [],
            "ARCHIVED": dict(sorted(self.archived.items())),
            "SUPPORTING": [{"path": display(path, self.root), "id": identity} for path, identity in sorted(self.supporting.items())],
            "NEXT_ID": self.next_id(),
            "OK": not errors,
        }


def local_links(text: str) -> list[tuple[str, str]]:
    """(path, anchor) for each relative Markdown link; URLs, anchors-only and absolute paths are skipped."""
    found = []
    for match in LINK.finditer(text):
        raw = match.group(1)
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", raw) or raw.startswith(("#", "/")):
            continue
        path, _, anchor = raw.partition("#")
        if path:
            found.append((path, anchor))
    return found


def plan_repairs(roadmap: Roadmap) -> tuple[list[dict[str, str]], dict[Path, Path], dict[Path, str], list[str]]:
    """Moves for misplaced items and rewritten text for files whose local links need a mechanical fix."""
    root = roadmap.root
    moves: dict[Path, Path] = {}
    refused: list[str] = []
    for finding in roadmap.findings:
        if finding["code"] != "misplaced-item":
            continue
        source = root / str(finding["path"])
        item = next(i for i in roadmap.items if i["_path"] == source)
        folder = roadmap.complete if item["status"] in RESOLVED else roadmap.specs
        destination = folder / source.name
        if destination.exists():
            refused.append(f"{display(source, root)}: {display(destination, root)} already exists")
            continue
        moves[source] = destination
    destinations = set(moves.values())
    by_name = {name: moves.get(path, path) for name, path in roadmap.locations().items()}

    def exists_after(path: Path) -> bool:
        return path in destinations or (path.exists() and path not in moves)

    rewrites: dict[Path, str] = {}
    for document in roadmap.documents():
        final_dir = moves.get(document, document).parent
        text = read_text(document)

        def fix(match: re.Match[str]) -> str:
            raw = match.group(1)
            links = local_links(f"[x]({raw})")
            if not links:
                return match.group(0)
            target, anchor = links[0]
            intended = (document.parent / target).resolve()
            final = moves.get(intended, intended)
            if not exists_after(final):
                if intended.name not in by_name:
                    return match.group(0)
                final = by_name[intended.name]
            new = Path(os.path.relpath(final, final_dir)).as_posix() + (f"#{anchor}" if anchor else "")
            return match.group(0) if new == raw else match.group(0).replace(f"({raw})", f"({new})")

        updated = LINK.sub(fix, text)
        if updated != text:
            rewrites[document] = updated
    final_rewrites = {moves.get(path, path): text for path, text in rewrites.items()}
    planned = [{"action": "move", "from": display(s, root), "to": display(d, root)} for s, d in sorted(moves.items())]
    planned += [{"action": "relink", "file": display(p, root)} for p in sorted(final_rewrites)]
    return planned, moves, final_rewrites, refused


def apply_repairs(root: Path, moves: dict[Path, Path], rewrites: dict[Path, str]) -> None:
    for path in [*moves, *moves.values(), *rewrites]:
        guard(root, path)
    for source, destination in moves.items():
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.replace(source, destination)
    for path, text in rewrites.items():
        write_text(root, path, text)


def guard(root: Path, path: Path) -> None:
    if path.is_symlink() or not inside(path, root):
        raise UsageError(f"refusing to write {path.as_posix()}: outside the roadmap root {root.as_posix()}")


def archive_relinks(
    roadmap: Roadmap, archived: dict[Path, Path], release: str = "", *, statuses: dict[Path, str]
) -> dict[Path, str]:
    """New text for each live roadmap document whose links name a file release archival moves.

    `archived` maps each original file to its archived copy; `statuses` comes from live items or the
    release journal, never archived content. Existing prose is preserved except for moved link targets.
    Every archived item also gets a permanent, explicit-status Delivered record in roadmap.md, even
    when another live document links to it. Repeating the call changes nothing.
    """
    moving = {path.resolve() for path in archived}
    targets = {path.resolve(): destination for path, destination in archived.items()}
    rewrites: dict[Path, str] = {}
    for document in roadmap.documents():
        if document.resolve() in moving:
            continue
        text = read_text(document)

        def relink(match: re.Match[str], document: Path = document) -> str:
            links = local_links(f"[x]({match.group(1)})")
            if not links:
                return match.group(0)
            target, anchor = links[0]
            resolved = (document.parent / target).resolve()
            destination = targets.get(resolved)
            if destination is None:
                return match.group(0)
            new = Path(os.path.relpath(destination, document.parent)).as_posix() + (f"#{anchor}" if anchor else "")
            return match.group(0).replace(f"({match.group(1)})", f"({new})")

        updated = LINK.sub(relink, text)
        if updated != text:
            rewrites[document] = updated
    overview = roadmap.overview
    if archived:
        guard(roadmap.root, overview)
        text = rewrites.get(overview, read_text(overview) if overview.is_file() else "# Roadmap\n")
        newline = "\r\n" if "\r\n" in text else "\n"
        suffix = f"archived with release {release}" if release else "archived"
        recorded = {(overview.parent / match.group(1)).resolve() for match in DELIVERED.finditer(delivered_section(text))}
        lines = []
        for original, destination in sorted(archived.items()):
            if destination.resolve() in recorded:
                continue
            status = statuses.get(original, "unknown")
            status = status if status in RESOLVED else "unknown"
            lines.append(f"- [{destination.stem}]({Path(os.path.relpath(destination, roadmap.root)).as_posix()}) — {status}; {suffix}")
        if lines:
            rewrites[overview] = record_delivered(text, lines, newline)
    return rewrites


def delivered_section(text: str) -> str:
    """The live overview's Delivered section; similar-looking prose elsewhere is not status evidence."""
    heading = re.search(r"^##[ \t]+Delivered[ \t]*\r?$", text, re.M)
    if heading is None:
        return ""
    following = re.search(r"^#{1,2}[ \t]", text[heading.end():], re.M)
    end = heading.end() + following.start() if following else len(text)
    return text[heading.end():end]


def record_delivered(text: str, lines: list[str], newline: str) -> str:
    """Append history lines to the end of the `## Delivered` section, creating it at the end when absent."""
    heading = re.search(r"^##[ \t]+Delivered[ \t]*\r?$", text, re.M)
    block = newline.join(lines) + newline
    if heading is None:
        return text.rstrip("\r\n") + newline + newline + "## Delivered" + newline + newline + block
    following = re.search(r"^#{1,2}[ \t]", text[heading.end():], re.M)
    end = heading.end() + following.start() if following else len(text)
    section = text[heading.end():end].rstrip("\r\n")
    separator = "" if section.strip() else newline
    rest = text[end:]
    return text[: heading.end()] + section + newline + separator + block + (newline + rest if rest else "")


def write_text(root: Path, path: Path, text: str) -> None:
    guard(root, path)
    with path.open("w", encoding="utf-8", newline="") as stream:
        stream.write(text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "repair", "locate", "audit", "evidence"))
    parser.add_argument("id", nargs="?", default="")
    parser.add_argument("--root", default="", help="roadmap root (default: devspark.json roadmap.root, else .devspark.work/roadmap)")
    parser.add_argument("--repo-root", default="")
    parser.add_argument("--work-root", action="append", default=[], help="audit: directory of <branch>/work.md records or a glob; repeatable (default: .devspark.work/specs)")
    parser.add_argument("--apply", action="store_true", help="repair: perform the planned mechanical repairs")
    parser.add_argument("--as-of", default=None, help="date to use as today, YYYY-MM-DD: for follow-up review dates and the evidence window")
    parser.add_argument("--since", default=None, help="evidence: start after this commit, or on this date (YYYY-MM-DD)")
    parser.add_argument("--ref", default=None, help="evidence: branch or commit to read (default: the remote's default branch)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        as_of = iso_date(args.as_of)
        if args.as_of is not None and as_of is None:
            raise UsageError(f"--as-of {args.as_of!r} must be a date written YYYY-MM-DD")
        if args.command != "evidence" and (args.since is not None or args.ref is not None):
            raise UsageError("--since and --ref apply only to evidence")
        repo = repository_root(args.repo_root)
        root, source = resolve_root(repo, args.root)
        roadmap = Roadmap(repo, root, source, as_of)
        payload = roadmap.payload(args.command)
        code = 0 if payload["OK"] else 1
        if args.command == "locate":
            reference = args.id.strip()
            identity = reference.lower()
            requested_supporting = not_found = ""
            if identity.endswith(".md"):
                try:
                    requested = roadmap.requested_file(reference)
                except LookupError as error:
                    identity, not_found = "", str(error)
                else:
                    if requested in roadmap.supporting:
                        requested_supporting = display(requested, root)
                        identity = roadmap.supporting[requested]
                    else:
                        identity = next(str(i["id"]) for i in roadmap.items if i["_path"] == requested)
            identity = canonical_id(identity, roadmap.legacy_ids)
            if not identity and not not_found:
                raise UsageError("locate needs a Prospective Spec id, for example ps-001")
            matches = [i for i in payload["ITEMS"] if identity and i["id"] == identity]  # type: ignore[union-attr]
            status = {i["id"]: i["status"] for i in payload["ITEMS"]}  # type: ignore[union-attr]
            item = matches[0] if len(matches) == 1 else None
            payload["ITEM"] = item
            payload["SUPPORTING"] = [
                entry for entry in payload["SUPPORTING"] if entry["id"] == identity  # type: ignore[union-attr]
            ]
            payload["REQUESTED_SUPPORTING"] = requested_supporting
            payload["FOLLOW_UPS"] = [entry for entry in payload["FOLLOW_UPS"] if identity in entry["specs"]]  # type: ignore[union-attr]
            payload["DEPENDENCIES"] = {
                d: status.get(d, roadmap.archived.get(d, "missing")) for d in (item or {}).get("depends_on", [])
            }
            payload["FINDINGS"] = [f for f in payload["FINDINGS"] if item and f["path"] == item["path"]]  # type: ignore[union-attr]
            payload["OK"] = item is not None and not any(f["severity"] == "error" for f in payload["FINDINGS"])  # type: ignore[union-attr]
            code = 0 if payload["OK"] else 1
            if len(matches) > 1:
                payload["ERROR"] = f"{identity} is not unique in this roadmap"
            elif not item:
                payload["ERROR"] = not_found or f"{identity} was not found under {root.as_posix()}"
        elif args.command == "audit":
            audit = roadmap.audit(args.work_root) if roadmap.present else []
            payload["AUDIT"] = audit
            payload["OK"] = not any(f["severity"] == "error" for f in audit)
            code = 0 if payload["OK"] else 1
        elif args.command == "evidence":
            code = 0
            payload["OK"] = True
            if roadmap.present:
                import roadmap_evidence  # only this command needs it

                try:
                    payload.update(roadmap_evidence.collect(roadmap, args.since, args.ref, roadmap.as_of, args.work_root, sys.modules[__name__]))
                except roadmap_evidence.EvidenceError as error:
                    raise UsageError(str(error)) from error
        elif args.command == "repair":
            planned, moves, rewrites, refused = plan_repairs(roadmap) if roadmap.present else ([], {}, {}, [])
            payload["REPAIRS"] = planned
            payload["REFUSED"] = refused
            payload["APPLIED"] = False
            if args.apply and planned:
                apply_repairs(root, moves, rewrites)
                after = Roadmap(repo, root, source, as_of).payload("repair")
                payload.update({k: after[k] for k in ("ITEMS", "FINDINGS", "UNBLOCKED", "NEXT_ID", "OK")})
                payload["APPLIED"] = True
            code = 0 if payload["OK"] else 1
    except UsageError as error:
        payload, code = {"COMMAND": args.command, "OK": False, "ERROR": str(error)}, 2

    if args.json:
        print(json.dumps(payload, separators=(",", ":")))
    else:
        print_report(payload)
    return code


def print_report(payload: dict[str, object]) -> None:
    if "ROADMAP_ROOT" not in payload:
        print(f"roadmap-check: {payload.get('ERROR')}", file=sys.stderr)
        return
    print(f"roadmap {payload['COMMAND']}: {payload['ROADMAP_ROOT']} ({payload['ROOT_SOURCE']}{', external' if payload['EXTERNAL'] else ''})")
    if not payload["PRESENT"]:
        print("  no roadmap at this location (optional; nothing to check)")
        return
    if payload["COMMAND"] == "evidence":
        import roadmap_evidence

        roadmap_evidence.print_evidence(payload)
        return
    print(f"  vision: {payload['VISION_FILE']} ({'present' if payload['VISION_PRESENT'] else 'not established'})")
    auditing = payload["COMMAND"] == "audit"
    for item in [] if auditing else payload["ITEMS"]:  # type: ignore[union-attr]
        print(f"  {item['id'] or '?'} [{item['status'] or '?'}] {item['title']}")
    for entry in [] if auditing else payload["FOLLOW_UPS"]:  # type: ignore[union-attr]
        if entry["status"] not in ("done", "dropped"):
            print(f"  {entry['id']} [{entry['status'] or '?'}] {entry['title']} (review by {entry['review_by'] or '?'}, owner: {entry['owner'] or '?'})")
    for finding in [] if auditing else payload["FINDINGS"]:  # type: ignore[union-attr]
        print(f"  {finding['severity'].upper()} {finding['code']}: {finding['path']} - {finding['message']}")
    for finding in payload.get("AUDIT", []):  # type: ignore[union-attr]
        print(f"  {finding['severity'].upper()} {finding['code']}: {finding['path']} - {finding['message']}")
    for repair in payload.get("REPAIRS", []):  # type: ignore[union-attr]
        detail = f"{repair['from']} -> {repair['to']}" if repair["action"] == "move" else repair["file"]
        print(f"  {'repaired' if payload.get('APPLIED') else 'would repair'} ({repair['action']}): {detail}")
    for refusal in payload.get("REFUSED", []):  # type: ignore[union-attr]
        print(f"  NOT REPAIRED: {refusal}")
    if payload.get("ERROR"):
        print(f"  {payload['ERROR']}")
    if not auditing:
        print(f"  unblocked: {', '.join(payload['UNBLOCKED']) or 'none'}; next id: {payload['NEXT_ID']}")  # type: ignore[arg-type]
    print(f"  result: {'OK' if payload['OK'] else 'NOT OK'}")


if __name__ == "__main__":
    raise SystemExit(main())
