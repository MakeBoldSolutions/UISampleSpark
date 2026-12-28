#!/usr/bin/env bash
# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com

set -euo pipefail

SCRIPT_DIR="$(CDPATH="" cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"
source "$SCRIPT_DIR/platform.sh"

MODE="preflight"
export JSON_MODE=false
TITLE=""
BODY=""
BODY_FILE=""
BASE_BRANCH=""
PR_NUMBER=""
DRAFT=false
declare -a REVIEWERS=()
declare -a LABELS=()
declare -a ASSIGNEES=()
declare -a ISSUES=()

if ! command -v jq >/dev/null 2>&1; then
    printf '{"error":true,"message":"jq is required for create-pr.sh","details":"Install jq or use the PowerShell create-pr script."}\n'
    exit 1
fi

while [[ $# -gt 0 ]]; do
    case "$1" in
        --mode)
            MODE="$2"
            shift 2
            ;;
        --json)
            JSON_MODE=true
            shift
            ;;
        --title)
            TITLE="$2"
            shift 2
            ;;
        --body)
            BODY="$2"
            shift 2
            ;;
        --body-file)
            BODY_FILE="$2"
            shift 2
            ;;
        --base)
            BASE_BRANCH="$2"
            shift 2
            ;;
        --pr-number)
            PR_NUMBER="$2"
            shift 2
            ;;
        --draft)
            DRAFT=true
            shift
            ;;
        --reviewer)
            REVIEWERS+=("$2")
            shift 2
            ;;
        --label)
            LABELS+=("$2")
            shift 2
            ;;
        --assignee)
            ASSIGNEES+=("$2")
            shift 2
            ;;
        --issue)
            ISSUES+=("$2")
            shift 2
            ;;
        *)
            shift
            ;;
    esac
done

json_error() {
    local message="$1"
    local details="${2:-}"
    jq -n --arg message "$message" --arg details "$details" '{error: true, message: $message, details: $details}'
}

