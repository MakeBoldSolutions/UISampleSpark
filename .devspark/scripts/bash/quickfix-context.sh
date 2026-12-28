#!/usr/bin/env bash
# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com
# Quickfix context gathering script
# Supports rapid bug fixes and small features without full spec overhead

set -e
set -u
set -o pipefail

SCRIPT_DIR="$(CDPATH="" cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

# Multi-app support
parse_app_context "$@" 2>/dev/null || true
if [[ -n "${DEVSPARK_APP_ID:-}" || "${DEVSPARK_REPO_SCOPE:-false}" == "true" ]]; then
    resolve_app_scope 2>/dev/null || true
    print_scope_summary >&2
fi

# Default values
JSON_MODE=false
QUICKFIX_ID=""
ACTION="create"
DESCRIPTION=""

# Parse arguments
while [[ $# -gt 0 ]]; do
    case "$1" in
        --json)
            JSON_MODE=true
            shift
            ;;
        complete)
            ACTION="complete"
            shift
            ;;
        list)
            ACTION="list"
            shift
            ;;
        QF-*|[0-9][0-9][0-9]-fix-*)
            QUICKFIX_ID="$1"
            shift
            ;;
        *)
            # Accumulate description
            if [[ -n "$DESCRIPTION" ]]; then
                DESCRIPTION="$DESCRIPTION $1"
            else
                DESCRIPTION="$1"
            fi
            shift
            ;;
    esac
done

