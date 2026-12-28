#!/usr/bin/env python3
# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com
"""Dependency health for /devspark-site-audit: discovery, inventory, and approved checks.

Commands:
  plan   Offline. Discover NuGet, npm and Python projects, read their manifests and lockfiles, and
         list the external operations the outdated and vulnerable checks need, with destination
         and the data each one shares, under a plan id. Prints an approval request.
  run    Executes only the operations of the plan named by --approve-plan, refusing when the
         recomputed plan differs, or none with --decline. Prints the report's dependency section.

Nothing here modifies manifests or lockfiles, installs tools, or restores or updates packages. The
only write is the detail file (default .devspark.work/audit/YYYY-MM-DD_dependencies.json). Stdout
is bounded Markdown, or the bounded digest with --json; the agent never needs raw manifests,
lockfiles, or tool output.
"""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    sys.stderr.write("dependency-health requires Python 3.11 or later\n")
    sys.exit(3)

import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

SCHEMA_VERSION = 1
MAX_PROJECT_ROWS = 50
MAX_FINDINGS = 10
DEFAULT_TIMEOUT = 300
EXCLUDED_DIRS = frozenset({
    "node_modules", ".git", "venv", ".venv", "__pycache__", "dist", "build", ".next", "coverage",
    ".devspark.work", ".archive", "bin", "obj",
})
UNSUPPORTED_MANIFESTS = {
    "go.mod": "go",
    "Cargo.toml": "cargo",
    "Gemfile": "bundler",
    "composer.json": "composer",
    "pom.xml": "maven",
    "build.gradle": "gradle",
    "build.gradle.kts": "gradle",
    "Pipfile": "pipenv",
    "setup.py": "setuptools",
    "setup.cfg": "setuptools",
    "pubspec.yaml": "pub",
    "Package.swift": "swiftpm",
    "mix.exs": "hex",
}
MSBUILD_PROJECTS = (".csproj", ".fsproj", ".vbproj")
REQUIREMENTS_RE = re.compile(r"^requirements.*\.txt$", re.I)
SEVERITY_RANK = {"critical": 0, "high": 1, "moderate": 2, "medium": 2, "low": 3, "info": 4}
CHECKS = ("vulnerable", "outdated")
SECTION_END = "<!-- end of dependency report section -->"


class UsageError(Exception):
    """The request cannot be evaluated; nothing was run."""


# --------------------------------------------------------------------------- discovery


def repo_root_of(start: Path) -> Path:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], cwd=start, capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return start
    return Path(result.stdout.strip()) if result.returncode == 0 and result.stdout.strip() else start


def _excluded(rel: str) -> bool:
    return any(part in EXCLUDED_DIRS for part in PurePosixPath(rel).parts[:-1])


