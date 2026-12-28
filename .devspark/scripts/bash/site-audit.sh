#!/usr/bin/env bash
# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com
# Site Audit Pre-Scan Script
# Gathers codebase data as JSON for LLM context efficiency

set -e

# Source common functions
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

# Multi-app support
parse_app_context "$@" 2>/dev/null || true
if [[ -n "${DEVSPARK_APP_ID:-}" || "${DEVSPARK_REPO_SCOPE:-false}" == "true" ]]; then
    resolve_app_scope 2>/dev/null || true
    print_scope_summary >&2
fi

# Default values
SCOPE="full"
OUTPUT_FORMAT="json"
FULL_INVENTORY=false
SAMPLE_LIMIT=25
LARGE_FILE_LIMIT=20
PATTERN_SAMPLE_LIMIT=25

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --scope=*)
            SCOPE="${1#*=}"
            shift
            ;;
        --json)
            OUTPUT_FORMAT="json"
            shift
            ;;
        --summary)
            OUTPUT_FORMAT="summary"
            shift
            ;;
        --full-inventory|--include-full-inventory)
            FULL_INVENTORY=true
            shift
            ;;
        --sample-limit=*)
            SAMPLE_LIMIT="${1#*=}"
            shift
            ;;
        --large-file-limit=*)
            LARGE_FILE_LIMIT="${1#*=}"
            shift
            ;;
        --pattern-sample-limit=*)
            PATTERN_SAMPLE_LIMIT="${1#*=}"
            shift
            ;;
        *)
            shift
            ;;
    esac
done

# Guardrails to avoid huge pre-scan payloads on large repositories
[[ "$SAMPLE_LIMIT" =~ ^[1-9][0-9]*$ ]] || SAMPLE_LIMIT=25
[[ "$LARGE_FILE_LIMIT" =~ ^[1-9][0-9]*$ ]] || LARGE_FILE_LIMIT=20
[[ "$PATTERN_SAMPLE_LIMIT" =~ ^[1-9][0-9]*$ ]] || PATTERN_SAMPLE_LIMIT=25

# Validate scope
case $SCOPE in
    full|constitution|packages|quality|unused|duplicate|comments|evidence|knowledge)
        ;;
    *)
        echo "Invalid scope: $SCOPE" >&2
        echo "Valid options: full, constitution, packages, quality, unused, duplicate, comments, evidence, knowledge" >&2
        exit 1
        ;;
esac

REPO_ROOT=$(get_repo_root)
CONSTITUTION_PATH="$REPO_ROOT/.knowledge/governance/constitution.md"
AUDIT_DIR=".devspark.work/audit"

WORK_DIR=$(mktemp -d)
trap 'rm -rf "$WORK_DIR"' EXIT

# Print stdin lines as a JSON array of strings, at most $1 (0 means all).
json_lines() {
    awk -v limit="$1" '
        function esc(v) { gsub(/\\/, "\\\\", v); gsub(/"/, "\\\"", v); gsub(/[[:cntrl:]]/, " ", v); return v }
        limit > 0 && NR > limit { next }
        { printf "%s\"%s\"", (NR > 1 ? ", " : "["), esc($0) }
        END { print (NR ? "]" : "[]") }'
}

# Drop bytes that are not UTF-8, so a file in another encoding cannot make the JSON unreadable.
utf8_only() {
    if command -v iconv >/dev/null 2>&1; then
        iconv -c -f UTF-8 -t UTF-8 2>/dev/null || true
    else
        cat
    fi
}

json_string_or_null() {
    if [[ -n "$1" ]]; then printf '%s\n' "$1" | json_lines 1 | sed 's/^\[//; s/\]$//'; else echo null; fi
}

# Check constitution
CONSTITUTION_EXISTS="false"
CONSTITUTION_VERSION=""
CONSTITUTION_PRINCIPLES="[]"

if [[ -f "$CONSTITUTION_PATH" ]]; then
    CONSTITUTION_EXISTS="true"
    # Extract version if present
    CONSTITUTION_VERSION=$(sed -nE 's/.*\*\*Version\*\*:[[:space:]]*([^[:space:]|]+).*/\1/p' "$CONSTITUTION_PATH" | sed -n '1p')
    # Extract principles (### headers)
    CONSTITUTION_PRINCIPLES=$(tr -d '\r' < "$CONSTITUTION_PATH" | sed -nE 's/^###[[:space:]]+(.*[^[:space:]])[[:space:]]*$/\1/p' | json_lines 0)