# Get repository context
REPO_ROOT=$(get_repo_root)
CONSTITUTION_PATH="$REPO_ROOT/.knowledge/governance/constitution.md"
QUICKFIX_DIR="$REPO_ROOT/.devspark.work/quickfixes"
CURRENT_BRANCH=$(get_current_branch)
if [[ "$CURRENT_BRANCH" == release/* || "$CURRENT_BRANCH" =~ ^[0-9]+-hotfix- ]]; then
    printf '%s\n' '[quickfix] Use /devspark-release-hotfix for a deployed release, not quickfix.' >&2
    exit 1
fi

# Check constitution exists
CONSTITUTION_EXISTS="false"
if [[ -f "$CONSTITUTION_PATH" ]]; then
    CONSTITUTION_EXISTS="true"
fi

# Quickfix branch and record naming flows
# through the unified allocator + slug normalizer (same ones new-branch.sh
# uses), producing NNN-fix-<slug> instead of the legacy QF-YYYY-NNN. Legacy QF-YYYY-NNN records remain readable via the
# unified allocator's scan of both formats.
SLUG_SOURCE="${DESCRIPTION:-quickfix}"
SLUG=$(clean_branch_name "$SLUG_SOURCE")
SLUG=$(printf '%s' "$SLUG" | tr '-' '\n' | grep -v '^$' | head -4 | tr '\n' '-' | sed 's/-$//')
[[ -n "$SLUG" ]] || SLUG="quickfix"

NEXT_NUMBER=$(get_next_unified_index)
FEATURE_NUM=$(printf "%03d" "$((10#$NEXT_NUMBER))")
BRANCH_NAME="${FEATURE_NUM}-fix-${SLUG}"
NEXT_ID="$BRANCH_NAME"

# Detect git availability (needed to create the branch and commit the record)
HAS_GIT="false"
if has_git; then
    HAS_GIT="true"
fi

# Detect a push target so the branch can be published for team visibility
HAS_REMOTE="false"
if [[ "$HAS_GIT" == "true" ]]; then
    if [[ -n "$(git remote 2>/dev/null)" ]]; then
        HAS_REMOTE="true"
    fi
fi

# Get git user for attribution
GIT_USER="unknown"
if [[ "$HAS_GIT" == "true" ]]; then
    GIT_USER=$(git config user.name 2>/dev/null || echo "unknown")
fi

# Get timestamp
TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

# Auto-classify based on description keywords
CLASSIFICATION="minor-feature"
RISK_LEVEL="LOW"
MAX_EFFORT="4 hours"

if [[ -n "$DESCRIPTION" ]]; then
    DESC_LOWER=$(echo "$DESCRIPTION" | tr '[:upper:]' '[:lower:]')

    if [[ "$DESC_LOWER" =~ (urgent|critical|emergency|production|hotfix) ]]; then
        CLASSIFICATION="hotfix"
        RISK_LEVEL="HIGH"
        MAX_EFFORT="2 hours"
    elif [[ "$DESC_LOWER" =~ (fix|bug|error|crash|broken|issue|null|exception) ]]; then
        CLASSIFICATION="bug-fix"
        RISK_LEVEL="MEDIUM"
        MAX_EFFORT="4 hours"
    elif [[ "$DESC_LOWER" =~ (config|setting|environment|flag|env) ]]; then
        CLASSIFICATION="config-change"
        RISK_LEVEL="LOW"
        MAX_EFFORT="1 hour"
    elif [[ "$DESC_LOWER" =~ (doc|readme|comment|documentation) ]]; then
        CLASSIFICATION="docs-update"
        RISK_LEVEL="LOW"
        MAX_EFFORT="2 hours"
    fi
fi

# List existing quickfixes for list action
QUICKFIXES_JSON="[]"
if [[ -d "$QUICKFIX_DIR" ]]; then
    QUICKFIXES_JSON=$(ls "$QUICKFIX_DIR"/*.md 2>/dev/null | while read -r f; do
        basename "$f" .md
    done | jq -R -s 'split("\n") | map(select(. != ""))' 2>/dev/null) || true
    # ls fails when nothing matches, after jq has already printed [].
    [[ -n "$QUICKFIXES_JSON" ]] || QUICKFIXES_JSON="[]"
fi

# Output JSON if requested
if [[ "$JSON_MODE" == true ]]; then
    cat <<EOF
{
  "REPO_ROOT": "$REPO_ROOT",
  "CONSTITUTION_PATH": "$CONSTITUTION_PATH",
  "CONSTITUTION_EXISTS": $CONSTITUTION_EXISTS,
  "QUICKFIX_DIR": "$QUICKFIX_DIR",
  "CURRENT_BRANCH": "$CURRENT_BRANCH",
  "NEXT_ID": "$NEXT_ID",
  "BRANCH_NAME": "$BRANCH_NAME",
  "NUMBER": "$FEATURE_NUM",
  "SLUG": "$SLUG",
  "HAS_GIT": $HAS_GIT,
  "HAS_REMOTE": $HAS_REMOTE,
  "GIT_USER": "$GIT_USER",
  "TIMESTAMP": "$TIMESTAMP",
  "ACTION": "$ACTION",
  "QUICKFIX_ID": "$QUICKFIX_ID",
  "DESCRIPTION": $(echo "$DESCRIPTION" | jq -R -s '.'),
  "CLASSIFICATION": "$CLASSIFICATION",
  "RISK_LEVEL": "$RISK_LEVEL",
  "MAX_EFFORT": "$MAX_EFFORT",
  "QUICKFIXES": $QUICKFIXES_JSON
}
EOF
else
    # Human-readable output
    echo "Quickfix Context"
    echo "================"
    echo "Repository: $REPO_ROOT"
    echo "Constitution: $CONSTITUTION_PATH (exists: $CONSTITUTION_EXISTS)"
    echo "Quickfix Directory: $QUICKFIX_DIR"
    echo "Current Branch: $CURRENT_BRANCH"
    echo "Next ID: $NEXT_ID"
    echo "Branch Name: $BRANCH_NAME"
    echo "Number: $FEATURE_NUM"
    echo "Slug: $SLUG"
    echo "Action: $ACTION"
    if [[ -n "$DESCRIPTION" ]]; then
        echo "Description: $DESCRIPTION"
        echo "Classification: $CLASSIFICATION"
        echo "Risk Level: $RISK_LEVEL"
        echo "Max Effort: $MAX_EFFORT"
    fi
fi