def list_files(scope: Path) -> tuple[list[str], str]:
    """Files under scope as scope-relative POSIX paths, honoring .gitignore when Git is available."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=scope, capture_output=True, timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result is not None and result.returncode == 0:
        names = [n for n in result.stdout.decode("utf-8", "replace").split("\0") if n]
        files = sorted({n for n in names if not _excluded(n) and (scope / n).is_file()})
        return files, "git"
    files = []
    for directory, dirnames, filenames in os.walk(scope):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        base = Path(directory).relative_to(scope).as_posix()
        files.extend(name if base == "." else f"{base}/{name}" for name in filenames)
    return sorted(files), "walk"


# --------------------------------------------------------------------------- parsing helpers


def normalize_python(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_pep508(text: str) -> tuple[str, str] | None:
    """Name and version spec of a PEP 508 requirement; markers, extras and hashes are dropped."""
    text = re.sub(r"\s--hash[= ]\S+", "", text).split(";", 1)[0].strip()
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$", text)
    if not match:
        return None
    return normalize_python(match.group(1)), match.group(3).strip()


def is_exact_pin(spec: str) -> bool:
    return bool(re.fullmatch(r"===?\s*[^*,\s]+", spec))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _read_toml(path: Path) -> dict:
    with path.open("rb") as handle:
        return tomllib.load(handle)


def _join_versions(versions) -> str | None:
    values = sorted({v for v in versions if v})
    return ", ".join(values) if values else None


def new_project(path: str, ecosystem: str, supported: bool = True) -> dict:
    return {
        "path": path,
        "ecosystem": ecosystem,
        "supported": supported,
        "manifests": [],
        "lockfile": None,
        "resolution": {"status": "unresolved", "reason": None},
        "dependencies": [],
        "errors": [],
        "checks": {},
    }


def merge_dependencies(declared: dict, resolved: dict, declared_relationship: dict | None = None) -> list[dict]:
    """declared: name -> spec; resolved: name -> {"versions": set, "direct": bool|None}."""
    entries = []
    for name in sorted(set(declared) | set(resolved)):
        info = resolved.get(name, {})
        if name in declared:
            relationship = (declared_relationship or {}).get(name, "direct")
        elif info.get("direct") is None:
            relationship = "unknown"
        else:
            relationship = "direct" if info.get("direct") else "transitive"
        entries.append({
            "name": name,
            "declared": declared.get(name),
            "resolved": _join_versions(info.get("versions", ())),
            "relationship": relationship,
        })
    return entries


# --------------------------------------------------------------------------- NuGet


def _msbuild_package_references(path: Path) -> list[tuple[str, str | None]]:
    root = ET.parse(path).getroot()
    found = []
    for element in root.iter():
        if _local(element.tag) != "PackageReference" or not element.get("Include"):
            continue
        version = element.get("Version") or element.get("VersionOverride")
        if version is None:
            child = next((c for c in element if _local(c.tag) in ("Version", "VersionOverride")), None)
            version = child.text.strip() if child is not None and child.text else None
        found.append((element.get("Include"), version))
    return found


def _central_versions(path: Path) -> dict[str, str]:
    root = ET.parse(path).getroot()
    return {
        e.get("Include"): e.get("Version")
        for e in root.iter()
        if _local(e.tag) == "PackageVersion" and e.get("Include") and e.get("Version")
    }


def nuget_projects(scope: Path, files: list[str], prefix: str) -> list[dict]:
    props_dirs = {str(PurePosixPath(f).parent) for f in files if PurePosixPath(f).name == "Directory.Packages.props"}
    projects = []
    for rel in files:
        if not rel.endswith(MSBUILD_PROJECTS):
            continue
        project = new_project(prefix + rel, "nuget")
        project["manifests"].append(prefix + rel)
        project_dir = PurePosixPath(rel).parent
        declared: dict[str, str | None] = {}
        resolved: dict[str, dict] = {}
        try:
            references = _msbuild_package_references(scope / rel)
        except (ET.ParseError, OSError) as error:
            project["errors"].append(f"{rel}: unreadable project file ({error})")
            references = []
        central: dict[str, str] = {}
        for candidate in [project_dir, *project_dir.parents]:
            if str(candidate) in props_dirs:
                props = PurePosixPath(candidate) / "Directory.Packages.props"
                project["manifests"].append(prefix + props.as_posix().removeprefix("./"))
                try:
                    central = _central_versions(scope / props)
                except (ET.ParseError, OSError) as error:
                    project["errors"].append(f"{props}: unreadable ({error})")
                break
        for name, version in references:
            declared[name] = version or central.get(name)
        legacy = project_dir / "packages.config"
        if (scope / legacy).is_file():
            project["manifests"].append(prefix + legacy.as_posix().removeprefix("./"))
            project["packages_config"] = True
            try:
                for element in ET.parse(scope / legacy).getroot().iter("package"):
                    if element.get("id"):
                        declared[element.get("id")] = element.get("version")
                        resolved.setdefault(element.get("id"), {"versions": set(), "direct": None})["versions"].add(
                            element.get("version"))
            except (ET.ParseError, OSError) as error:
                project["errors"].append(f"{legacy}: unreadable ({error})")
        lock = project_dir / "packages.lock.json"
        assets = scope / project_dir / "obj" / "project.assets.json"
        project["assets"] = assets.is_file()
        if (scope / lock).is_file():
            project["lockfile"] = prefix + lock.as_posix().removeprefix("./")
            try:
                for framework in _read_json(scope / lock).get("dependencies", {}).values():
                    for name, meta in framework.items():
                        if meta.get("type") == "Project":
                            continue
                        entry = resolved.setdefault(name, {"versions": set(), "direct": False})
                        entry["versions"].add(meta.get("resolved"))
                        entry["direct"] = entry["direct"] or meta.get("type") == "Direct"
                project["resolution"] = {"status": "resolved", "reason": "packages.lock.json"}
            except (ValueError, OSError, AttributeError) as error:
                project["errors"].append(f"{lock}: unreadable ({error})")
        elif project["assets"]:
            try:
                data = _read_json(assets)
                direct = {n.lower() for fw in data.get("project", {}).get("frameworks", {}).values()
                          for n in fw.get("dependencies", {})}
                for target in data.get("targets", {}).values():
                    for key, meta in target.items():
                        if meta.get("type") != "package" or "/" not in key:
                            continue
                        name, version = key.split("/", 1)
                        entry = resolved.setdefault(name, {"versions": set(), "direct": False})
                        entry["versions"].add(version)
                        entry["direct"] = entry["direct"] or name.lower() in direct
                project["resolution"] = {"status": "resolved", "reason": "obj/project.assets.json"}
            except (ValueError, OSError, AttributeError) as error:
                project["errors"].append(f"obj/project.assets.json: unreadable ({error})")
        elif not project.get("packages_config"):
            project["resolution"] = {
                "status": "unresolved",
                "reason": f"no packages.lock.json or obj/project.assets.json; `dotnet restore {prefix + rel}` creates the assets file",
            }
        if project.get("packages_config") and project["resolution"]["status"] == "unresolved":
            project["resolution"] = {"status": "resolved", "reason": "packages.config"}
        # NuGet ids are case-insensitive; report resolved packages under the declared spelling.
        spelling = {name.lower(): name for name in declared}
        canonical: dict[str, dict] = {}
        for name, entry in resolved.items():
            target = canonical.setdefault(spelling.get(name.lower(), name), {"versions": set(), "direct": entry["direct"]})
            target["versions"] |= entry["versions"]
            if entry["direct"] is not None:
                target["direct"] = bool(target["direct"]) or entry["direct"]
        project["dependencies"] = merge_dependencies(declared, canonical)
        projects.append(project)
    return projects


# --------------------------------------------------------------------------- npm


def _npm_declared(manifest: dict) -> dict[str, str]:
    declared = {}
    for field in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        value = manifest.get(field)
        if isinstance(value, dict):
            declared.update({str(k): str(v) for k, v in value.items()})
    return declared


def _workspace_patterns(manifest: dict) -> list[str]:
    value = manifest.get("workspaces")
    if isinstance(value, dict):
        value = value.get("packages")
    return [str(p).strip("/").removeprefix("./") for p in value] if isinstance(value, list) else []


def _workspace_match(path: str, pattern: str) -> bool:
    """npm workspace glob: `*` stays within one path segment; `**` spans segments."""
    parts, wanted = path.split("/"), pattern.split("/")
    if "**" in wanted:
        index = wanted.index("**")
        head, tail = wanted[:index], wanted[index + 1:]
        return (len(parts) >= len(head) + len(tail)
                and all(fnmatch.fnmatchcase(a, b) for a, b in zip(parts, head))
                and all(fnmatch.fnmatchcase(a, b) for a, b in zip(reversed(parts), reversed(tail))))
    return len(parts) == len(wanted) and all(fnmatch.fnmatchcase(a, b) for a, b in zip(parts, wanted))


def npm_projects(scope: Path, files: list[str], prefix: str) -> list[dict]:
    manifests: dict[str, dict | None] = {}
    errors: dict[str, str] = {}
    for rel in files:
        if PurePosixPath(rel).name == "package.json":
            directory = str(PurePosixPath(rel).parent)
            try:
                data = _read_json(scope / rel)
                manifests[directory] = data if isinstance(data, dict) else {}
            except (ValueError, OSError) as error:
                manifests[directory] = None
                errors[directory] = f"{rel}: unreadable ({error})"
    members: dict[str, list[str]] = {}
    member_of: dict[str, str] = {}
    for directory in sorted(manifests, key=lambda d: (d.count("/"), d)):
        if directory in member_of:
            continue
        patterns = _workspace_patterns(manifests[directory] or {})
        for other in manifests:
            if other == directory or other in member_of:
                continue
            if directory == ".":
                relative = other
            elif other.startswith(directory + "/"):
                relative = other[len(directory) + 1:]
            else:
                continue
            if any(_workspace_match(relative, pattern) for pattern in patterns):
                member_of[other] = directory
                members.setdefault(directory, []).append(other)
    projects = []
    for directory, manifest in sorted(manifests.items()):
        if directory in member_of:
            continue
        path = prefix + directory if directory != "." else (prefix.rstrip("/") or ".")
        project = new_project(path, "npm")
        base = PurePosixPath(directory)
        project["manifests"].append(prefix + (base / "package.json").as_posix().removeprefix("./"))
        if directory in errors:
            project["errors"].append(errors[directory])
        declared = _npm_declared(manifest or {})
        for member in sorted(members.get(directory, [])):
            project["manifests"].append(prefix + member + "/package.json")
            if member in errors:
                project["errors"].append(errors[member])
            declared.update({k: v for k, v in _npm_declared(manifests[member] or {}).items() if k not in declared})
        member_names = {str((manifests[m] or {}).get("name")) for m in members.get(directory, [])}
        declared = {k: v for k, v in declared.items() if k not in member_names}
        project["workspaces"] = bool(members.get(directory))
        project["node_modules"] = (scope / base / "node_modules").is_dir()
        resolved: dict[str, dict] = {}
        lock = next((base / n for n in ("package-lock.json", "npm-shrinkwrap.json") if (scope / base / n).is_file()), None)
        other_lock = next((n for n in ("yarn.lock", "pnpm-lock.yaml") if (scope / base / n).is_file()), None)
        if lock is not None:
            project["lockfile"] = prefix + lock.as_posix().removeprefix("./")
            try:
                data = _read_json(scope / lock)
                packages = data.get("packages")
                if int(data.get("lockfileVersion", 1)) < 2 or not isinstance(packages, dict):
                    project["resolution"] = {
                        "status": "unsupported",
                        "reason": f"{lock.name} lockfileVersion 1; regenerate it with npm 7 or later",
                    }
                else:
                    for key, meta in packages.items():
                        if not key or "node_modules/" not in key or meta.get("link"):
                            continue
                        name = meta.get("name") or key.rsplit("node_modules/", 1)[1]
                        top_level = key.count("node_modules/") == 1
                        entry = resolved.setdefault(name, {"versions": set(), "direct": False})
                        entry["versions"].add(meta.get("version"))
                        entry["direct"] = entry["direct"] or (top_level and name in declared)
                    project["resolution"] = {"status": "resolved", "reason": lock.name}
            except (ValueError, OSError, AttributeError, TypeError) as error:
                project["errors"].append(f"{lock}: unreadable ({error})")
        elif other_lock:
            project["lockfile"] = prefix + (base / other_lock).as_posix().removeprefix("./")
            project["resolution"] = {"status": "unsupported", "reason": f"{other_lock} is not supported in this version"}
            project["unsupported_lock"] = other_lock
        else:
            project["resolution"] = {
                "status": "unresolved",
                "reason": "no package-lock.json; `npm install --package-lock-only` creates one",
            }
        project["dependencies"] = merge_dependencies(declared, resolved)
        projects.append(project)
    return projects


# --------------------------------------------------------------------------- Python


def _pyproject_declared(data: dict) -> dict[str, str]:
    declared: dict[str, str] = {}

    def add(requirement) -> None:
        if isinstance(requirement, str):
            parsed = parse_pep508(requirement)
            if parsed:
                declared.setdefault(parsed[0], parsed[1])

    project = data.get("project", {})
    for requirement in project.get("dependencies", []) or []:
        add(requirement)
    for group in (project.get("optional-dependencies") or {}).values():
        for requirement in group or []:
            add(requirement)
    for group in (data.get("dependency-groups") or {}).values():
        for requirement in group or []:
            add(requirement)
    poetry = data.get("tool", {}).get("poetry", {})
    tables = [poetry.get("dependencies", {}), poetry.get("dev-dependencies", {})]
    tables += [g.get("dependencies", {}) for g in (poetry.get("group") or {}).values() if isinstance(g, dict)]
    for table in tables:
        for name, value in (table or {}).items():
            if name.lower() == "python":
                continue
            spec = value if isinstance(value, str) else (value.get("version", "") if isinstance(value, dict) else "")
            declared.setdefault(normalize_python(name), str(spec))
    return declared


def _requirements(path: Path, label: str) -> tuple[dict[str, str], bool, list[str]]:
    declared: dict[str, str] = {}
    pinned = True
    errors = []
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    for number, raw in enumerate(lines, 1):
        line = re.sub(r"(^|\s)#.*$", "", raw).rstrip("\\").strip()
        if not line or line.startswith("-"):
            continue
        parsed = parse_pep508(line)
        if not parsed:
            errors.append(f"{label}:{number}: unsupported requirement line")
            pinned = False
            continue
        declared.setdefault(parsed[0], parsed[1])
        pinned = pinned and is_exact_pin(parsed[1])
    return declared, pinned and bool(declared), errors


def python_projects(scope: Path, files: list[str], prefix: str) -> list[dict]:
    directories: dict[str, dict] = {}
    for rel in files:
        name = PurePosixPath(rel).name
        directory = str(PurePosixPath(rel).parent)
        if name == "pyproject.toml" or REQUIREMENTS_RE.match(name):
            directories.setdefault(directory, {"pyproject": None, "requirements": []})
            if name == "pyproject.toml":
                directories[directory]["pyproject"] = rel
            else:
                directories[directory]["requirements"].append(rel)
    projects = []
    for directory, sources in sorted(directories.items()):
        path = prefix + directory if directory != "." else (prefix.rstrip("/") or ".")
        project = new_project(path, "python")
        declared: dict[str, str] = {}
        relationship: dict[str, str] = {}
        if sources["pyproject"]:
            project["manifests"].append(prefix + sources["pyproject"])
            try:
                declared.update(_pyproject_declared(_read_toml(scope / sources["pyproject"])))
            except (tomllib.TOMLDecodeError, OSError) as error:
                project["errors"].append(f"{sources['pyproject']}: unreadable ({error})")
        requirement_pins: dict[str, str] = {}
        all_pinned = bool(sources["requirements"])
        for rel in sorted(sources["requirements"]):
            project["manifests"].append(prefix + rel)
            try:
                found, pinned, errors = _requirements(scope / rel, prefix + rel)
            except OSError as error:
                project["errors"].append(f"{rel}: unreadable ({error})")
                all_pinned = False
                continue
            project["errors"].extend(errors)
            all_pinned = all_pinned and pinned
            for name, spec in found.items():
                if name not in declared:
                    declared[name] = spec
                    # A fully pinned file is usually compiled output, so its entries may be transitive.
                    relationship[name] = "unknown" if pinned else "direct"
                if pinned:
                    requirement_pins[name] = re.sub(r"^===?\s*", "", spec)
        resolved: dict[str, dict] = {}
        base = PurePosixPath(directory)
        lock = next((base / n for n in ("uv.lock", "poetry.lock") if (scope / base / n).is_file()), None)
        if lock is not None:
            project["lockfile"] = prefix + lock.as_posix().removeprefix("./")
            try:
                for package in _read_toml(scope / lock).get("package", []):
                    source = package.get("source") or {}
                    if isinstance(source, dict) and "." in (source.get("editable"), source.get("virtual")):
                        continue  # the project itself
                    name = normalize_python(str(package.get("name", "")))
                    if name and package.get("version"):
                        entry = resolved.setdefault(name, {"versions": set(), "direct": False})
                        entry["versions"].add(str(package["version"]))
                        entry["direct"] = name in declared
                project["resolution"] = {"status": "resolved", "reason": lock.name}
            except (tomllib.TOMLDecodeError, OSError, AttributeError) as error:
                project["errors"].append(f"{lock}: unreadable ({error})")
        elif all_pinned and requirement_pins:
            for name, version in requirement_pins.items():
                resolved[name] = {"versions": {version}, "direct": None}
            unpinned = [n for n in declared if n not in requirement_pins]
            if unpinned:
                project["resolution"] = {
                    "status": "unresolved",
                    "reason": f"{len(unpinned)} declared dependencies are not in the pinned requirements",
                }
            else:
                project["resolution"] = {"status": "resolved", "reason": "pinned requirements"}
            project["lockfile"] = None
        else:
            project["resolution"] = {
                "status": "unresolved",
                "reason": "no uv.lock, poetry.lock or fully pinned requirements; `uv lock`, `poetry lock` or `pip-compile` creates one",
            }
        project["dependencies"] = merge_dependencies(declared, resolved, relationship)
        projects.append(project)
    return projects


def unsupported_projects(files: list[str], prefix: str) -> list[dict]:
    grouped: dict[tuple[str, str], list[str]] = {}
    for rel in files:
        ecosystem = UNSUPPORTED_MANIFESTS.get(PurePosixPath(rel).name)
        if ecosystem:
            directory = str(PurePosixPath(rel).parent)
            grouped.setdefault((directory, ecosystem), []).append(prefix + rel)
    projects = []
    for (directory, ecosystem), manifests in sorted(grouped.items()):
        path = prefix + directory if directory != "." else (prefix.rstrip("/") or ".")
        project = new_project(path, ecosystem, supported=False)
        project["manifests"] = manifests
        project["resolution"] = {"status": "unsupported", "reason": f"{ecosystem} is not supported"}
        projects.append(project)
    return projects


# --------------------------------------------------------------------------- planning


def _tool_available(tool: str, fixture: dict | None) -> bool:
    if fixture is not None:
        return tool in fixture.get("tools", [])
    return shutil.which(tool) is not None


def _status(status: str, reason: str | None = None, operation: str | None = None) -> dict:
    return {"status": status, "reason": reason, "operation": operation}


def plan_project(project: dict, fixture: dict | None) -> list[dict]:
    """Set offline check statuses and return the operations the project's checks need."""
    operations: list[dict] = []
    if not project["supported"]:
        project["checks"] = {c: _status("unsupported", f"{project['ecosystem']} is not supported") for c in CHECKS}
        return operations
    if not project["dependencies"]:
        reason = "no dependencies declared" if not project["errors"] else "dependencies could not be read"
        status = "not-applicable" if not project["errors"] else "incomplete"
        project["checks"] = {c: _status(status, reason) for c in CHECKS}
        return operations

    def operation(check: str, tool: str, argv: list[str], cwd: str, destination: str, shares: str) -> dict:
        op = {
            "id": f"{tool}-{check}:{project['path']}",
            "project": project["path"],
            "ecosystem": project["ecosystem"],
            "check": check,
            "tool": tool,
            "argv": argv,
            "cwd": cwd,
            "destination": destination,
            "shares": shares,
        }
        operations.append(op)
        return _status("incomplete", "not approved", op["id"])

    checks = {}
    ecosystem = project["ecosystem"]
    if ecosystem == "nuget":
        manifest = project["manifests"][0]
        if project.get("packages_config"):
            checks = {c: _status("unsupported", "packages.config projects are not supported by `dotnet list package`") for c in CHECKS}
        elif not _tool_available("dotnet", fixture):
            checks = {c: _status("incomplete", "dotnet not found on PATH; install the .NET SDK") for c in CHECKS}
        elif not project.get("assets"):
            checks = {c: _status("incomplete", f"requires restore; run `dotnet restore {manifest}`") for c in CHECKS}
        else:
            destination = "NuGet package sources configured for the project (nuget.config)"
            checks["vulnerable"] = operation(
                "vulnerable", "dotnet",
                ["dotnet", "list", manifest, "package", "--vulnerable", "--include-transitive", "--format", "json"],
                ".", destination, "package ids and resolved versions, including transitive packages")
            checks["outdated"] = operation(
                "outdated", "dotnet", ["dotnet", "list", manifest, "package", "--outdated", "--format", "json"],
                ".", destination, "ids of direct packages")
    elif ecosystem == "npm":
        if project.get("unsupported_lock"):
            checks = {c: _status("unsupported", f"{project['unsupported_lock']} is not supported in this version") for c in CHECKS}
        elif not _tool_available("npm", fixture):
            checks = {c: _status("incomplete", "npm not found on PATH; install Node.js") for c in CHECKS}
        else:
            if project["resolution"]["status"] == "resolved":
                checks["vulnerable"] = operation(
                    "vulnerable", "npm", ["npm", "audit", "--json", "--package-lock-only"], project["path"],
                    "audit endpoint of the npm registry configured for the project (.npmrc)",
                    "the dependency tree from the lockfile (package names and versions)")
            else:
                checks["vulnerable"] = _status("incomplete", f"requires a supported lockfile; {project['resolution']['reason']}")
            if project.get("node_modules"):
                argv = ["npm", "outdated", "--json"]
                if project.get("workspaces"):
                    argv += ["--workspaces", "--include-workspace-root"]
                checks["outdated"] = operation(
                    "outdated", "npm", argv, project["path"], "npm registry configured for the project (.npmrc)",
                    "names of direct dependencies")
            else:
                checks["outdated"] = _status("incomplete", f"node_modules not installed; run `npm ci` in {project['path']}")
    elif ecosystem == "python":
        checks["outdated"] = _status("incomplete", "no outdated check for Python that avoids installing packages")
        pinned = [d for d in project["dependencies"] if d["resolved"]]
        if project["resolution"]["status"] != "resolved" or not pinned:
            checks["vulnerable"] = _status("incomplete", f"requires pinned versions; {project['resolution']['reason']}")
        elif not _tool_available("pip-audit", fixture):
            checks["vulnerable"] = _status("incomplete", "pip-audit not found on PATH; install it with `pipx install pip-audit`")
        else:
            source = project["lockfile"] or "pinned requirements"
            checks["vulnerable"] = operation(
                "vulnerable", "pip-audit",
                ["pip-audit", "-r", f"<pinned list from {source}>", "--no-deps", "--disable-pip", "--format", "json",
                 "--progress-spinner", "off"],
                project["path"], "PyPI vulnerability service (pypi.org)", "package names and pinned versions")
    project["checks"] = checks
    return operations