fi

# DevSpark version stamp
STAMP_EXISTS=false
STAMP_VERSION=""
STAMP_DATE=""
STAMP_METHOD=""
STAMP_PATH="$REPO_ROOT/.devspark/VERSION"
if [[ -f "$STAMP_PATH" ]]; then
    STAMP_EXISTS=true
    stamp_field() { tr -d '\r' < "$STAMP_PATH" | sed -nE "s/^$1:[[:space:]]*(.*[^[:space:]])[[:space:]]*$/\1/p" | sed -n '1p'; }
    STAMP_VERSION=$(stamp_field version)
    STAMP_DATE=$(stamp_field installed)
    STAMP_METHOD=$(stamp_field method)
fi

# Categorize every file outside dependency, build and work folders. These rules, their order and
# the sort order match the PowerShell twin.
FILES_TSV="$WORK_DIR/files.tsv"
(cd "$REPO_ROOT" && find . -type d \( -iname node_modules -o -iname venv -o -iname .venv -o -iname __pycache__ \
    -o -iname .git -o -iname .vs -o -iname .idea -o -iname dist -o -iname build -o -iname bin -o -iname obj \
    -o -iname .next -o -iname coverage -o -iname .pytest_cache -o -iname .mypy_cache -o -iname .tox -o -iname eggs \
    -o -iname .egg-info -o -iname .genreleases -o -iname .devspark.work -o -iname .archive \) -prune \
    -o -type f -print 2>/dev/null || true) | sed 's|^\./||' | LC_ALL=C sort | awk -v OFS='\t' '
    {
        path = tolower($0); name = path; sub(/.*\//, "", name)
        ext = ""; if (match(name, /\.[^.]*$/)) ext = substr(name, RSTART)
        if (name ~ /\.min\.(js|css)$/ || ext == ".map") next
        if (path ~ /(^|\/)tests?\// || name ~ /(_test|\.test|_spec|\.spec)\./ || name ~ /^test_/) category = "tests"
        else if (ext ~ /^\.(py|ts|tsx|js|jsx|cs|java|go|rs|rb|php)$/) category = "source"
        else if (path ~ /(^|\/)\.github\/workflows\// || name ~ /^dockerfile/ || name == "makefile" || ext ~ /^\.(gradle|maven)$/) category = "build"
        else if (ext ~ /^\.(json|yaml|yml|toml|ini|cfg)$/ || name ~ /^\.env/ || name ~ /rc$/) category = "config"
        else if (ext ~ /^\.(md|rst|txt|adoc)$/) category = "documentation"
        else if (ext ~ /^\.(sh|ps1|bash|bat|cmd)$/) category = "scripts"
        else next
        print category, $0
    }' > "$FILES_TSV"

# .csproj is in no category, so it is listed separately for package detection.
(cd "$REPO_ROOT" && find . -type d \( -iname node_modules -o -iname .git -o -iname bin -o -iname obj -o -iname .devspark.work -o -iname .archive \) -prune \
    -o -type f -iname '*.csproj' -print 2>/dev/null || true) | LC_ALL=C sort > "$WORK_DIR/csproj.txt"

files_in() { awk -F '\t' -v category="$1" '$1 == category { print substr($0, length($1) + 2) }' "$FILES_TSV"; }
count_in() { files_in "$1" | wc -l | tr -d ' '; }

SOURCE_LIST="$WORK_DIR/source.txt"
files_in source > "$SOURCE_LIST"
SOURCE_COUNT=$(count_in source)
TEST_COUNT=$(count_in tests)
CONFIG_COUNT=$(count_in config)
DOC_COUNT=$(count_in documentation)
SCRIPT_COUNT=$(count_in scripts)
BUILD_COUNT=$(count_in build)

# JSON members listing each category, at most $1 files per category (0 means all).
category_members() {
    local category
    for category in source config documentation tests scripts build; do
        printf '    "%s": %s,\n' "$category" "$(files_in "$category" | json_lines "$1")"
    done
}

# Detect package manager
PACKAGE_MANAGER=""
PACKAGE_MANIFEST=""
PACKAGE_LOCKFILE=""

# Later ecosystems win, as in the PowerShell twin.
if [[ -f "$REPO_ROOT/pyproject.toml" ]]; then
    PACKAGE_MANAGER="pip"
    PACKAGE_MANIFEST="pyproject.toml"
elif [[ -f "$REPO_ROOT/requirements.txt" ]]; then
    PACKAGE_MANAGER="pip"
    PACKAGE_MANIFEST="requirements.txt"
fi
if [[ -f "$REPO_ROOT/package.json" ]]; then
    PACKAGE_MANAGER="npm"
    PACKAGE_MANIFEST="package.json"
    for lock in package-lock.json yarn.lock pnpm-lock.yaml; do
        if [[ -f "$REPO_ROOT/$lock" ]]; then
            PACKAGE_LOCKFILE="$lock"
            break
        fi
    done
fi
if [[ -f "$REPO_ROOT/go.mod" ]]; then
    PACKAGE_MANAGER="go"
    PACKAGE_MANIFEST="go.mod"
    PACKAGE_LOCKFILE="go.sum"
fi
if [[ -f "$REPO_ROOT/Cargo.toml" ]]; then
    PACKAGE_MANAGER="cargo"
    PACKAGE_MANIFEST="Cargo.toml"
    PACKAGE_LOCKFILE="Cargo.lock"
fi
CSPROJ=$(sed -n '1p' "$WORK_DIR/csproj.txt")
if [[ -n "$CSPROJ" ]]; then
    PACKAGE_MANAGER="nuget"
    PACKAGE_MANIFEST="${CSPROJ##*/}"
fi

# Dependency health plan (offline): inventory, coverage and the external checks awaiting approval
DEPENDENCY_HEALTH_JSON="null"
DEPENDENCY_HEALTH_SUMMARY=""
if [[ "$SCOPE" == "full" || "$SCOPE" == "packages" ]]; then
    DH_ENGINE="$SCRIPT_DIR/../dependency-health.py"
    DH_PYTHON=$(command -v python3 || command -v python || true)
    DH_REASON=""
    if [[ ! -f "$DH_ENGINE" ]]; then
        DH_REASON="dependency-health engine not found"
    elif [[ -z "$DH_PYTHON" ]]; then
        DH_REASON="Python 3.11+ unavailable"
    else
        DH_ARGS=(plan --json --no-detail --repo-root "$REPO_ROOT")
        if [[ "${DEVSPARK_SCOPE:-}" == "single-app" && -n "${DEVSPARK_DOC_ROOT:-}" ]]; then
            DH_APP_ROOT="${DEVSPARK_DOC_ROOT%/.devspark.work}"
            DH_APP_ROOT="${DH_APP_ROOT#"$REPO_ROOT"/}"
            if [[ -n "$DH_APP_ROOT" && "$DH_APP_ROOT" != "$REPO_ROOT" ]]; then
                DH_ARGS+=(--app-root "$DH_APP_ROOT")
            fi
        fi
        DH_STATUS=0
        DH_PLAN=$("$DH_PYTHON" "$DH_ENGINE" ${DH_ARGS[@]+"${DH_ARGS[@]}"} 2>/dev/null) || DH_STATUS=$?
        if [[ "$DH_STATUS" -eq 0 && -n "$DH_PLAN" ]]; then
            DEPENDENCY_HEALTH_JSON="{ \"available\": true, \"reason\": null, \"plan\": $DH_PLAN }"
            DEPENDENCY_HEALTH_SUMMARY=$(printf '%s' "$DH_PLAN" | "$DH_PYTHON" -c 'import json,sys; d=json.load(sys.stdin); print("%s, %d projects, %d checks awaiting approval (plan %s)" % (d["inventory_status"], d["totals"]["projects"], len(d["operations"]), d["plan_id"]))' 2>/dev/null || true)
        elif [[ "$DH_STATUS" -eq 3 ]]; then
            DH_REASON="Python 3.11+ unavailable"
        else
            DH_REASON="dependency-health exited $DH_STATUS"
        fi
    fi
    if [[ -n "$DH_REASON" ]]; then
        DEPENDENCY_HEALTH_JSON="{ \"available\": false, \"reason\": \"$DH_REASON\", \"plan\": null }"
        DEPENDENCY_HEALTH_SUMMARY="unavailable ($DH_REASON)"
    fi
fi

# Code metrics over every source file
METRICS_JSON=""
TOTAL_LINES=0
AVG_LINES=0
LARGE_FILES_TOTAL=0
if [[ "$SCOPE" == "full" || "$SCOPE" == "quality" ]]; then
    LARGE_LIMIT_ARG="$LARGE_FILE_LIMIT"
    [[ "$FULL_INVENTORY" == true ]] && LARGE_LIMIT_ARG=0
    # The ./ prefix keeps awk from reading a name containing "=" as a variable assignment.
    (cd "$REPO_ROOT" && sed 's|^|./|' "$SOURCE_LIST" | tr '\n' '\0' | xargs -0 awk '
        FNR == 1 { if (file != "") print lines "\t" substr(file, 3); file = FILENAME }
        { lines = FNR }
        END { if (file != "") print lines "\t" substr(file, 3) }' /dev/null 2>/dev/null || true) > "$WORK_DIR/lines.tsv"
    METRICS_JSON=$(awk -F '\t' -v limit="$LARGE_LIMIT_ARG" '
        function esc(v) { gsub(/\\/, "\\\\", v); gsub(/"/, "\\\"", v); return v }
        NR == FNR { count[$2] = $1; next }
        {
            file = $0; n = count[file] + 0; files++; total += n
            name = tolower(file); sub(/.*\//, "", name); ext = substr(name, match(name, /\.[^.]*$/))
            if (!(ext in by_files)) order[++exts] = ext
            by_files[ext]++; by_lines[ext] += n
            if (n > max) { max = n; max_file = file }
            if (n > 500 && (++large <= limit || limit == 0))
                list = list (list == "" ? "" : ", ") "{\"file\": \"" esc(file) "\", \"lines\": " n "}"
        }
        END {
            for (i = 1; i <= exts; i++) {
                sep = i > 1 ? ", " : ""
                fj = fj sep "\"" order[i] "\": " by_files[order[i]]
                lj = lj sep "\"" order[i] "\": " by_lines[order[i]]
            }
            printf "{\"total_files\": %d, \"total_lines\": %d, \"avg_lines_per_file\": %.1f, ", files, total, (files ? total / files : 0)
            printf "\"max_lines\": %d, \"max_lines_file\": %s, ", max, (max_file == "" ? "null" : "\"" esc(max_file) "\"")
            printf "\"files_by_extension\": {%s}, \"lines_by_extension\": {%s}, ", fj, lj
            printf "\"large_files_total\": %d, \"large_files\": [%s]}\n", large, list
        }' "$WORK_DIR/lines.tsv" "$SOURCE_LIST")
    metric() { printf '%s\n' "$METRICS_JSON" | sed -E "s/.*\"$1\": ([0-9.]+).*/\1/"; }
    TOTAL_LINES=$(metric total_lines)
    AVG_LINES=$(metric avg_lines_per_file)
    LARGE_FILES_TOTAL=$(metric large_files_total)
fi

# Pattern detection over the first 100 source files. Locations only: the matched text of a
# possible secret is never printed.
PATTERNS_JSON=""
SECRET_COUNT=0
INSECURE_COUNT=0
TODO_COUNT=0
if [[ "$SCOPE" =~ ^(full|constitution|quality|unused|comments)$ ]]; then
    PATTERN_LIMIT_ARG="$PATTERN_SAMPLE_LIMIT"
    [[ "$FULL_INVENTORY" == true ]] && PATTERN_LIMIT_ARG=0
    (cd "$REPO_ROOT" && sed -n '1,100p' "$SOURCE_LIST" | sed 's|^|./|' | tr '\n' '\0' | LC_ALL=C xargs -0 awk -v scope="$SCOPE" -v OFS='\t' '
        # 1 when a match of prefix is followed by at least min characters of class and a closing quote.
        function quoted(text, prefix, class, min) {
            while (match(text, prefix "[[:space:]]*[=:][[:space:]]*[\"\047]")) {
                text = substr(text, RSTART + RLENGTH)
                if (match(text, "^" class "+") && RLENGTH >= min && substr(text, RLENGTH + 1, 1) ~ /["\047]/) return 1
            }
            return 0
        }
        { sub(/\r$/, ""); low = tolower($0); file = substr(FILENAME, 3) }
        scope == "full" || scope == "constitution" {
            type = ""
            if (quoted(low, "api[_-]?key", "[a-z0-9]", 16)) type = "API Key"
            else if (quoted(low, "(password|passwd|pwd)", "[^\"\047]", 4)) type = "Password"
            else if (quoted(low, "(secret|token|auth)", "[a-z0-9+/=]", 16)) type = "Secret"
            else if (match(low, /akia[0-9a-z]+/) && RLENGTH >= 20) type = "AWS Key"
            else if (low ~ /-----begin (rsa |ec |dsa )?private key-----/) type = "Private Key"
            if (type != "") print "secret", file, FNR, type, ""
            type = ""
            if (low ~ /(^|[^a-z0-9_])eval[[:space:]]*\(/) type = "eval()"
            else if (low ~ /(^|[^a-z0-9_])exec[[:space:]]*\(/) type = "exec()"
            else if (low ~ /(execute|query)[[:space:]]*\([[:space:]]*["\047].*\+/) type = "SQL Injection"
            if (type != "") print "insecure", file, FNR, type, ""
        }
        scope == "full" || scope == "quality" || scope == "comments" {
            if (match(low, /(^|[^a-z0-9_])(todo|fixme|hack|xxx|bug)[[:space:]:]+[^[:space:]:]/)) {
                word = substr(low, RSTART, RLENGTH); text = substr($0, RSTART + RLENGTH - 1)
                match(word, /(todo|fixme|hack|xxx|bug)/)
                sub(/[[:space:]]+$/, "", text); gsub(/\t/, " ", text)
                print "todo", file, FNR, toupper(substr(word, RSTART, RLENGTH)), substr(text, 1, 60)
            }
        }' /dev/null 2>/dev/null || true) | utf8_only > "$WORK_DIR/patterns.tsv"

    count_kind() { awk -F '\t' -v kind="$1" '$1 == kind { n++ } END { print n + 0 }' "$WORK_DIR/patterns.tsv"; }
    SECRET_COUNT=$(count_kind secret)
    INSECURE_COUNT=$(count_kind insecure)
    TODO_COUNT=$(count_kind todo)
    list_kind() {
        awk -F '\t' -v kind="$1" -v limit="$PATTERN_LIMIT_ARG" '
            function esc(v) { gsub(/\\/, "\\\\", v); gsub(/"/, "\\\"", v); gsub(/[[:cntrl:]]/, " ", v); return v }
            $1 == kind && (++n <= limit || limit == 0) {
                printf "%s{\"file\": \"%s\", \"line\": %d, \"type\": \"%s\"%s}", (n > 1 ? ", " : ""), esc($2), $3, $4, (kind == "todo" ? ", \"text\": \"" esc($5) "\"" : "")
            }' "$WORK_DIR/patterns.tsv"
    }
    PATTERNS_JSON="{
    \"security\": { \"hardcoded_secrets_total\": $SECRET_COUNT, \"hardcoded_secrets\": [$(list_kind secret)], \"insecure_patterns_total\": $INSECURE_COUNT, \"insecure_patterns\": [$(list_kind insecure)] },
    \"quality\": { \"todo_comments_total\": $TODO_COUNT, \"todo_comments\": [$(list_kind todo)] }
  }"
fi

# Knowledge pre-scan (index currency, entity coverage)
KNOWLEDGE_JSON="null"
KNOWLEDGE_DOCS=0
KNOWLEDGE_ENTITIES=0
KNOWLEDGE_INDEX_CURRENT=null
KNOWLEDGE_DANGLING=null
KNOWLEDGE_COVERAGE_GAPS="[]"
KNOWLEDGE_GAP_COUNT=0
if [[ "$SCOPE" == "full" || "$SCOPE" == "knowledge" || "$SCOPE" == "evidence" ]]; then
    KNOWLEDGE_ROOT="$REPO_ROOT/.knowledge"
    if [[ -d "$KNOWLEDGE_ROOT" ]]; then
        KNOWLEDGE_DOCS=$(find "$KNOWLEDGE_ROOT" -type f -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
        if [[ -d "$KNOWLEDGE_ROOT/entities" ]]; then
            KNOWLEDGE_ENTITIES=$(find "$KNOWLEDGE_ROOT/entities" -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l | tr -d ' ')
        fi
        KNOWLEDGE_INDEX_PRESENT=false
        [[ -f "$KNOWLEDGE_ROOT/index.json" ]] && KNOWLEDGE_INDEX_PRESENT=true
        KNOWLEDGE_COVERAGE_PRESENT=false
        [[ -f "$KNOWLEDGE_ROOT/ontology/coverage.json" ]] && KNOWLEDGE_COVERAGE_PRESENT=true

        KNOWLEDGE_ENGINE=$(resolve_knowledge_engine "$REPO_ROOT")
        PYTHON_BIN=$(command -v python3 || command -v python || true)
        if [[ -f "$KNOWLEDGE_ENGINE" && -n "$PYTHON_BIN" ]]; then
            if "$PYTHON_BIN" "$KNOWLEDGE_ENGINE" --repo-root "$REPO_ROOT" --check >/dev/null 2>&1; then
                KNOWLEDGE_INDEX_CURRENT=true
            else
                KNOWLEDGE_INDEX_CURRENT=false
            fi
        fi

        if [[ -n "$PYTHON_BIN" && "$KNOWLEDGE_INDEX_PRESENT" == "true" ]]; then
            KNOWLEDGE_DANGLING=$("$PYTHON_BIN" -c 'import json,sys; print(len(json.load(open(sys.argv[1], encoding="utf-8")).get("dangling_references", [])))' "$KNOWLEDGE_ROOT/index.json" 2>/dev/null || echo null)
        fi

        if [[ -n "$PYTHON_BIN" && "$KNOWLEDGE_COVERAGE_PRESENT" == "true" ]]; then
            KNOWLEDGE_COVERAGE_GAPS=$("$PYTHON_BIN" -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1], encoding="utf-8")).get("gaps", [])))' "$KNOWLEDGE_ROOT/ontology/coverage.json" 2>/dev/null || echo "[]")
            KNOWLEDGE_GAP_COUNT=$("$PYTHON_BIN" -c 'import json,sys; print(len(json.load(open(sys.argv[1], encoding="utf-8")).get("gaps", [])))' "$KNOWLEDGE_ROOT/ontology/coverage.json" 2>/dev/null || echo 0)
        fi

        KNOWLEDGE_JSON="{ \"present\": true, \"index_present\": $KNOWLEDGE_INDEX_PRESENT, \"index_current\": $KNOWLEDGE_INDEX_CURRENT, \"coverage_present\": $KNOWLEDGE_COVERAGE_PRESENT, \"coverage_gaps\": $KNOWLEDGE_COVERAGE_GAPS, \"dangling_references\": $KNOWLEDGE_DANGLING, \"counts\": { \"documents\": $KNOWLEDGE_DOCS, \"entities\": $KNOWLEDGE_ENTITIES } }"
    else
        KNOWLEDGE_JSON="{ \"present\": false, \"index_present\": false, \"index_current\": null, \"coverage_present\": false, \"coverage_gaps\": [], \"dangling_references\": null, \"counts\": { \"documents\": 0, \"entities\": 0 } }"
    fi
fi

# Output
if [[ "$OUTPUT_FORMAT" == "json" ]]; then
    cat <<EOF
{
  "timestamp": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "scope": "$SCOPE",
  "repo_root": "$REPO_ROOT",
  "audit_dir": "$AUDIT_DIR",
  "constitution": {
    "exists": $CONSTITUTION_EXISTS,
    "path": ".knowledge/governance/constitution.md",
    "version": $(json_string_or_null "$CONSTITUTION_VERSION"),
    "principles": $CONSTITUTION_PRINCIPLES
  },
  "devspark": {
    "stamp_exists": $STAMP_EXISTS,
    "installed_version": $(json_string_or_null "$STAMP_VERSION"),
    "installed_date": $(json_string_or_null "$STAMP_DATE"),
    "method": $(json_string_or_null "$STAMP_METHOD")
  },
  "files": {
$(category_members "$SAMPLE_LIMIT")
$(if [[ "$FULL_INVENTORY" == true ]]; then printf '    "full_inventory": {\n%s\n    },' "$(category_members 0 | sed '$ s/,$//')"; fi)
    "counts": {
      "source": $SOURCE_COUNT,
      "config": $CONFIG_COUNT,
      "documentation": $DOC_COUNT,
      "tests": $TEST_COUNT,
      "scripts": $SCRIPT_COUNT,
      "build": $BUILD_COUNT
    }
  },
$(if [[ "$SCOPE" == "full" || "$SCOPE" == "packages" ]]; then
    printf '  "packages": { "manager": %s, "manifest": %s, "lockfile": %s },\n' \
        "$(json_string_or_null "$PACKAGE_MANAGER")" "$(json_string_or_null "$PACKAGE_MANIFEST")" "$(json_string_or_null "$PACKAGE_LOCKFILE")"
    printf '  "dependency_health": %s,\n' "$DEPENDENCY_HEALTH_JSON"
fi)
$(if [[ -n "$METRICS_JSON" ]]; then printf '  "metrics": %s,\n' "$METRICS_JSON"; fi)
$(if [[ -n "$PATTERNS_JSON" ]]; then printf '  "patterns": %s,\n' "$PATTERNS_JSON"; fi)
$(if [[ "$KNOWLEDGE_JSON" != "null" ]]; then printf '  "knowledge": %s,\n' "$KNOWLEDGE_JSON"; fi)
  "pre_scan_limits": {
    "include_full_inventory": $FULL_INVENTORY,
    "sample_limit": $SAMPLE_LIMIT,
    "large_file_limit": $LARGE_FILE_LIMIT,
    "pattern_sample_limit": $PATTERN_SAMPLE_LIMIT
  }
}
EOF
else
    echo "Site Audit Pre-Scan Summary"
    echo "=========================="
    echo "Repository: $REPO_ROOT"
    echo "Scope: $SCOPE"
    echo "Constitution: $(if [[ "$CONSTITUTION_EXISTS" == "true" ]]; then echo "Found"; else echo "MISSING"; fi)"
    echo "DevSpark Version: $(if [[ "$STAMP_EXISTS" == "true" ]]; then echo "$STAMP_VERSION"; else echo "absent"; fi)"
    echo ""
    echo "File Counts:"
    echo "  Source files: $SOURCE_COUNT"
    echo "  Config files: $CONFIG_COUNT"
    echo "  Documentation: $DOC_COUNT"
    echo "  Test files: $TEST_COUNT"
    echo "  Scripts: $SCRIPT_COUNT"
    echo "  Build files: $BUILD_COUNT"
    echo ""
    echo "Package Manager: ${PACKAGE_MANAGER:-None detected}"
    if [[ -n "$DEPENDENCY_HEALTH_SUMMARY" ]]; then
        echo "Dependency health: $DEPENDENCY_HEALTH_SUMMARY"
    fi
    echo ""
    if [[ "$SCOPE" == "full" || "$SCOPE" == "quality" ]]; then
        echo "Code Metrics:"
        echo "  Total lines: $TOTAL_LINES"
        echo "  Avg lines/file: $AVG_LINES"
        echo "  Large files (>500 lines): $LARGE_FILES_TOTAL"
        echo ""
    fi
    if [[ -n "$PATTERNS_JSON" ]]; then
        echo "Pattern Detection:"
        echo "  Potential secrets: $SECRET_COUNT"
        echo "  Insecure patterns: $INSECURE_COUNT"
        echo "  TODO/FIXME comments: $TODO_COUNT"
    fi
    if [[ "$SCOPE" == "full" || "$SCOPE" == "knowledge" || "$SCOPE" == "evidence" ]]; then
        echo ""
        echo "Knowledge:"
        echo "  Documents: $KNOWLEDGE_DOCS"
        echo "  Entities: $KNOWLEDGE_ENTITIES"
        echo "  Index current: $KNOWLEDGE_INDEX_CURRENT"
        echo "  Coverage gaps: $KNOWLEDGE_GAP_COUNT"
        echo "  Dangling references: $KNOWLEDGE_DANGLING"
    fi
fi
