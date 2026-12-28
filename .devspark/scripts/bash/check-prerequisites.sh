#!/usr/bin/env bash
# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com

# Consolidated prerequisite checking script
#
# This script provides unified prerequisite checking for Spec-Driven Development workflow.
# It replaces the functionality previously spread across multiple scripts.
#
# Usage: ./check-prerequisites.sh [OPTIONS]
#
# OPTIONS:
#   --json              Output in JSON format
#   --require-plan      Require plan.md to exist (full-spec routes only; quick-spec/quickfix have no plan.md)
#   --require-tasks     Require tasks.md to exist (for implementation phase)
#   --include-tasks     Include tasks.md in AVAILABLE_DOCS list
#   --paths-only        Only output path variables (no validation)
#   --timeout-seconds=N  Timeout value reported in diagnostics
#   --help, -h          Show help message
#
# OUTPUTS:
#   JSON mode: {"FEATURE_DIR":"...", "AVAILABLE_DOCS":["..."]}
#   Text mode: FEATURE_DIR:... \n AVAILABLE_DOCS: \n ✓/✗ file.md
#   Paths only: REPO_ROOT: ... \n BRANCH: ... \n FEATURE_DIR: ... etc.

set -e
script_start_epoch=$(date +%s)

# Verify minimum bash version (3.2+)
if [[ "${BASH_VERSINFO[0]}" -lt 3 ]] || { [[ "${BASH_VERSINFO[0]}" -eq 3 ]] && [[ "${BASH_VERSINFO[1]}" -lt 2 ]]; }; then
    echo "ERROR: bash 3.2 or newer is required (found bash ${BASH_VERSION})." >&2
    echo "On macOS, install a newer bash via Homebrew: brew install bash" >&2
    exit 1
fi

# Parse command line arguments
JSON_MODE=false
REQUIRE_PLAN=false
REQUIRE_TASKS=false
INCLUDE_TASKS=false
PATHS_ONLY=false
TIMEOUT_SECONDS=300

for arg in "$@"; do
    case "$arg" in
        --json)
            JSON_MODE=true
            ;;
        --require-plan)
            REQUIRE_PLAN=true
            ;;
        --require-tasks)
            REQUIRE_TASKS=true
            ;;
        --include-tasks)
            INCLUDE_TASKS=true
            ;;
        --paths-only)
            PATHS_ONLY=true
            ;;
        --timeout-seconds=*)
            # Accepted for parity with check-prerequisites.ps1 -TimeoutSeconds; neither script waits.
            # shellcheck disable=SC2034
            TIMEOUT_SECONDS="${arg#*=}"
            ;;
        --help|-h)
            cat << 'EOF'
Usage: check-prerequisites.sh [OPTIONS]

Consolidated prerequisite checking for Spec-Driven Development workflow.

OPTIONS:
  --json              Output in JSON format
  --require-plan      Require plan.md to exist (full-spec routes only)
  --require-tasks     Require tasks.md to exist (for implementation phase)
  --include-tasks     Include tasks.md in AVAILABLE_DOCS list
  --paths-only        Only output path variables (no prerequisite validation)
    --timeout-seconds=N  Timeout value reported in diagnostics (default: 300)
  --help, -h          Show this help message

EXAMPLES:
  # Check task prerequisites (plan.md required, full-spec route)
  ./check-prerequisites.sh --json --require-plan
  
  # Check implementation prerequisites (plan.md + tasks.md required)
  ./check-prerequisites.sh --json --require-plan --require-tasks --include-tasks
  
  # Degrade gracefully for quick-spec/quickfix routes (no plan.md/tasks.md required)
  ./check-prerequisites.sh --json --include-tasks
  
  # Get feature paths only (no validation)
  ./check-prerequisites.sh --paths-only

EOF
            exit 0
            ;;
        *)
            echo "ERROR: Unknown option '$arg'. Use --help for usage information." >&2
            exit 1
            ;;
    esac
done

# Source common functions
SCRIPT_DIR="$(CDPATH="" cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

# Multi-app support (T095e)
parse_app_context "$@" 2>/dev/null || true
if [[ -n "${DEVSPARK_APP_ID:-}" || "${DEVSPARK_REPO_SCOPE:-false}" == "true" ]]; then
    resolve_app_scope 2>/dev/null || true
    print_scope_summary >&2
fi

# Get feature paths and validate branch
eval "$(get_feature_paths)"
check_feature_branch "$CURRENT_BRANCH" "$HAS_GIT" || exit 1

# If paths-only mode, output paths and exit (support JSON + paths-only combined)
if $PATHS_ONLY; then
    if $JSON_MODE; then
        # Minimal JSON paths payload (no validation performed)
        printf '{"REPO_ROOT":"%s","BRANCH":"%s","FEATURE_DIR":"%s","FEATURE_SPEC":"%s","IMPL_PLAN":"%s","TASKS":"%s"}\n' \
            "$REPO_ROOT" "$CURRENT_BRANCH" "$FEATURE_DIR" "$FEATURE_SPEC" "$IMPL_PLAN" "$TASKS"
    else
        echo "REPO_ROOT: $REPO_ROOT"
        echo "BRANCH: $CURRENT_BRANCH"
        echo "FEATURE_DIR: $FEATURE_DIR"
        echo "FEATURE_SPEC: $FEATURE_SPEC"
        echo "IMPL_PLAN: $IMPL_PLAN"
        echo "TASKS: $TASKS"
    fi
    exit 0
fi

# Validate required directories and files
if [[ ! -d "$FEATURE_DIR" && ! "$CURRENT_BRANCH" =~ ^[0-9]{3}-work- ]]; then
    echo "ERROR: Feature directory not found: $FEATURE_DIR" >&2
    echo "Run /devspark-specify first to create the feature structure." >&2
    exit 1