def plan_id_of(operations: list[dict]) -> str:
    canonical = json.dumps(
        [[op["id"], op["argv"], op["destination"], op["shares"]] for op in operations], sort_keys=True
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def inventory_status(projects: list[dict]) -> str:
    if any(p["errors"] or not p["supported"] or (p["dependencies"] and p["resolution"]["status"] != "resolved")
           for p in projects):
        return "inventory-incomplete"
    if not any(p["dependencies"] for p in projects):
        return "no-dependencies-detected"
    return "inventory-complete"


def build_plan(repo: Path, app_root: str | None, fixture: dict | None) -> dict:
    scope = (repo / app_root).resolve() if app_root else repo
    if app_root and (not scope.is_dir() or not scope.is_relative_to(repo.resolve())):
        raise UsageError(f"application root not found inside the repository: {app_root}")
    prefix = "" if scope == repo else scope.relative_to(repo.resolve()).as_posix() + "/"
    files, discovery = list_files(scope)
    projects = (
        nuget_projects(scope, files, prefix)
        + npm_projects(scope, files, prefix)
        + python_projects(scope, files, prefix)
        + unsupported_projects(files, prefix)
    )
    projects.sort(key=lambda p: (p["path"], p["ecosystem"]))
    operations = []
    for project in projects:
        operations.extend(plan_project(project, fixture))
    return {
        "repo": repo,
        "scope": prefix.rstrip("/") or ".",
        "discovery": discovery,
        "projects": projects,
        "operations": operations,
        "plan_id": plan_id_of(operations),
    }


# --------------------------------------------------------------------------- running


def _first_line(text: str) -> str:
    return next((line.strip() for line in (text or "").splitlines() if line.strip()), "")[:200]


def execute(op: dict, plan: dict, fixture: dict | None, timeout: int) -> tuple[int, str, str]:
    if fixture is not None:
        response = fixture.get("responses", {}).get(op["id"])
        if response is None:
            raise RuntimeError("no recorded response in the fixture")
        return int(response.get("returncode", 0)), str(response.get("stdout", "")), str(response.get("stderr", ""))
    argv = list(op["argv"])
    argv[0] = shutil.which(argv[0]) or argv[0]
    temp = None
    if op["tool"] == "pip-audit":
        project = next(p for p in plan["projects"] if (p["path"], p["ecosystem"]) == (op["project"], op["ecosystem"]))
        handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
        with handle:
            for dependency in project["dependencies"]:
                for version in (dependency["resolved"] or "").split(", "):
                    if version:
                        handle.write(f"{dependency['name']}=={version}\n")
        temp = handle.name
        argv[2] = temp
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1", npm_config_update_notifier="false",
               npm_config_fund="false")
    try:
        result = subprocess.run(
            argv, cwd=plan["repo"] / op["cwd"], capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, env=env,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"timed out after {timeout}s") from error
    except OSError as error:
        raise RuntimeError(f"could not start {op['tool']} ({error})") from error
    finally:
        if temp:
            Path(temp).unlink(missing_ok=True)
    return result.returncode, result.stdout, result.stderr