get_default_base_branch() {
    local branch=""
    if [[ "$DEVSPARK_PLATFORM_NAME" == "github" ]] && command -v gh >/dev/null 2>&1; then
        # Signed out, this prints nothing and the local lookup below answers instead.
        branch=$(gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name' 2>/dev/null || true)
    fi
    if [[ -z "$branch" ]]; then
        branch=$(git symbolic-ref refs/remotes/origin/HEAD 2>/dev/null | sed 's@^refs/remotes/origin/@@' || true)
    fi
    [[ -n "$branch" ]] || branch="main"
    printf '%s\n' "$branch"
}

resolve_body() {
    local body_value="$BODY"
    if [[ -n "$BODY_FILE" && -f "$BODY_FILE" ]]; then
        body_value=$(cat "$BODY_FILE")
    fi
    if [[ ${#ISSUES[@]} -gt 0 ]]; then
        local issue_line=""
        issue_line=$(printf '%s, ' ${ISSUES[@]+"${ISSUES[@]}"})
        issue_line=${issue_line%, }
        if [[ -n "$body_value" ]]; then
            body_value+=$'\n\n'
        fi
        body_value+="Refs: $issue_line"
    fi
    printf '%s' "$body_value"
}

trim_text() {
    sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//'
}

extract_section_text() {
    local file_path="$1"
    local section_name="$2"
    [[ -f "$file_path" ]] || return 0
    awk -v section="$section_name" '
        /^## / {
            h = substr($0, 4)
            sub(/^[[:space:]]+/, "", h); sub(/[[:space:]]+$/, "", h)
            if (capture) exit
            capture = (tolower(h) == tolower(section))
            next
        }
        capture { lines[n++] = $0 }
        END {
            s = 0; while (s < n && lines[s] ~ /^[[:space:]]*$/) s++
            e = n - 1; while (e >= s && lines[e] ~ /^[[:space:]]*$/) e--
            for (i = s; i <= e; i++) print lines[i]
        }
    ' "$file_path"
}

find_quickfix_record_for_branch() {
    local repo_root="$1"
    local branch_name="$2"
    local quickfix_dir="$repo_root/.devspark.work/quickfixes"
    [[ -d "$quickfix_dir" ]] || return 0
    local best_id="" best_path="" file branch_line quickfix_id
    shopt -s nullglob
    for file in "$quickfix_dir"/*.md; do
        branch_line=$(grep -m1 '^- \*\*Branch\*\*:' "$file" 2>/dev/null \
            | sed 's/^- \*\*Branch\*\*:[[:space:]]*//' | sed 's/[[:space:]]*$//' || true)
        if [[ "$branch_line" == "$branch_name" ]]; then
            quickfix_id=$(grep -m1 '^- \*\*ID\*\*:' "$file" 2>/dev/null \
                | sed 's/^- \*\*ID\*\*:[[:space:]]*//' | sed 's/[[:space:]]*$//' || true)
            [[ -z "$quickfix_id" ]] && quickfix_id=$(basename "$file" .md)
            if [[ -z "$best_id" || "$quickfix_id" > "$best_id" ]]; then
                best_id="$quickfix_id"
                best_path="$file"
            fi
        fi
    done
    shopt -u nullglob
    [[ -n "$best_path" ]] && printf '%s\n' "$best_path"
}

build_quickfix_json() {
    local quickfix_path="$1"
    [[ -f "$quickfix_path" ]] || { printf 'null\n'; return; }
    local classification risk_level required_gates recommended_next_step problem_statement gate_ack_text quickfix_title quickfix_id
    classification=$(get_markdown_frontmatter_value "$quickfix_path" classification || true)
    risk_level=$(get_markdown_frontmatter_value "$quickfix_path" risk_level || true)
    required_gates=$(get_markdown_frontmatter_value "$quickfix_path" required_gates || true)
    recommended_next_step=$(get_markdown_frontmatter_value "$quickfix_path" recommended_next_step || true)
    quickfix_title=$(grep -m1 '^# ' "$quickfix_path" | sed 's/^# //' || true)
    quickfix_id=$(grep -m1 '^- \*\*ID\*\*:' "$quickfix_path" | sed 's/^- \*\*ID\*\*:[[:space:]]*//' || true)
    problem_statement=$(extract_section_text "$quickfix_path" "Problem Statement" | trim_text)
    gate_ack_text=$(extract_section_text "$quickfix_path" "Gate Acknowledgements" | trim_text)

    jq -n \
        --arg path "$quickfix_path" \
        --arg id "$quickfix_id" \
        --arg title "$quickfix_title" \
        --arg classification "$classification" \
        --arg risk_level "$risk_level" \
        --arg required_gates "$required_gates" \
        --arg recommended_next_step "$recommended_next_step" \
        --arg problem_statement "$problem_statement" \
        --arg gate_acknowledgements "$gate_ack_text" \
        '{path: $path, id: $id, title: $title, classification: $classification, risk_level: $risk_level, required_gates: $required_gates, recommended_next_step: $recommended_next_step, problem_statement: $problem_statement, gate_acknowledgements: $gate_acknowledgements}'
}

count_tasks() {
    local tasks_path="$1"
    if [[ ! -f "$tasks_path" ]]; then
        printf '0\t0\t0\n'
        return
    fi
    # grep -c prints 0 itself when nothing matches, and exits 1.
    local total completed incomplete
    total=$(grep -cE '^[[:space:]]*- \[([ xX])\]' "$tasks_path" 2>/dev/null || true)
    completed=$(grep -cE '^[[:space:]]*- \[[xX]\]' "$tasks_path" 2>/dev/null || true)
    incomplete=$((total - completed))
    printf '%s\t%s\t%s\n' "$total" "$completed" "$incomplete"
}

collect_checklists_json() {
    local checklist_dir="$1"
    if [[ ! -d "$checklist_dir" ]]; then
        printf '[]\n'
        return
    fi

    local items=()
    local file
    shopt -s nullglob
    for file in "$checklist_dir"/*.md; do
        local total completed incomplete status
        total=$(grep -cE '^[[:space:]]*- \[([ xX])\]' "$file" 2>/dev/null || true)
        completed=$(grep -cE '^[[:space:]]*- \[[xX]\]' "$file" 2>/dev/null || true)
        incomplete=$((total - completed))
        if [[ "$incomplete" -eq 0 ]]; then
            status="pass"
        else
            status="fail"
        fi
        items+=("$(jq -n --arg name "$(basename "$file")" --argjson total "$total" --argjson completed "$completed" --argjson incomplete "$incomplete" --arg status "$status" '{name: $name, total: $total, completed: $completed, incomplete: $incomplete, status: $status}')")
    done
    shopt -u nullglob
    if [[ ${#items[@]} -eq 0 ]]; then
        printf '[]\n'
    else
        printf '%s\n' ${items[@]+"${items[@]}"} | jq -s '.'
    fi
}

scan_gate_artifacts_json() {
    local feature_dir="$1"
    local items=()
    local gate path status blocking severity summary
    for gate in analyze critic checklist; do
        path=""
        if [[ -f "$feature_dir/gates/$gate.md" ]]; then
            path="$feature_dir/gates/$gate.md"
        elif [[ -f "$feature_dir/$gate.md" ]]; then
            path="$feature_dir/$gate.md"
        fi
        if [[ -n "$path" ]]; then
            status=$(grep -m1 '^status:' "$path" 2>/dev/null | sed 's/^status:[[:space:]]*//' || true)
            blocking=$(grep -m1 '^blocking:' "$path" 2>/dev/null | sed 's/^blocking:[[:space:]]*//' || true)
            severity=$(grep -m1 '^severity:' "$path" 2>/dev/null | sed 's/^severity:[[:space:]]*//' || true)
            summary=$(grep -m1 '^summary:' "$path" 2>/dev/null | sed 's/^summary:[[:space:]]*//' || true)
            [[ -n "$status" ]] || status="unknown"
            [[ -n "$blocking" ]] || blocking="false"
            [[ -n "$severity" ]] || severity="info"
            items+=("$(jq -n --arg gate "$gate" --arg path "$path" --arg status "$status" --arg severity "$severity" --arg summary "$summary" --argjson blocking "$([[ "$blocking" == "true" ]] && echo true || echo false)" '{gate: $gate, path: $path, status: $status, severity: $severity, summary: $summary, blocking: $blocking}')")
        fi
    done
    if [[ ${#items[@]} -eq 0 ]]; then
        printf '[]\n'
    else
        printf '%s\n' ${items[@]+"${items[@]}"} | jq -s '.'
    fi
}

collect_gate_acknowledgements_json() {
    local tasks_path="$1"
    [[ -f "$tasks_path" ]] || { printf '[]\n'; return; }
    local section_text
    section_text=$(extract_section_text "$tasks_path" "Gate Acknowledgements")
    [[ -n "$section_text" ]] || { printf '[]\n'; return; }

    local -a blocks=()
    local current_block=""
    while IFS= read -r line || [[ -n "$line" ]]; do
        local trimmed
        trimmed=$(printf '%s' "$line" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')
        if [[ -z "$trimmed" ]]; then
            if [[ -n "$current_block" ]]; then
                blocks+=("$current_block")
                current_block=""
            fi
        elif [[ "$trimmed" == "- Gate:"* && -n "$current_block" ]]; then
            blocks+=("$current_block")
            current_block="$trimmed"
        else
            current_block="${current_block:+$current_block$'\n'}$trimmed"
        fi
    done <<< "$section_text"
    [[ -n "$current_block" ]] && blocks+=("$current_block")

    if [[ ${#blocks[@]} -eq 0 ]]; then
        printf '[]\n'
    else
        local json='[]'
        for block in ${blocks[@]+"${blocks[@]}"}; do
            json=$(jq --arg e "$block" '. + [$e]' <<< "$json")
        done
        printf '%s\n' "$json"
    fi
}

# The engine needs PyYAML and Python 3.11+, so an interpreter that cannot run it is "unavailable",
# never a reason to report the Knowledge as broken. Sets KNOWLEDGE_PYTHON once for both checks below;
# call it directly, because a command substitution would lose the answer.
KNOWLEDGE_PYTHON=""
resolve_knowledge_python() {
    local name
    for name in python3 python; do
        if command -v "$name" >/dev/null 2>&1 && "$name" -c 'import sys, yaml; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
            KNOWLEDGE_PYTHON="$name"
            return 0
        fi
    done
    return 1
}

# Args: readiness, summary, head, blockers (JSON array), check output.
knowledge_result_json() {
    jq -n --arg readiness "$1" --arg summary "$2" --arg head "$3" \
        --argjson blockers "$4" --arg output "$5" \
        '{gap_summary: (if $summary == "" then null else $summary end), readiness: $readiness, blockers: $blockers, checked_head: $head, check_output: (if $output == "" then null else $output end)}'
}

# Read-only: proves the Knowledge at the committed HEAD still builds. It never regenerates,
# edits, or commits anything, and it does not compare generated files or `last_verified` dates.
collect_knowledge_json() {
    local repo_root="$1" head="$2"
    local engine python tracked check_output check_exit summary blockers_json
    engine=$(resolve_knowledge_engine "$repo_root")
    if [[ -z "$engine" ]]; then
        knowledge_result_json unknown "build_knowledge_index.py not found" "$head" '[]' ""
        return 0
    fi
    tracked=$(git -C "$repo_root" ls-tree -r --name-only HEAD -- .knowledge 2>/dev/null || true)
    if [[ -z "$tracked" ]]; then
        knowledge_result_json not-applicable "no .knowledge content is tracked at HEAD" "$head" '[]' ""
        return 0
    fi
    python="$KNOWLEDGE_PYTHON"
    if [[ -z "$python" ]]; then
        knowledge_result_json unknown "no usable Python interpreter (python3 or python with PyYAML, 3.11+) found" "$head" '[]' ""
        return 0
    fi

    check_output=$("$python" "$engine" --repo-root "$repo_root" --check 2>&1) && check_exit=0 || check_exit=$?

    if [[ "$check_exit" -eq 0 ]]; then
        knowledge_result_json ready "" "$head" '[]' "$check_output"
        return 0
    fi

    if [[ "$check_exit" -eq 1 ]]; then
        summary=$(printf '%s\n' "$check_output" | head -n 1)
        blockers_json=$(printf '%s\n' "$check_output" | jq -R -s -c '
            split("\n") | map(gsub("\\s+$"; "") | select(length > 0))
            | (.[-1] // "knowledge check failed") as $message
            | [{kind: "build-error", path: null, message: $message}]')
        knowledge_result_json blocked "$summary" "$head" "$blockers_json" "$check_output"
        return 0
    fi

    knowledge_result_json unknown "knowledge engine returned an unsupported result (exit $check_exit)" "$head" '[]' "$check_output"
}

knowledge_blocked_error() {
    local preflight_json="$1"
    local knowledge_json head repo_root engine_rel message details line
    knowledge_json=$(jq -c '.knowledge' <<< "$preflight_json")
    head=$(jq -r '.checked_head' <<< "$knowledge_json")
    repo_root=$(jq -r '.repo_root' <<< "$preflight_json")
    if [[ -f "$repo_root/.devspark/scripts/build_knowledge_index.py" ]]; then
        engine_rel=".devspark/scripts/build_knowledge_index.py"
    else
        engine_rel="scripts/build_knowledge_index.py"
    fi
    message="CREATE PR BLOCKED — KNOWLEDGE CANNOT BE BUILT"
    details="Committed HEAD: $head"
    details+=$'\nKnowledge: BUILD ERROR'
    while IFS= read -r line; do details+=$'\n'"Error: $line"; done < <(jq -r '.blockers[] | .message' <<< "$knowledge_json")
    details+=$'\nRequired action:'
    details+=$'\n1. Fix the reported source or frontmatter problem.'
    details+=$'\n2. Confirm it builds: python '"$engine_rel"$' --repo-root . --check'
    details+=$'\n3. Commit the .knowledge/** changes.'
    details+=$'\n4. Push.'
    details+=$'\n5. Rerun /devspark-create-pr.'

    jq -n --arg message "$message" --arg details "$details" --arg head "$head" \
        --argjson blockers "$(jq -c '.blockers' <<< "$knowledge_json")" \
        '{error: true, message: $message, details: $details, checked_head: $head, blockers: $blockers}'
}

# Reports DevSpark's own lifecycle check (judge.py lifecycle) for the branch's work directory, the
# same check /devspark-next and /devspark-implement use. It only reads; the rules live in judge.py.
# When the check cannot run, the result says why and whether work.md declares mandatory obligations,
# because an obligation that could not be evaluated must never read as one that passed.
lifecycle_unavailable_json() {
    local feature_dir="$1" reason="$2" declared=false
    if [[ -f "$feature_dir/work.md" ]] && grep -Eiq $'^##[[:blank:]]+Required Obligations[[:blank:]]*\r?$' "$feature_dir/work.md"; then
        declared=true
    fi
    jq -n --arg reason "$reason" --argjson declared "$declared" \
        '{status: "unavailable", reason: $reason, obligations_declared: $declared, failures: [], pending_later_phase: []}'
}

collect_lifecycle_json() {
    local feature_dir="$1" judge python output
    if [[ -z "$feature_dir" || ! -d "$feature_dir" ]]; then
        jq -n '{status: "not-applicable", failures: [], pending_later_phase: []}'
        return 0
    fi
    judge="$SCRIPT_DIR/../judge.py"
    if [[ ! -f "$judge" ]]; then
        lifecycle_unavailable_json "$feature_dir" "judge-missing"
        return 0
    fi
    python="$KNOWLEDGE_PYTHON"
    if [[ -z "$python" ]]; then
        lifecycle_unavailable_json "$feature_dir" "python-unavailable"
        return 0
    fi
    output=$("$python" "$judge" lifecycle --feature-dir "$feature_dir" 2>/dev/null | tr -d '\r') || true
    if jq -e '.status == "pass" or .status == "fail"' <<< "$output" >/dev/null 2>&1; then
        jq -c '{status: .status, failures: (.failures // []), pending_later_phase: (.pending_later_phase // [])}' <<< "$output"
    else
        lifecycle_unavailable_json "$feature_dir" "invalid-output"
    fi
}

lifecycle_unavailable_error() {
    local preflight_json="$1"
    local reason head feature_name cause fix details
    reason=$(jq -r '.lifecycle.reason // ""' <<< "$preflight_json")
    head=$(jq -r '.remote.local_head' <<< "$preflight_json")
    feature_name=$(basename "$(jq -r '.feature.dir // ""' <<< "$preflight_json")")
    case "$reason" in
        judge-missing)
            cause="DevSpark's judge.py is not installed beside its scripts"
            fix="1. Restore judge.py by reinstalling or upgrading the DevSpark scripts." ;;
        python-unavailable)
            cause="no Python 3.11+ interpreter with PyYAML is available as python3 or python"
            fix="1. Make Python 3.11+ with PyYAML available as python3 or python." ;;
        *)
            cause="judge.py ran but did not return a lifecycle result"
            fix="1. Run judge.py lifecycle --feature-dir .devspark.work/specs/$feature_name to see the error, and fix it." ;;
    esac
    details="Committed HEAD: $head"
    details+=$'\n'"work.md declares Required Obligations, but DevSpark could not run its lifecycle check: $cause."
    details+=$'\nAn obligation that could not be evaluated is not an obligation that passed, so DevSpark will not publish this PR.'
    details+=$'\nRequired action:'
    details+=$'\n'"$fix"
    details+=$'\n2. Rerun /devspark-create-pr.'
    details+=$'\nDevSpark has no override for this. Where organizational policy authorizes a different approval path, follow that path outside DevSpark.'

    jq -n --arg message "CREATE PR BLOCKED — LIFECYCLE CHECK UNAVAILABLE" --arg details "$details" --arg reason "$reason" \
        '{error: true, message: $message, details: $details, reason: $reason}'
}

obligation_blocked_error() {
    local preflight_json="$1"
    local failure head details
    failure=$(jq -c '[.lifecycle.failures[] | select(.code == "required-obligation-unresolved")][0]' <<< "$preflight_json")
    head=$(jq -r '.remote.local_head' <<< "$preflight_json")
    details="Committed HEAD: $head"
    details+=$'\n'"Obligation: $(jq -r '.message' <<< "$failure")"
    details+=$'\nA mandatory obligation is not the developer\'s to waive, and no flag or acknowledgement bypasses it.'
    details+=$'\nRequired action:'
    details+=$'\n1. Obtain the satisfying evidence, or an explicit decision from the authority the obligation names.'
    details+=$'\n2. Check the entry under ## Required Obligations in work.md and add a reference to that evidence or decision (Evidence: followed by a repository path, commit, review or approval id, or link).'
    details+=$'\n3. Commit.'
    details+=$'\n4. Push.'
    details+=$'\n5. Rerun /devspark-create-pr.'

    jq -n --arg message "CREATE PR BLOCKED — REQUIRED OBLIGATION UNRESOLVED" --arg details "$details" \
        --argjson obligations "$(jq -c '.obligations // []' <<< "$failure")" \
        '{error: true, message: $message, details: $details, obligations: $obligations}'
}

collect_preflight() {
    local repo_root current_branch target_branch dirty auth_ok cli_available creation_supported
    local local_head remote_head origin_exists remote_branch_exists branch_pushed_to_remote branch_push_details clean_worktree
    local feature_dir spec_path plan_path tasks_path checklist_dir quickfix_path
    local spec_exists=false plan_exists=false tasks_exists=false
    local spec_title="" classification="" risk_level="" required_gates="" recommended_next_step=""
    local tasks_total=0 tasks_completed=0 tasks_incomplete=0
    local diff_ref lines_summary changed_files_count file_changes_json commit_log_json existing_pr_json checklists_json gate_artifacts_json gate_acknowledgements_json quickfix_json knowledge_json lifecycle_json
    local existing_pr=false existing_pr_number="" existing_pr_url="" existing_pr_title="" existing_pr_state="" existing_pr_draft=false

    repo_root=$(get_repo_root)
    remember_repo_root "$repo_root"
    current_branch=$(get_current_branch)
    target_branch="${BASE_BRANCH:-$(get_default_base_branch)}"
    local_head=$(git rev-parse HEAD 2>/dev/null || echo "")
    if [[ -n "$(git status --porcelain 2>/dev/null || true)" ]]; then
        dirty=true
    else
        dirty=false
    fi
    if [[ "$dirty" == "true" ]]; then
        clean_worktree=false
    else
        clean_worktree=true
    fi

    origin_exists=false
    remote_branch_exists=false
    branch_pushed_to_remote=false
    remote_head=""
    branch_push_details=""
    if git remote get-url origin >/dev/null 2>&1; then
        origin_exists=true
        remote_head=$(git ls-remote --heads origin "refs/heads/$current_branch" 2>/dev/null | awk 'NR==1 {print $1}')
        if [[ -n "$remote_head" ]]; then
            remote_branch_exists=true
        fi
    fi

    if [[ "$origin_exists" != true ]]; then
        branch_push_details="Remote 'origin' is not configured"
    elif [[ "$remote_branch_exists" != true ]]; then
        branch_push_details="Branch '$current_branch' has not been pushed to origin"
    elif [[ -n "$local_head" && "$local_head" == "$remote_head" ]]; then
        branch_pushed_to_remote=true
        branch_push_details="Branch '$current_branch' is pushed to origin"
    else
        branch_push_details="Push the latest commits from '$current_branch' to origin before creating a PR"
    fi

    if command -v "$DEVSPARK_PR_CLI" >/dev/null 2>&1; then
        cli_available=true
        if check_platform_auth; then
            auth_ok=true
        else
            auth_ok=false
        fi
    else
        cli_available=false
        auth_ok=false
    fi

    if [[ "$cli_available" == true && ( "$DEVSPARK_PLATFORM_NAME" == "github" || "$DEVSPARK_PLATFORM_NAME" == "azdo" ) ]]; then
        creation_supported=true
    else
        creation_supported=false
    fi

    feature_dir=$(find_feature_dir_by_prefix "$repo_root" "$current_branch")
    spec_path="$feature_dir/spec.md"
    plan_path="$feature_dir/plan.md"
    tasks_path="$feature_dir/tasks.md"
    checklist_dir="$feature_dir/checklists"

    [[ -f "$spec_path" ]] && spec_exists=true
    [[ -f "$plan_path" ]] && plan_exists=true
    [[ -f "$tasks_path" ]] && tasks_exists=true

    if [[ "$spec_exists" == true ]]; then
        spec_title=$(grep -m1 '^# ' "$spec_path" | sed 's/^# //' || true)
        classification=$(get_markdown_frontmatter_value "$spec_path" classification || true)
        risk_level=$(get_markdown_frontmatter_value "$spec_path" risk_level || true)
        required_gates=$(get_markdown_frontmatter_value "$spec_path" required_gates || true)
        recommended_next_step=$(get_markdown_frontmatter_value "$spec_path" recommended_next_step || true)
    fi

    if [[ "$tasks_exists" == true ]]; then
        IFS=$'\t' read -r tasks_total tasks_completed tasks_incomplete < <(count_tasks "$tasks_path")
    fi

    checklists_json=$(collect_checklists_json "$checklist_dir")
    gate_artifacts_json=$(scan_gate_artifacts_json "$feature_dir")
    gate_acknowledgements_json=$(collect_gate_acknowledgements_json "$tasks_path")
    quickfix_path=$(find_quickfix_record_for_branch "$repo_root" "$current_branch")
    quickfix_json=$(build_quickfix_json "$quickfix_path")

    if [[ "$spec_exists" != true && "$quickfix_json" != "null" ]]; then
        classification=$(echo "$quickfix_json" | jq -r '.classification // ""')
        risk_level=$(echo "$quickfix_json" | jq -r '.risk_level // ""')
        required_gates=$(echo "$quickfix_json" | jq -r '.required_gates // ""')
        recommended_next_step=$(echo "$quickfix_json" | jq -r '.recommended_next_step // ""')
        spec_title=$(echo "$quickfix_json" | jq -r '.title // ""')
        gate_acknowledgements_json=$(echo "$quickfix_json" | jq -c '[.gate_acknowledgements] | map(select(length > 0))')
    fi

    if git rev-parse --verify "origin/$target_branch" >/dev/null 2>&1; then
        git fetch origin "$target_branch" >/dev/null 2>&1 || true
        diff_ref="origin/$target_branch...HEAD"
    else
        diff_ref="HEAD~1...HEAD"
    fi
    lines_summary=$(git diff --shortstat "$diff_ref" 2>/dev/null || echo "")
    file_changes_json=$(git diff --name-status "$diff_ref" 2>/dev/null | \
        jq -R 'split("\t") |
            if length == 3 then {status: (.[0] | .[0:1]), path: .[2], from: .[1]}
            elif length >= 2 then {status: .[0], path: .[1]}
            else empty end' | \
        jq -s '.' 2>/dev/null || printf '[]\n')
    changed_files_count=$(printf '%s' "$file_changes_json" | jq 'length')
    commit_log_json=$(git log --format='%H%x1f%s%x1f%an%x1f%ai' -n 20 "$diff_ref" 2>/dev/null | \
        jq -R 'split("") | if length >= 4 then {hash: .[0], subject: .[1], author: .[2], date: .[3]} else empty end' | \
        jq -s '.' 2>/dev/null || printf '[]\n')

    resolve_knowledge_python || true
    knowledge_json=$(collect_knowledge_json "$repo_root" "$local_head")
    lifecycle_json=$(collect_lifecycle_json "$feature_dir")

    if [[ "$cli_available" == true && "$auth_ok" == true ]]; then
        if [[ "$DEVSPARK_PLATFORM_NAME" == "azdo" ]]; then
            local azorg azproject azrepo az_pr_json
            IFS=$'\t' read -r azorg azproject azrepo < <(get_azdo_repo_context)
            az_pr_json=$(az repos pr list --organization "https://dev.azure.com/$azorg" --project "$azproject" --repository "$azrepo" --source-branch "$current_branch" --status active --top 1 --output json 2>/dev/null | jq '.[0] // {}' 2>/dev/null || echo '{}')
            existing_pr_number=$(echo "$az_pr_json" | jq -r '.pullRequestId // empty')
            if [[ -n "$existing_pr_number" ]]; then
                existing_pr=true
                existing_pr_url="https://dev.azure.com/$azorg/$azproject/_git/$azrepo/pullrequest/$existing_pr_number"
                existing_pr_title=$(echo "$az_pr_json" | jq -r '.title // ""')
                existing_pr_state=$(echo "$az_pr_json" | jq -r '.status // ""')
                existing_pr_draft=$(echo "$az_pr_json" | jq -r '.isDraft // false')
            fi
        else
            existing_pr_json=$(gh pr list --head "$current_branch" --json number,url,title,state,isDraft --limit 1 2>/dev/null | jq '.[0] // {}' 2>/dev/null || echo '{}')
            existing_pr_number=$(echo "$existing_pr_json" | jq -r '.number // empty')
            if [[ -n "$existing_pr_number" ]]; then
                existing_pr=true
                existing_pr_url=$(echo "$existing_pr_json" | jq -r '.url // ""')
                existing_pr_title=$(echo "$existing_pr_json" | jq -r '.title // ""')
                existing_pr_state=$(echo "$existing_pr_json" | jq -r '.state // ""')
                existing_pr_draft=$(echo "$existing_pr_json" | jq -r '.isDraft // false')
            fi
        fi
    fi

    jq -n \
        --arg repo_root "$repo_root" \
        --arg current_branch "$current_branch" \
        --arg target_branch "$target_branch" \
        --arg spec_path "$spec_path" \
        --arg plan_path "$plan_path" \
        --arg tasks_path "$tasks_path" \
        --arg feature_dir "$feature_dir" \
        --arg checklist_dir "$checklist_dir" \
        --arg spec_title "$spec_title" \
        --arg classification "$classification" \
        --arg risk_level "$risk_level" \
        --arg required_gates "$required_gates" \
        --arg recommended_next_step "$recommended_next_step" \
        --arg lines_summary "$lines_summary" \
        --arg existing_pr_url "$existing_pr_url" \
        --arg existing_pr_title "$existing_pr_title" \
        --arg existing_pr_state "$existing_pr_state" \
        --arg local_head "$local_head" \
        --arg remote_head "$remote_head" \
        --arg branch_push_details "$branch_push_details" \
        --argjson dirty "$dirty" \
        --argjson clean_worktree "$clean_worktree" \
        --argjson auth_ok "$auth_ok" \
        --argjson cli_available "$cli_available" \
        --argjson creation_supported "$creation_supported" \
        --argjson origin_exists "$origin_exists" \
        --argjson remote_branch_exists "$remote_branch_exists" \
        --argjson branch_pushed_to_remote "$branch_pushed_to_remote" \
        --argjson spec_exists "$spec_exists" \
        --argjson plan_exists "$plan_exists" \
        --argjson tasks_exists "$tasks_exists" \
        --argjson tasks_total "$tasks_total" \
        --argjson tasks_completed "$tasks_completed" \
        --argjson tasks_incomplete "$tasks_incomplete" \
        --argjson changed_files_count "$changed_files_count" \
        --argjson existing_pr "$existing_pr" \
        --argjson existing_pr_number "${existing_pr_number:-0}" \
        --argjson existing_pr_draft "$([[ "$existing_pr_draft" == "true" ]] && echo true || echo false)" \
        --argjson commit_log "$commit_log_json" \
        --argjson file_changes "$file_changes_json" \
        --argjson checklists "$checklists_json" \
        --argjson gate_artifacts "$gate_artifacts_json" \
        --argjson gate_acknowledgements "$gate_acknowledgements_json" \
        --argjson quickfix_record "$quickfix_json" \
        --argjson knowledge "$knowledge_json" \
        --argjson lifecycle "$lifecycle_json" \
        '{
            repo_root: $repo_root,
            current_branch: $current_branch,
            target_branch: $target_branch,
            dirty_worktree: $dirty,
            prerequisites: {
                clean_worktree: $clean_worktree,
                branch_pushed_to_remote: $branch_pushed_to_remote
            },
            remote: {
                name: "origin",
                exists: $origin_exists,
                branch_exists: $remote_branch_exists,
                branch_pushed_to_remote: $branch_pushed_to_remote,
                local_head: $local_head,
                remote_head: $remote_head,
                details: $branch_push_details
            },
            cli_available: $cli_available,
            auth_ok: $auth_ok,
            creation_supported: $creation_supported,
            feature: {
                dir: $feature_dir,
                spec_path: $spec_path,
                plan_path: $plan_path,
                tasks_path: $tasks_path,
                checklist_dir: $checklist_dir,
                spec_exists: $spec_exists,
                plan_exists: $plan_exists,
                tasks_exists: $tasks_exists,
                spec_title: $spec_title,
                classification: $classification,
                risk_level: $risk_level,
                required_gates: $required_gates,
                recommended_next_step: $recommended_next_step,
                tasks_total: $tasks_total,
                tasks_completed: $tasks_completed,
                tasks_incomplete: $tasks_incomplete,
                checklists: $checklists,
                gate_artifacts: $gate_artifacts,
                gate_acknowledgements: $gate_acknowledgements
            },
            diff: {
                changed_files_count: $changed_files_count,
                lines_summary: $lines_summary,
                commit_log: $commit_log,
                file_changes: $file_changes
            },
            quickfix_record: $quickfix_record,
            knowledge: $knowledge,
            lifecycle: $lifecycle,
            existing_pr: {
                exists: $existing_pr,
                number: (if $existing_pr then $existing_pr_number else null end),
                url: $existing_pr_url,
                title: $existing_pr_title,
                state: $existing_pr_state,
                draft: $existing_pr_draft
            }
        }'
}

run_create_or_update() {
    local action="$1"
    local preflight_json body_value pr_to_edit gh_output pr_url pr_view_json
    preflight_json=$(collect_preflight)

    if [[ "$(echo "$preflight_json" | jq -r '.prerequisites.clean_worktree')" != "true" ]]; then
        json_error "Working tree has unmanaged changes" "Commit, stash, or discard all changes before creating or updating a PR"
        return 1
    fi
    if [[ "$(echo "$preflight_json" | jq -r '.prerequisites.branch_pushed_to_remote')" != "true" ]]; then
        json_error "Current branch is not pushed to remote" "$(echo "$preflight_json" | jq -r '.remote.details')"
        return 1
    fi
    if [[ "$(echo "$preflight_json" | jq -r '.knowledge.readiness')" == "blocked" ]]; then
        knowledge_blocked_error "$preflight_json"
        return 1
    fi
    if jq -e '[.lifecycle.failures[] | select(.code == "required-obligation-unresolved")] | length > 0' <<< "$preflight_json" >/dev/null; then
        obligation_blocked_error "$preflight_json"
        return 1
    fi
    if jq -e '.lifecycle.status == "unavailable" and .lifecycle.obligations_declared == true' <<< "$preflight_json" >/dev/null; then
        lifecycle_unavailable_error "$preflight_json"
        return 1
    fi

    if [[ "$(echo "$preflight_json" | jq -r '.creation_supported')" != "true" ]]; then
        json_error "Automated PR creation is not supported for platform '$DEVSPARK_PLATFORM_NAME'" "Supported: github (gh), azdo (az). Install and authenticate the platform CLI."
        return 1
    fi
    if [[ "$(echo "$preflight_json" | jq -r '.auth_ok')" != "true" ]]; then
        local auth_hint="Authenticate the $DEVSPARK_PR_CLI CLI"
        [[ "$DEVSPARK_PLATFORM_NAME" == "github" ]] && auth_hint="Run: gh auth login"
        [[ "$DEVSPARK_PLATFORM_NAME" == "azdo" ]] && auth_hint="Run: az login"
        json_error "$DEVSPARK_PLATFORM_DISPLAY CLI is not authenticated" "$auth_hint"
        return 1
    fi

    body_value=$(resolve_body)
    if [[ -z "$TITLE" || -z "$body_value" ]]; then
        json_error "Title and body are required for create/update mode" "Pass --title and --body or --body-file"
        return 1
    fi

    if [[ "$action" == "create" && "$(echo "$preflight_json" | jq -r '.existing_pr.exists')" == "true" ]]; then
        json_error "A PR already exists for this branch" "Use update mode or provide --pr-number"
        return 1
    fi

    if [[ "$DEVSPARK_PLATFORM_NAME" == "azdo" ]]; then
        local azorg azproject azrepo az_org_url az_id az_show base_branch cur_branch
        IFS=$'\t' read -r azorg azproject azrepo < <(get_azdo_repo_context)
        az_org_url="https://dev.azure.com/$azorg"
        base_branch="${BASE_BRANCH:-$(echo "$preflight_json" | jq -r '.target_branch')}"
        cur_branch=$(echo "$preflight_json" | jq -r '.current_branch')
        if [[ "$action" == "update" ]]; then
            pr_to_edit="$PR_NUMBER"
            [[ -z "$pr_to_edit" ]] && pr_to_edit=$(echo "$preflight_json" | jq -r '.existing_pr.number // empty')
            if [[ -z "$pr_to_edit" ]]; then json_error "No PR found to update" "Create a PR first or pass --pr-number"; return 1; fi
            az repos pr update --organization "$az_org_url" --id "$pr_to_edit" --title "$TITLE" --description "$body_value" >/dev/null 2>&1
            for reviewer in ${REVIEWERS[@]+"${REVIEWERS[@]}"}; do az repos pr reviewer add --organization "$az_org_url" --id "$pr_to_edit" --reviewers "$reviewer" >/dev/null 2>&1; done
            az_id="$pr_to_edit"
            az_show=$(az repos pr show --organization "$az_org_url" --id "$pr_to_edit" --output json 2>/dev/null)
        else
            local -a az_args=(repos pr create --organization "$az_org_url" --project "$azproject" --repository "$azrepo" --source-branch "$cur_branch" --target-branch "$base_branch" --title "$TITLE" --description "$body_value" --output json)
            $DRAFT && az_args+=(--draft true)
            for reviewer in ${REVIEWERS[@]+"${REVIEWERS[@]}"}; do az_args+=(--reviewers "$reviewer"); done
            az_show=$(az ${az_args[@]+"${az_args[@]}"} 2>/dev/null || true)
            az_id=$(echo "$az_show" | jq -r '.pullRequestId // empty')
            if [[ -z "$az_id" ]]; then json_error "Failed to create pull request" "az repos pr create did not return a pull request id"; return 1; fi
        fi
        pr_view_json=$(jq -n \
            --argjson number "${az_id:-0}" \
            --arg url "https://dev.azure.com/$azorg/$azproject/_git/$azrepo/pullrequest/$az_id" \
            --arg title "$(echo "$az_show" | jq -r '.title // ""')" \
            --arg state "$(echo "$az_show" | jq -r '.status // ""')" \
            --argjson draft "$(echo "$az_show" | jq '.isDraft // false')" \
            '{number:$number,url:$url,title:$title,state:$state,isDraft:$draft}')
    elif [[ "$action" == "update" ]]; then
        pr_to_edit="$PR_NUMBER"
        if [[ -z "$pr_to_edit" ]]; then
            pr_to_edit=$(echo "$preflight_json" | jq -r '.existing_pr.number // empty')
        fi
        if [[ -z "$pr_to_edit" ]]; then
            json_error "No PR found to update" "Create a PR first or pass --pr-number"
            return 1
        fi
        gh pr edit "$pr_to_edit" --title "$TITLE" --body "$body_value" --base "${BASE_BRANCH:-$(echo "$preflight_json" | jq -r '.target_branch')}" >/dev/null
        for reviewer in ${REVIEWERS[@]+"${REVIEWERS[@]}"}; do gh pr edit "$pr_to_edit" --add-reviewer "$reviewer" >/dev/null; done
        for label in ${LABELS[@]+"${LABELS[@]}"}; do gh pr edit "$pr_to_edit" --add-label "$label" >/dev/null; done
        for assignee in ${ASSIGNEES[@]+"${ASSIGNEES[@]}"}; do gh pr edit "$pr_to_edit" --add-assignee "$assignee" >/dev/null; done
        pr_view_json=$(gh pr view "$pr_to_edit" --json number,url,title,state,isDraft 2>/dev/null)
    else
        local -a gh_args=()
        gh_args+=(--title "$TITLE" --body "$body_value")
        gh_args+=(--base "${BASE_BRANCH:-$(echo "$preflight_json" | jq -r '.target_branch')}")
        if $DRAFT; then gh_args+=(--draft); fi
        for reviewer in ${REVIEWERS[@]+"${REVIEWERS[@]}"}; do gh_args+=(--reviewer "$reviewer"); done
        for label in ${LABELS[@]+"${LABELS[@]}"}; do gh_args+=(--label "$label"); done
        for assignee in ${ASSIGNEES[@]+"${ASSIGNEES[@]}"}; do gh_args+=(--assignee "$assignee"); done
        gh_output=$(gh pr create ${gh_args[@]+"${gh_args[@]}"} 2>/dev/null || true)
        pr_url=$(printf '%s\n' "$gh_output" | tail -n 1)
        if [[ -z "$pr_url" ]]; then
            json_error "Failed to create pull request" "$gh_output"
            return 1
        fi
        pr_view_json=$(gh pr view "$pr_url" --json number,url,title,state,isDraft 2>/dev/null)
    fi

    jq -n --arg action "$action" --arg checked_head "$(echo "$preflight_json" | jq -r '.remote.local_head')" --arg title "$(echo "$pr_view_json" | jq -r '.title')" --arg url "$(echo "$pr_view_json" | jq -r '.url')" --arg state "$(echo "$pr_view_json" | jq -r '.state')" --argjson number "$(echo "$pr_view_json" | jq '.number')" --argjson draft "$(echo "$pr_view_json" | jq '.isDraft // false')" '{status: "ok", action: $action, checked_head: $checked_head, pr_number: $number, url: $url, title: $title, state: $state, draft: $draft}'
}

main() {
    case "$MODE" in
        preflight)
            collect_preflight
            ;;
        create)
            run_create_or_update create
            ;;
        update)
            run_create_or_update update
            ;;
        *)
            json_error "Unknown mode" "$MODE"
            return 1
            ;;
    esac
}

main