fi

# Check for plan.md if required (full-spec routes only; quick-spec/quickfix never produce plan.md).
# On a work branch planning is optional, so a missing plan never blocks.
if $REQUIRE_PLAN && [[ ! -f "$IMPL_PLAN" && ! "$CURRENT_BRANCH" =~ ^[0-9]{3}-work- ]]; then
    echo "ERROR: plan.md not found in $FEATURE_DIR" >&2
    echo "Run /devspark-plan first to create the implementation plan." >&2
    exit 1
fi

# Check for tasks.md if required
if $REQUIRE_TASKS && [[ ! -f "$TASKS" ]]; then
    echo "ERROR: tasks.md not found in $FEATURE_DIR" >&2
    echo "Run /devspark-tasks first to create the task list." >&2
    exit 1
fi

# Build list of available documents
docs=()

# Always check these optional docs
[[ -f "$RESEARCH" ]] && docs+=("research.md")
[[ -f "$DATA_MODEL" ]] && docs+=("data-model.md")

# Check contracts directory (only if it exists and has files)
if [[ -d "$CONTRACTS_DIR" ]] && [[ -n "$(ls -A "$CONTRACTS_DIR" 2>/dev/null)" ]]; then
    docs+=("contracts/")
fi

[[ -f "$QUICKSTART" ]] && docs+=("quickstart.md")

# Include tasks.md if requested and it exists
if $INCLUDE_TASKS && [[ -f "$TASKS" ]]; then
    docs+=("tasks.md")
fi
if [[ "$CURRENT_BRANCH" =~ ^[0-9]{3}-work- && -f "$FEATURE_SPEC" ]]; then
    docs+=("work.md")
fi
if [[ "$CURRENT_BRANCH" =~ ^[0-9]{3}-work- && -f "$IMPL_PLAN" ]]; then
    docs+=("plan.md")
fi

# Checklist status (M-03: scripts compute, models judge -- exact counts, not LLM arithmetic)
CHECKLISTS_DIR="$FEATURE_DIR/checklists"
checklist_names=()
checklist_totals=()
checklist_completed=()
checklists_overall="PASS"
if [[ -d "$CHECKLISTS_DIR" ]]; then
    for f in "$CHECKLISTS_DIR"/*.md; do
        [[ -f "$f" ]] || continue
        total=$(grep -cE '^[[:space:]]*-[[:space:]]*\[[xX ]\]' "$f" || true)
        completed=$(grep -cE '^[[:space:]]*-[[:space:]]*\[[xX]\]' "$f" || true)
        incomplete=$((total - completed))
        checklist_names+=("$(basename "$f")")
        checklist_totals+=("$total")
        checklist_completed+=("$completed")
        if [[ "$incomplete" -gt 0 ]]; then
            checklists_overall="FAIL"
        fi
    done
fi

# Output results
if $JSON_MODE; then
    # Build JSON array of documents
    if [[ ${#docs[@]} -eq 0 ]]; then
        json_docs="[]"
    else
        json_docs=$(printf '"%s",' ${docs[@]+"${docs[@]}"})
        json_docs="[${json_docs%,}]"
    fi

    # Build JSON array of checklist summaries
    if [[ ${#checklist_names[@]} -eq 0 ]]; then
        json_checklists="[]"
    else
        json_checklists="["
        for i in "${!checklist_names[@]}"; do
            name="${checklist_names[$i]}"
            total="${checklist_totals[$i]}"
            completed="${checklist_completed[$i]}"
            incomplete=$((total - completed))
            status="PASS"
            [[ "$incomplete" -gt 0 ]] && status="FAIL"
            json_checklists+=$(printf '{"name":"%s","total":%d,"completed":%d,"incomplete":%d,"status":"%s"},' \
                "$name" "$total" "$completed" "$incomplete" "$status")
        done
        json_checklists="${json_checklists%,}]"
    fi

    printf '{"contract":1,"FEATURE_DIR":"%s","AVAILABLE_DOCS":%s,"CHECKLISTS":%s,"CHECKLISTS_OVERALL":"%s"}\n' \
        "$FEATURE_DIR" "$json_docs" "$json_checklists" "$checklists_overall"
else
    # Text output
    echo "FEATURE_DIR:$FEATURE_DIR"
    echo "AVAILABLE_DOCS:"
    
    # Show status of each potential document
    check_file "$RESEARCH" "research.md"
    check_file "$DATA_MODEL" "data-model.md"
    check_dir "$CONTRACTS_DIR" "contracts/"
    check_file "$QUICKSTART" "quickstart.md"
    
    if $INCLUDE_TASKS; then
        check_file "$TASKS" "tasks.md"
    fi

    if [[ ${#checklist_names[@]} -gt 0 ]]; then
        echo "CHECKLISTS:"
        for i in "${!checklist_names[@]}"; do
            name="${checklist_names[$i]}"
            total="${checklist_totals[$i]}"
            completed="${checklist_completed[$i]}"
            incomplete=$((total - completed))
            status="PASS"
            [[ "$incomplete" -gt 0 ]] && status="FAIL"
            echo "  $name: total=$total completed=$completed incomplete=$incomplete status=$status"
        done
        echo "CHECKLISTS_OVERALL: $checklists_overall"
    fi
fi

script_end_epoch=$(date +%s)
duration_ms=$(( (script_end_epoch - script_start_epoch) * 1000 ))
add_devspark_metric "check-prerequisites" "success" "$duration_ms" '{"showstopper":0,"critical":0,"high":0,"medium":0,"low":0}' "{\"include_tasks\":$INCLUDE_TASKS,\"require_tasks\":$REQUIRE_TASKS}"