def _parse_json_output(stdout: str, tool: str):
    try:
        return json.loads(stdout) if stdout.strip() else {}
    except ValueError as error:
        raise RuntimeError(f"{tool} returned unreadable output") from error


def _resolved_version(project: dict, name: str) -> str | None:
    key = normalize_python(name) if project["ecosystem"] == "python" else name
    return next((d["resolved"] for d in project["dependencies"] if d["name"] == key), None)


def _is_direct(project: dict, name: str) -> bool | None:
    key = normalize_python(name) if project["ecosystem"] == "python" else name
    relationship = next((d["relationship"] for d in project["dependencies"] if d["name"] == key), "unknown")
    return None if relationship == "unknown" else relationship == "direct"


def finding(kind: str, project: dict, package: str, current, *, latest=None, fixed=None, advisories=None,
            severity="unknown", direct=None) -> dict:
    return {
        "kind": kind,
        "project": project["path"],
        "ecosystem": project["ecosystem"],
        "package": package,
        "current": current,
        "latest": latest,
        "fixed": fixed,
        "advisories": [a for a in (advisories or []) if a],
        "severity": (severity or "unknown").lower(),
        "direct": direct,
    }


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def interpret(op: dict, project: dict, returncode: int, stdout: str, stderr: str) -> tuple[dict, list[dict]]:
    """Normalize one tool result into a check status and findings; never reports clean on doubt."""
    tool, check = op["tool"], op["check"]
    findings: list[dict] = []
    partial = 0
    if tool == "dotnet":
        if returncode != 0:
            raise RuntimeError(f"dotnet exited {returncode}: {_first_line(stderr) or _first_line(stdout)}")
        data = _parse_json_output(stdout, tool)
        problems = [p for p in data.get("problems", []) if str(p.get("level", "")).lower() == "error"]
        if problems:
            raise RuntimeError(f"dotnet reported: {_first_line(problems[0].get('text', ''))}")
        seen = set()
        for proj in data.get("projects", []):
            for framework in proj.get("frameworks", []) or []:
                packages = [(p, True) for p in framework.get("topLevelPackages", []) or []]
                packages += [(p, False) for p in framework.get("transitivePackages", []) or []]
                for package, direct in packages:
                    name, current = package.get("id"), package.get("resolvedVersion")
                    if check == "vulnerable":
                        for vulnerability in package.get("vulnerabilities", []) or []:
                            key = (name, current, vulnerability.get("advisoryurl"))
                            if key not in seen:
                                seen.add(key)
                                findings.append(finding("vulnerable", project, name, current,
                                                        advisories=[vulnerability.get("advisoryurl")],
                                                        severity=vulnerability.get("severity"), direct=direct))
                    else:
                        latest = package.get("latestVersion")
                        if latest and not re.search(r"\d", str(latest)):
                            partial += 1
                        elif latest and latest != current and (name, current) not in seen:
                            seen.add((name, current))
                            findings.append(finding("outdated", project, name, current, latest=latest, direct=direct))
    elif tool == "npm":
        if returncode not in (0, 1):
            raise RuntimeError(f"npm exited {returncode}: {_first_line(stderr)}")
        data = _parse_json_output(stdout, tool)
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            raise RuntimeError(f"npm reported: {_first_line(data['error'].get('summary', ''))}")
        if returncode == 1 and not stdout.strip():
            raise RuntimeError(f"npm exited 1 without output: {_first_line(stderr)}")
        if check == "vulnerable":
            for name, info in sorted((data.get("vulnerabilities") or {}).items()):
                advisories = [v.get("url") or v.get("title") for v in info.get("via", []) if isinstance(v, dict)]
                via = [v for v in info.get("via", []) if isinstance(v, str)]
                if not any(advisories) and via:
                    advisories = [f"via {', '.join(via[:3])}"]
                fix = info.get("fixAvailable")
                fixed = (f"{fix.get('name')}@{fix.get('version')}" if isinstance(fix, dict)
                         else "available via `npm audit fix`" if fix is True else None)
                findings.append(finding("vulnerable", project, name, _resolved_version(project, name), fixed=fixed,
                                        advisories=advisories, severity=info.get("severity"),
                                        direct=info.get("isDirect")))
        else:
            for name, info in sorted(data.items()):
                for entry in info if isinstance(info, list) else [info]:
                    current, latest = entry.get("current"), entry.get("latest")
                    if not current:
                        partial += 1
                    elif latest and latest != current:
                        findings.append(finding("outdated", project, name, current, latest=latest, direct=True))
    elif tool == "pip-audit":
        if returncode not in (0, 1):
            raise RuntimeError(f"pip-audit exited {returncode}: {_first_line(stderr)}")
        data = _parse_json_output(stdout, tool)
        dependencies = data.get("dependencies", []) if isinstance(data, dict) else data
        if returncode == 1 and not dependencies:
            raise RuntimeError(f"pip-audit exited 1: {_first_line(stderr)}")
        seen = set()
        for dependency in dependencies or []:
            if dependency.get("skip_reason"):
                partial += 1
                continue
            for vulnerability in dependency.get("vulns", []) or []:
                key = (dependency.get("name"), dependency.get("version"), vulnerability.get("id"))
                if key in seen:
                    continue
                seen.add(key)
                fixes = sorted(vulnerability.get("fix_versions") or [], key=version_key)
                findings.append(finding("vulnerable", project, dependency.get("name"), dependency.get("version"),
                                        fixed=fixes[0] if fixes else None, advisories=[vulnerability.get("id")],
                                        direct=_is_direct(project, str(dependency.get("name")))))
    if partial:
        return _status("incomplete", f"partial result: {_count(partial, 'package')} could not be checked",
                       op["id"]), findings
    if findings:
        packages = len({(f["package"], f["current"]) for f in findings})
        return _status("findings", f"{_count(packages, check + ' package')}", op["id"]), findings
    return _status("clean", None, op["id"]), findings


def run_operations(plan: dict, fixture: dict | None, timeout: int) -> tuple[list[dict], list[dict]]:
    projects = {(p["path"], p["ecosystem"]): p for p in plan["projects"]}
    findings: list[dict] = []
    results = []
    for op in plan["operations"]:
        project = projects[(op["project"], op["ecosystem"])]
        try:
            returncode, stdout, stderr = execute(op, plan, fixture, timeout)
            status, found = interpret(op, project, returncode, stdout, stderr)
        except RuntimeError as error:
            status, found = _status("incomplete", str(error), op["id"]), []
        project["checks"][op["check"]] = status
        findings.extend(found)
        results.append({"id": op["id"], "status": status["status"], "reason": status["reason"]})
    return results, findings


def version_key(version) -> tuple:
    return tuple(int(part) for part in re.findall(r"\d+", str(version or "")))


def merge_findings(findings: list[dict]) -> list[dict]:
    """One vulnerable finding per project/package/version: worst severity, all advisories, highest fix."""
    merged: dict[tuple, dict] = {}
    result = []
    for item in findings:
        if item["kind"] != "vulnerable":
            result.append(item)
            continue
        key = (item["project"], item["ecosystem"], item["package"], item["current"])
        existing = merged.get(key)
        if existing is None:
            merged[key] = item
            result.append(item)
            continue
        if SEVERITY_RANK.get(item["severity"], 5) < SEVERITY_RANK.get(existing["severity"], 5):
            existing["severity"] = item["severity"]
        existing["advisories"] += [a for a in item["advisories"] if a not in existing["advisories"]]
        if item["fixed"] and (not existing["fixed"] or version_key(item["fixed"]) > version_key(existing["fixed"])):
            existing["fixed"] = item["fixed"]
        existing["direct"] = existing["direct"] or item["direct"]
    for item in result:
        advisories = item["advisories"]
        item["advisory"] = (", ".join(advisories[:3]) + (f" (+{len(advisories) - 3})" if len(advisories) > 3 else "")
                            if advisories else None)
    return result


def rank_findings(findings: list[dict]) -> list[dict]:
    ordered = sorted(merge_findings(findings), key=lambda f: (
        0 if f["kind"] == "vulnerable" else 1,
        SEVERITY_RANK.get(f["severity"], 5),
        0 if f["direct"] else 1,
        f["project"], str(f["package"]), str(f["current"]),
    ))
    for index, item in enumerate(ordered, 1):
        item["id"] = f"DEP{index}"
    return ordered


# --------------------------------------------------------------------------- output


def totals_of(projects: list[dict], findings: list[dict]) -> dict:
    ecosystems: dict[str, int] = {}
    relationships = {"direct": 0, "transitive": 0, "unknown": 0}
    checks = {s: 0 for s in ("clean", "findings", "incomplete", "unsupported", "not-applicable")}
    for project in projects:
        ecosystems[project["ecosystem"]] = ecosystems.get(project["ecosystem"], 0) + 1
        for dependency in project["dependencies"]:
            relationships[dependency["relationship"]] += 1
        for check in project["checks"].values():
            checks[check["status"]] += 1
    return {
        "projects": len(projects),
        "ecosystems": dict(sorted(ecosystems.items())),
        "dependencies": sum(relationships.values()),
        "relationships": relationships,
        "checks": checks,
        "findings": {k: sum(1 for f in findings if f["kind"] == k) for k in CHECKS},
    }


def _row(project: dict) -> dict:
    return {
        "path": project["path"],
        "ecosystem": project["ecosystem"],
        "dependencies": len(project["dependencies"]),
        "resolution": project["resolution"],
        "errors": project["errors"][:3],
        "checks": {c: {k: v for k, v in project["checks"][c].items() if k != "operation"} for c in CHECKS},
    }


def digest_of(plan: dict, mode: str, findings: list[dict], detail_path: str | None, fixture: bool) -> dict:
    projects = plan["projects"]
    digest = {
        "schema_version": SCHEMA_VERSION,
        "mode": mode,
        "scope": plan["scope"],
        "discovery": plan["discovery"],
        "plan_id": plan["plan_id"],
        "inventory_status": inventory_status(projects),
        "totals": totals_of(projects, findings),
        "projects": [_row(p) for p in projects[:MAX_PROJECT_ROWS]],
        "projects_omitted": max(0, len(projects) - MAX_PROJECT_ROWS),
        "findings": [{k: v for k, v in f.items() if k != "advisories"} for f in findings[:MAX_FINDINGS]],
        "findings_omitted": max(0, len(findings) - MAX_FINDINGS),
        "detail_path": detail_path,
    }
    if mode == "plan":
        digest["operations"] = [
            {k: op[k] for k in ("id", "check", "project", "argv", "destination", "shares")} for op in plan["operations"]
        ]
    if fixture:
        digest["fixture_mode"] = True
    return digest


def _cell(check: dict) -> str:
    text = check["status"]
    return f"{text}: {check['reason']}" if check.get("reason") and check["status"] != "clean" else text


def _escape(value) -> str:
    return str(value if value is not None else "—").replace("|", "\\|").replace("\n", " ")


def _coverage_lines(digest: dict) -> list[str]:
    totals = digest["totals"]
    eco = ", ".join(f"{k} {v}" for k, v in totals["ecosystems"].items()) or "none"
    rel = totals["relationships"]
    checks = totals["checks"]
    lines = [
        f"**Inventory**: {digest['inventory_status']} — {totals['projects']} projects ({eco}); "
        f"{totals['dependencies']} dependencies ({rel['direct']} direct, {rel['transitive']} transitive, "
        f"{rel['unknown']} relationship unknown)",
        "",
        f"**Checks**: {checks['clean']} clean, {checks['findings']} with findings, {checks['incomplete']} incomplete, "
        f"{checks['unsupported']} unsupported, {checks['not-applicable']} not applicable",
        "",
    ]
    if not digest["projects"]:
        return lines + ["No dependency manifests were found in scope.", ""]
    lines += ["| Project | Ecosystem | Dependencies | Resolution | Vulnerable | Outdated |", "|---|---|---|---|---|---|"]
    for row in digest["projects"]:
        resolution = row["resolution"]["status"] + (f" ({row['resolution']['reason']})" if row["resolution"]["reason"] else "")
        lines.append(
            f"| `{row['path']}` | {row['ecosystem']} | {row['dependencies']} | {_escape(resolution)} | "
            f"{_escape(_cell(row['checks']['vulnerable']))} | {_escape(_cell(row['checks']['outdated']))} |"
        )
    if digest["projects_omitted"]:
        lines.append(f"\n{digest['projects_omitted']} more projects are listed in the detail file.")
    errors = [f"`{row['path']}`: {e}" for row in digest["projects"] for e in row["errors"]]
    if errors:
        lines += ["", "**Inventory errors**:", ""] + [f"- {_escape(e)}" for e in errors]
    return lines + [""]


def render_markdown(digest: dict, mode: str) -> str:
    if mode == "plan":
        lines = ["## Dependency checks awaiting approval", ""]
        lines += _coverage_lines(digest)
        operations = digest["operations"]
        if operations:
            lines += [
                "These checks contact external services. Nothing is installed, restored or updated.", "",
                "| Operation | Command | Destination | Shares |", "|---|---|---|---|",
            ]
            for op in operations:
                lines.append(f"| `{op['id']}` | `{_escape(' '.join(op['argv']))}` | {_escape(op['destination'])} | "
                             f"{_escape(op['shares'])} |")
            lines += ["", f"Approve: rerun this script with `run --approve-plan {digest['plan_id']}`",
                      "Decline: rerun this script with `run --decline`"]
        else:
            lines += ["No external checks are needed.", "",
                      f"Continue: rerun this script with `run --approve-plan {digest['plan_id']}`"]
        return "\n".join(lines) + "\n"
    lines = ["## Package/Dependency Analysis", ""] + _coverage_lines(digest)
    found = digest["totals"]["findings"]
    lines.append(f"**Findings**: {found['vulnerable']} vulnerable, {found['outdated']} outdated."
                 + (f" Full inventory and findings: `{digest['detail_path']}`." if digest["detail_path"] else ""))
    lines += ["", SECTION_END, ""]
    if digest["findings"]:
        lines += [
            "Finding candidates — rank them with the audit's other findings; not part of the section above:", "",
            "| ID | Kind | Severity | Project | Package | Current | Latest/Fixed | Advisory | Direct |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for item in digest["findings"]:
            direct = "unknown" if item["direct"] is None else ("yes" if item["direct"] else "no")
            lines.append(
                f"| {item['id']} | {item['kind']} | {item['severity']} | `{item['project']}` | {_escape(item['package'])} | "
                f"{_escape(item['current'])} | {_escape(item['latest'] or item['fixed'])} | {_escape(item['advisory'])} | {direct} |"
            )
        if digest["findings_omitted"]:
            lines.append(f"\n{digest['findings_omitted']} more findings are in the detail file.")
    return "\n".join(lines) + "\n"


def write_detail(path: Path, plan: dict, mode: str, findings: list[dict], results: list[dict]) -> None:
    def project_detail(project: dict) -> dict:
        return {k: v for k, v in project.items() if k not in ("assets", "node_modules", "unsupported_lock")}

    detail = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "mode": mode,
        "scope": plan["scope"],
        "plan_id": plan["plan_id"],
        "inventory_status": inventory_status(plan["projects"]),
        "projects": [project_detail(p) for p in plan["projects"]],
        "operations": plan["operations"],
        "results": results,
        "findings": findings,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(detail, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- CLI


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="dependency-health", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "run"):
        command = sub.add_parser(name)
        command.add_argument("--repo-root", default=None, help="repository root (default: Git top level of cwd)")
        command.add_argument("--app-root", default=None, help="limit discovery to this repository-relative directory")
        command.add_argument("--json", action="store_true", help="print the bounded digest as JSON")
        command.add_argument("--detail-path", default=None, help="detail file (default: .devspark.work/audit/YYYY-MM-DD_dependencies.json)")
        command.add_argument("--no-detail", action="store_true", help="do not write the detail file")
        command.add_argument("--fixture", default=None, help="recorded tool availability and responses (tests only)")
        if name == "run":
            approval = command.add_mutually_exclusive_group(required=True)
            approval.add_argument("--approve-plan", default=None, help="plan id the developer approved")
            approval.add_argument("--decline", action="store_true", help="run no external checks")
            command.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="seconds per operation")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    try:
        repo = Path(args.repo_root).resolve() if args.repo_root else repo_root_of(Path.cwd()).resolve()
        if not repo.is_dir():
            raise UsageError(f"repository root not found: {args.repo_root}")
        fixture = None
        if args.fixture:
            try:
                fixture = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
            except (OSError, ValueError) as error:
                raise UsageError(f"fixture unreadable: {error}") from error
        plan = build_plan(repo, args.app_root, fixture)
        findings: list[dict] = []
        results: list[dict] = []
        if args.command == "run":
            if args.approve_plan and args.approve_plan != plan["plan_id"]:
                raise UsageError(
                    f"plan changed since approval (approved {args.approve_plan}, now {plan['plan_id']}); "
                    "run plan again and ask for approval of the new plan"
                )
            if args.approve_plan:
                results, findings = run_operations(plan, fixture, args.timeout)
            else:
                for project in plan["projects"]:
                    for check in project["checks"].values():
                        if check["reason"] == "not approved":
                            check["reason"] = "approval declined"
            findings = rank_findings(findings)
    except UsageError as error:
        sys.stderr.write(f"dependency-health: {error}\n")
        return 2
    detail = None
    if not args.no_detail:
        detail_path = Path(args.detail_path) if args.detail_path else (
            repo / ".devspark.work" / "audit" / f"{datetime.date.today().isoformat()}_dependencies.json")
        detail_path = detail_path if detail_path.is_absolute() else repo / detail_path
        write_detail(detail_path, plan, args.command, findings, results)
        detail = detail_path.relative_to(repo).as_posix() if detail_path.is_relative_to(repo) else str(detail_path)
    digest = digest_of(plan, args.command, findings, detail, fixture is not None)
    if args.json:
        sys.stdout.write(json.dumps(digest, indent=2) + "\n")
    else:
        sys.stdout.write(render_markdown(digest, args.command))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
