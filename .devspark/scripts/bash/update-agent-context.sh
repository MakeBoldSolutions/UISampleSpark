#!/usr/bin/env bash
# DevSpark - (c) 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com

# Update agent context files with information from plan.md
#
# This script maintains AI agent context files by parsing feature specifications 
# and updating agent-specific configuration files with project information.
#
# MAIN FUNCTIONS:
# 1. Environment Validation
#    - Verifies git repository structure and branch information
#    - Checks for required plan.md files and templates
#    - Validates file permissions and accessibility
#
# 2. Plan Data Extraction
#    - Parses plan.md files to extract project metadata
#    - Identifies language/version, frameworks, databases, and project types
#    - Handles missing or incomplete specification data gracefully
#
# 3. Agent File Management
#    - Creates new agent context files from templates when needed
#    - Updates existing agent files with new project information
#    - Preserves manual additions and custom configurations
#    - Supports multiple AI agent formats and directory structures
#
# 4. Content Generation
#    - Generates language-specific build/test commands
#    - Creates appropriate project directory structures
#    - Updates technology stacks and recent changes sections
#    - Maintains consistent formatting and timestamps
#
# 5. Multi-Agent Support
#    - Handles agent-specific file paths and naming conventions
#    - Supports: Claude, Gemini, Copilot, Cursor, Qwen, opencode, Codex, Windsurf, Kilo Code, Auggie CLI, Roo Code, CodeBuddy CLI, Qoder CLI, Amp, SHAI, Amazon Q Developer CLI, or Antigravity
#    - Can update single agents or all existing agent files
#    - Creates default Claude file if no agent files exist
#
# Usage: ./update-agent-context.sh [agent_type]
# Agent types: claude|gemini|copilot|cursor-agent|qwen|opencode|codex|windsurf|kilocode|auggie|roo|codebuddy|amp|shai|q|bob|qodercli|antigravity
# Leave empty to update all existing agent files

set -e

# Enable strict error handling
set -u
set -o pipefail

#==============================================================================
# Configuration and Global Variables
#==============================================================================

# Get script directory and load common functions
SCRIPT_DIR="$(CDPATH="" cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.sh"

# Multi-app support (T095c)
parse_app_context "$@" 2>/dev/null || true
if [[ -n "${DEVSPARK_APP_ID:-}" || "${DEVSPARK_REPO_SCOPE:-false}" == "true" ]]; then
    resolve_app_scope 2>/dev/null || true
    print_scope_summary >&2
fi

# Get all paths and variables from common functions
eval "$(get_feature_paths)"  # Alias for compatibility with existing code
NEW_PLAN="$IMPL_PLAN"
AGENT_TYPE="${1:-}"

AGENT_REGISTRY_FILE="$REPO_ROOT/agents-registry.json"
SHARED_AGENT_CONTEXT_FILE="$REPO_ROOT/AGENTS.md"
SHARED_CONTEXT_START="<!-- DEVSPARK SHARED CONTEXT:START -->"
SHARED_CONTEXT_END="<!-- DEVSPARK SHARED CONTEXT:END -->"

# Template file
TEMPLATE_FILE="$REPO_ROOT/.devspark.work/templates/agent-file-template.md"

# Global variables for parsed plan data
NEW_LANG=""
NEW_FRAMEWORK=""
NEW_DB=""
NEW_PROJECT_TYPE=""

#==============================================================================
# Utility Functions
#==============================================================================

log_info() {
    echo "INFO: $1"
}

log_success() {
    echo "✓ $1"
}

log_error() {
    echo "ERROR: $1" >&2
}

log_warning() {
    echo "WARNING: $1" >&2
}

get_agent_name() {
    local agent_key="$1"
    jq -r --arg key "$agent_key" '.agents[] | select(.key == $key) | .name' "$AGENT_REGISTRY_FILE"
}

get_agent_target_file() {
    local agent_key="$1"
    local relative_path
    relative_path=$(jq -r --arg key "$agent_key" '.agents[] | select(.key == $key) | .context_file' "$AGENT_REGISTRY_FILE")
    [[ -n "$relative_path" && "$relative_path" != "null" ]] || return 1
    printf '%s/%s\n' "$REPO_ROOT" "$relative_path"
}

get_agent_keys() {
    jq -r '.agents[].key' "$AGENT_REGISTRY_FILE"
}

refresh_shared_context_block() {
    local target_file="$1"

    [[ -f "$SHARED_AGENT_CONTEXT_FILE" ]] || return 0
    [[ "$target_file" != "$SHARED_AGENT_CONTEXT_FILE" ]] || return 0

    local temp_file
    temp_file=$(mktemp) || {
        log_error "Failed to create temporary file for shared context refresh"
        return 1
    }

    awk -v start="$SHARED_CONTEXT_START" -v end="$SHARED_CONTEXT_END" '
        $0 == start { skipping=1; next }
        $0 == end { skipping=0; next }
        !skipping { print }
    ' "$target_file" > "$temp_file"

    {
        cat "$temp_file"
        printf '\n%s\n' "$SHARED_CONTEXT_START"
        cat "$SHARED_AGENT_CONTEXT_FILE"
        printf '\n%s\n' "$SHARED_CONTEXT_END"
    } > "$temp_file.rendered"

    mv "$temp_file.rendered" "$target_file"
    rm -f "$temp_file"
}

# Cleanup function for temporary files
cleanup() {
    local exit_code=$?
    rm -f /tmp/agent_update_*_$$
    rm -f /tmp/manual_additions_$$
    exit $exit_code
}

# Set up cleanup trap
trap cleanup EXIT INT TERM

#==============================================================================
# Validation Functions
#==============================================================================

validate_environment() {
    # Check if we have a current branch/feature (git or non-git)
    if [[ -z "$CURRENT_BRANCH" ]]; then
        log_error "Unable to determine current feature"
        if [[ "$HAS_GIT" == "true" ]]; then
            log_info "Make sure you're on a feature branch"
        else
            log_info "Set DEVSPARK_FEATURE environment variable or create a feature first"
        fi
        exit 1
    fi
    
    # Check if plan.md exists
    if [[ ! -f "$NEW_PLAN" ]]; then
        log_error "No plan.md found at $NEW_PLAN"
        log_info "Make sure you're working on a feature with a corresponding spec directory"
        if [[ "$HAS_GIT" != "true" ]]; then
            log_info "Use: export DEVSPARK_FEATURE=your-feature-name or create a new feature first"
        fi
        exit 1
    fi
    
    if [[ ! -f "$AGENT_REGISTRY_FILE" ]]; then
        log_error "Agent registry not found at $AGENT_REGISTRY_FILE"
        exit 1
    fi

    # Check if template exists (needed for new files)
    if [[ ! -f "$TEMPLATE_FILE" ]]; then
        log_warning "Template file not found at $TEMPLATE_FILE"
        log_warning "Creating new agent files will fail"
    fi

    if [[ ! -f "$SHARED_AGENT_CONTEXT_FILE" ]]; then
        log_warning "Shared agent context not found at $SHARED_AGENT_CONTEXT_FILE"
    fi
}

#==============================================================================
# Plan Parsing Functions
#==============================================================================

extract_plan_field() {
    local field_pattern="$1"
    local plan_file="$2"

    [[ -f "$plan_file" ]] || { echo ""; return 0; }

    # Values may be hard-wrapped onto following lines; join them back onto one line.
    awk -v pat="$field_pattern" '
        BEGIN { needle = "**" pat "**: " }
        index($0, needle) == 1 {
            value = substr($0, length(needle) + 1)
            while ((getline nextline) > 0) {
                if (nextline ~ /^[[:space:]]*$/) break
                if (nextline ~ /^[[:space:]]*(\*\*|#|[-*+][[:space:]]|[0-9]+\.[[:space:]]|\||>)/) break
                sub(/^[[:space:]]+/, "", nextline)
                sub(/[[:space:]]+$/, "", nextline)
                value = value " " nextline
            }
            sub(/^[[:space:]]+/, "", value)
            sub(/[[:space:]]+$/, "", value)
            if (value == "NEEDS CLARIFICATION" || value == "N/A") next
            print value
            exit
        }
    ' "$plan_file" 2>/dev/null || echo ""
}

parse_plan_data() {
    local plan_file="$1"
    
    if [[ ! -f "$plan_file" ]]; then
        log_error "Plan file not found: $plan_file"
        return 1
    fi
    
    if [[ ! -r "$plan_file" ]]; then
        log_error "Plan file is not readable: $plan_file"
        return 1
    fi
    
    log_info "Parsing plan data from $plan_file"
    
    NEW_LANG=$(extract_plan_field "Language/Version" "$plan_file")
    NEW_FRAMEWORK=$(extract_plan_field "Primary Dependencies" "$plan_file")
    NEW_DB=$(extract_plan_field "Storage" "$plan_file")
    NEW_PROJECT_TYPE=$(extract_plan_field "Project Type" "$plan_file")
    
    # Log what we found
    if [[ -n "$NEW_LANG" ]]; then
        log_info "Found language: $NEW_LANG"
    else
        log_warning "No language information found in plan"
    fi
    
    if [[ -n "$NEW_FRAMEWORK" ]]; then
        log_info "Found framework: $NEW_FRAMEWORK"
    fi
    
    if [[ -n "$NEW_DB" ]] && [[ "$NEW_DB" != "N/A" ]]; then
        log_info "Found database: $NEW_DB"
    fi
    
    if [[ -n "$NEW_PROJECT_TYPE" ]]; then
        log_info "Found project type: $NEW_PROJECT_TYPE"
    fi
}

format_technology_stack() {
    local lang="$1"
    local framework="$2"
    local parts=()
    
    # Add non-empty parts
    [[ -n "$lang" && "$lang" != "NEEDS CLARIFICATION" ]] && parts+=("$lang")
    [[ -n "$framework" && "$framework" != "NEEDS CLARIFICATION" && "$framework" != "N/A" ]] && parts+=("$framework")
    
    # Join with proper formatting
    if [[ ${#parts[@]} -eq 0 ]]; then
        echo ""
    elif [[ ${#parts[@]} -eq 1 ]]; then
        echo "${parts[0]}"
    else
        # Join multiple parts with " + "
        local result="${parts[0]}"
        for ((i=1; i<${#parts[@]}; i++)); do
            result="$result + ${parts[i]}"
        done
        echo "$result"
    fi
}

#==============================================================================
# Template and Content Generation Functions
#==============================================================================

get_project_structure() {
    local project_type="$1"
    
    if [[ "$project_type" == *"web"* ]]; then
        echo "backend/\\nfrontend/\\ntests/"
    else
        echo "src/\\ntests/"
    fi
}

get_commands_for_language() {
    local lang="$1"
    
    case "$lang" in
        *"Python"*)
            echo "cd src && pytest && ruff check ."
            ;;
        *"Rust"*)
            echo "cargo test && cargo clippy"
            ;;
        *"JavaScript"*|*"TypeScript"*)
            echo "npm test && npm run lint"
            ;;
        *)
            echo "# Add commands for $lang"
            ;;
    esac
}

get_language_conventions() {
    local lang="$1"
    echo "$lang: Follow standard conventions"
}

# Escape a value for safe use on the *replacement* side of a `sed s|...|...|`
# expression. On that side `&` expands to the matched text and the `|` delimiter
# terminates the expression, so an unescaped value like `cd src && pytest` would
# turn every `&` into the matched placeholder (producing literal
# "[ONLY COMMANDS FOR ACTIVE TECHNOLOGIES]" text in the output). Backslashes are
# intentionally left untouched so the later "\n" -> newline conversion still works.
_escape_sed_repl() {
    printf '%s' "$1" | sed 's/[&|]/\\&/g'
}

create_new_agent_file() {
    local target_file="$1"
    local temp_file="$2"
    local project_name="$3"
    local current_date="$4"
    
    if [[ ! -f "$TEMPLATE_FILE" ]]; then
        log_error "Template not found at $TEMPLATE_FILE"
        return 1
    fi
    
    if [[ ! -r "$TEMPLATE_FILE" ]]; then
        log_error "Template file is not readable: $TEMPLATE_FILE"
        return 1
    fi
    
    log_info "Creating new agent context file from template..."
    
    if ! cp "$TEMPLATE_FILE" "$temp_file"; then
        log_error "Failed to copy template file"
        return 1
    fi
    
    # Replace template placeholders
    #
    # All dynamic values below are used on the *replacement* side of `sed`, so
    # they are passed through `_escape_sed_repl` to neutralize `&` and the `|`
    # delimiter. See the helper for why (this fixes garbled "## Commands" output).
    local project_structure
    project_structure=$(_escape_sed_repl "$(get_project_structure "$NEW_PROJECT_TYPE")")

    local commands
    commands=$(_escape_sed_repl "$(get_commands_for_language "$NEW_LANG")")

    local language_conventions
    language_conventions=$(_escape_sed_repl "$(get_language_conventions "$NEW_LANG")")

    local project_name_esc
    project_name_esc=$(_escape_sed_repl "$project_name")

    # Build technology stack and recent change strings from raw values, then
    # escape the finished strings for use as sed replacements.
    local tech_stack
    if [[ -n "$NEW_LANG" && -n "$NEW_FRAMEWORK" ]]; then
        tech_stack="- $NEW_LANG + $NEW_FRAMEWORK ($CURRENT_BRANCH)"
    elif [[ -n "$NEW_LANG" ]]; then
        tech_stack="- $NEW_LANG ($CURRENT_BRANCH)"
    elif [[ -n "$NEW_FRAMEWORK" ]]; then
        tech_stack="- $NEW_FRAMEWORK ($CURRENT_BRANCH)"
    else
        tech_stack="- ($CURRENT_BRANCH)"
    fi
    tech_stack=$(_escape_sed_repl "$tech_stack")

    local recent_change
    if [[ -n "$NEW_LANG" && -n "$NEW_FRAMEWORK" ]]; then
        recent_change="- $CURRENT_BRANCH: Added $NEW_LANG + $NEW_FRAMEWORK"
    elif [[ -n "$NEW_LANG" ]]; then
        recent_change="- $CURRENT_BRANCH: Added $NEW_LANG"
    elif [[ -n "$NEW_FRAMEWORK" ]]; then
        recent_change="- $CURRENT_BRANCH: Added $NEW_FRAMEWORK"
    else
        recent_change="- $CURRENT_BRANCH: Added"
    fi
    recent_change=$(_escape_sed_repl "$recent_change")

    local substitutions=(
        "s|\[PROJECT NAME\]|$project_name_esc|"
        "s|\[DATE\]|$current_date|"
        "s|\[EXTRACTED FROM ALL PLAN.MD FILES\]|$tech_stack|"
        "s|\[ACTUAL STRUCTURE FROM PLANS\]|$project_structure|g"
        "s|\[ONLY COMMANDS FOR ACTIVE TECHNOLOGIES\]|$commands|"
        "s|\[LANGUAGE-SPECIFIC, ONLY FOR LANGUAGES IN USE\]|$language_conventions|"
        "s|\[LAST 3 FEATURES AND WHAT THEY ADDED\]|$recent_change|"
    )
    
    for substitution in ${substitutions[@]+"${substitutions[@]}"}; do
        if ! sed -i.bak -e "$substitution" "$temp_file"; then
            log_error "Failed to perform substitution: $substitution"
            rm -f "$temp_file" "$temp_file.bak"
            return 1
        fi
    done
    
    # Convert \n sequences to actual newlines
    newline=$(printf '\n')
    sed -i.bak2 "s/\\\\n/${newline}/g" "$temp_file"
    
    # Clean up backup files
    rm -f "$temp_file.bak" "$temp_file.bak2"
    
    return 0
}




update_existing_agent_file() {
    local target_file="$1"
    local current_date="$2"
    
    log_info "Updating existing agent context file..."
    
    # Use a single temporary file for atomic update
    local temp_file
    temp_file=$(mktemp) || {
        log_error "Failed to create temporary file"
        return 1
    }
    
    # Process the file in one pass
    local tech_stack
    tech_stack=$(format_technology_stack "$NEW_LANG" "$NEW_FRAMEWORK")
    local new_tech_entries=()
    local new_change_entry=""
    
    # Prepare new technology entries
    if [[ -n "$tech_stack" ]] && ! grep -q "$tech_stack" "$target_file"; then
        new_tech_entries+=("- $tech_stack ($CURRENT_BRANCH)")
    fi
    
    if [[ -n "$NEW_DB" ]] && [[ "$NEW_DB" != "N/A" ]] && [[ "$NEW_DB" != "NEEDS CLARIFICATION" ]] && ! grep -q "$NEW_DB" "$target_file"; then
        new_tech_entries+=("- $NEW_DB ($CURRENT_BRANCH)")
    fi
    
    # Prepare new change entry
    if [[ -n "$tech_stack" ]]; then
        new_change_entry="- $CURRENT_BRANCH: Added $tech_stack"
    elif [[ -n "$NEW_DB" ]] && [[ "$NEW_DB" != "N/A" ]] && [[ "$NEW_DB" != "NEEDS CLARIFICATION" ]]; then
        new_change_entry="- $CURRENT_BRANCH: Added $NEW_DB"
    fi
    
    # Check if sections exist in the file
    local has_active_technologies=0
    local has_recent_changes=0
    
    if grep -q "^## Active Technologies" "$target_file" 2>/dev/null; then
        has_active_technologies=1
    fi
    
    if grep -q "^## Recent Changes" "$target_file" 2>/dev/null; then
        has_recent_changes=1
    fi
    
    # Process file line by line
    local in_tech_section=false
    local in_changes_section=false
    local tech_entries_added=false
    local existing_changes_count=0

    # Appends a blank line unless the buffer already ends with one.
    append_blank_separator() {
        if [[ -s "$temp_file" ]] && [[ -n "$(tail -n 1 "$temp_file")" ]]; then
            echo "" >> "$temp_file"
        fi
    }

    while IFS= read -r line || [[ -n "$line" ]]; do
        # Handle Active Technologies section
        if [[ "$line" == "## Active Technologies" ]]; then
            echo "$line" >> "$temp_file"
            in_tech_section=true
            continue
        elif [[ $in_tech_section == true ]] && [[ "$line" =~ ^##[[:space:]] ]]; then
            # Add new tech entries before closing the section
            if [[ $tech_entries_added == false ]] && [[ ${#new_tech_entries[@]} -gt 0 ]]; then
                append_blank_separator
                printf '%s\n' ${new_tech_entries[@]+"${new_tech_entries[@]}"} >> "$temp_file"
                tech_entries_added=true
            fi
            append_blank_separator
            echo "$line" >> "$temp_file"
            in_tech_section=false
            continue
        elif [[ $in_tech_section == true ]] && [[ -z "$line" ]]; then
            # Add new tech entries after the blank line that follows the heading
            if [[ $tech_entries_added == false ]] && [[ ${#new_tech_entries[@]} -gt 0 ]]; then
                append_blank_separator
                printf '%s\n' ${new_tech_entries[@]+"${new_tech_entries[@]}"} >> "$temp_file"
                tech_entries_added=true
                continue
            fi
            append_blank_separator
            continue
        elif [[ $in_tech_section == true ]] && [[ "$line" != "- "* ]]; then
            if [[ $tech_entries_added == false ]] && [[ ${#new_tech_entries[@]} -gt 0 ]]; then
                append_blank_separator
                printf '%s\n' ${new_tech_entries[@]+"${new_tech_entries[@]}"} >> "$temp_file"
                tech_entries_added=true
            fi
            append_blank_separator
            echo "$line" >> "$temp_file"
            in_tech_section=false
            continue
        fi
        
        # Handle Recent Changes section
        if [[ "$line" == "## Recent Changes" ]]; then
            echo "$line" >> "$temp_file"
            # Add new change entry after a blank line so the heading stays separated
            if [[ -n "$new_change_entry" ]]; then
                echo "" >> "$temp_file"
                echo "$new_change_entry" >> "$temp_file"
            fi
            in_changes_section=true
            continue
        elif [[ $in_changes_section == true ]] && [[ -z "$line" ]]; then
            continue
        elif [[ $in_changes_section == true ]] && [[ "$line" == "- "* ]]; then
            # Keep only first 2 existing changes
            if [[ $existing_changes_count -lt 2 ]]; then
                append_blank_separator
                echo "$line" >> "$temp_file"
                ((existing_changes_count++))
            fi
            continue
        elif [[ $in_changes_section == true ]]; then
            append_blank_separator
            echo "$line" >> "$temp_file"
            in_changes_section=false
            continue
        fi
        
        # Update timestamp
        if [[ "$line" =~ \*\*Last\ updated\*\*:.*[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] ]]; then
            echo "$line" | sed "s/[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]/$current_date/" >> "$temp_file"
        else
            echo "$line" >> "$temp_file"
        fi
    done < "$target_file"
    
    # Post-loop check: if we're still in the Active Technologies section and haven't added new entries
    if [[ $in_tech_section == true ]] && [[ $tech_entries_added == false ]] && [[ ${#new_tech_entries[@]} -gt 0 ]]; then
        append_blank_separator
        printf '%s\n' ${new_tech_entries[@]+"${new_tech_entries[@]}"} >> "$temp_file"
        tech_entries_added=true
    fi
    
    # If sections don't exist, add them at the end of the file
    if [[ $has_active_technologies -eq 0 ]] && [[ ${#new_tech_entries[@]} -gt 0 ]]; then
        echo "" >> "$temp_file"
        echo "## Active Technologies" >> "$temp_file"
        printf '%s\n' ${new_tech_entries[@]+"${new_tech_entries[@]}"} >> "$temp_file"
        tech_entries_added=true
    fi
    
    if [[ $has_recent_changes -eq 0 ]] && [[ -n "$new_change_entry" ]]; then
        echo "" >> "$temp_file"
        echo "## Recent Changes" >> "$temp_file"
        echo "$new_change_entry" >> "$temp_file"
    fi
    
    # Move temp file to target atomically
    if ! mv "$temp_file" "$target_file"; then
        log_error "Failed to update target file"
        rm -f "$temp_file"
        return 1
    fi

    if ! refresh_shared_context_block "$target_file"; then
        log_error "Failed to refresh shared context block in $target_file"
        return 1
    fi
    
    return 0
}
#==============================================================================
# Main Agent File Update Function
#==============================================================================

update_agent_file() {
    local target_file="$1"
    local agent_name="$2"
    
    if [[ -z "$target_file" ]] || [[ -z "$agent_name" ]]; then
        log_error "update_agent_file requires target_file and agent_name parameters"
        return 1
    fi
    
    log_info "Updating $agent_name context file: $target_file"
    
    local project_name
    project_name=$(basename "$REPO_ROOT")
    local current_date
    current_date=$(date +%Y-%m-%d)
    
    # Create directory if it doesn't exist
    local target_dir
    target_dir=$(dirname "$target_file")
    if [[ ! -d "$target_dir" ]]; then
        if ! mkdir -p "$target_dir"; then
            log_error "Failed to create directory: $target_dir"
            return 1
        fi
    fi
    
    if [[ ! -f "$target_file" ]]; then
        # Create new file from template
        local temp_file
        temp_file=$(mktemp) || {
            log_error "Failed to create temporary file"
            return 1
        }
        
        if create_new_agent_file "$target_file" "$temp_file" "$project_name" "$current_date"; then
            if mv "$temp_file" "$target_file"; then
                log_success "Created new $agent_name context file"
            else
                log_error "Failed to move temporary file to $target_file"
                rm -f "$temp_file"
                return 1
            fi
        else
            log_error "Failed to create new agent file"
            rm -f "$temp_file"
            return 1
        fi
    else
        # Update existing file
        if [[ ! -r "$target_file" ]]; then
            log_error "Cannot read existing file: $target_file"
            return 1
        fi
        
        if [[ ! -w "$target_file" ]]; then
            log_error "Cannot write to existing file: $target_file"
            return 1
        fi
        
        if update_existing_agent_file "$target_file" "$current_date"; then
            log_success "Updated existing $agent_name context file"
        else
            log_error "Failed to update existing agent file"
            return 1
        fi
    fi
    
    return 0
}

#==============================================================================
# Agent Selection and Processing
#==============================================================================

update_specific_agent() {
    local agent_type="$1"

    local target_file
    local agent_name
    target_file=$(get_agent_target_file "$agent_type") || {
        log_error "Unknown agent type '$agent_type'"
        log_error "Expected: $(get_agent_keys | paste -sd'|' -)"
        exit 1
    }
    agent_name=$(get_agent_name "$agent_type")
    update_agent_file "$target_file" "$agent_name"
}

update_all_existing_agents() {
    local found_agent=false

    local seen_targets='|'
    local agent_key
    while IFS= read -r agent_key; do
        local target_file
        local agent_name
        target_file=$(get_agent_target_file "$agent_key") || continue
        agent_name=$(get_agent_name "$agent_key")
        if [[ "$seen_targets" == *"|$target_file|"* ]]; then
            continue
        fi
        seen_targets+="$target_file|"
        if [[ -f "$target_file" ]]; then
            update_agent_file "$target_file" "$agent_name"
            found_agent=true
        fi
    done < <(get_agent_keys)
    
    # If no agent files exist, create a default Claude file
    if [[ "$found_agent" == false ]]; then
        log_info "No existing agent files found, creating default Claude file..."
        update_agent_file "$REPO_ROOT/CLAUDE.md" "Claude Code"
    fi
}
print_summary() {
    echo
    log_info "Summary of changes:"
    
    if [[ -n "$NEW_LANG" ]]; then
        echo "  - Added language: $NEW_LANG"
    fi
    
    if [[ -n "$NEW_FRAMEWORK" ]]; then
        echo "  - Added framework: $NEW_FRAMEWORK"
    fi
    
    if [[ -n "$NEW_DB" ]] && [[ "$NEW_DB" != "N/A" ]]; then
        echo "  - Added database: $NEW_DB"
    fi
    
    echo

    log_info "Usage: $0 [$(get_agent_keys | paste -sd'|' -)]"
}

#==============================================================================
# Main Execution
#==============================================================================

main() {
    # Validate environment before proceeding
    validate_environment
    
    log_info "=== Updating agent context files for feature $CURRENT_BRANCH ==="
    
    # Parse the plan file to extract project information
    if ! parse_plan_data "$NEW_PLAN"; then
        log_error "Failed to parse plan data"
        exit 1
    fi
    
    # Process based on agent type argument
    local success=true
    
    if [[ -z "$AGENT_TYPE" ]]; then
        # No specific agent provided - update all existing agent files
        log_info "No agent specified, updating all existing agent files..."
        if ! update_all_existing_agents; then
            success=false
        fi
    else
        # Specific agent provided - update only that agent
        log_info "Updating specific agent: $AGENT_TYPE"
        if ! update_specific_agent "$AGENT_TYPE"; then
            success=false
        fi
    fi
    
    # Print summary
    print_summary
    
    if [[ "$success" == true ]]; then
        log_success "Agent context update completed successfully"
        exit 0
    else
        log_error "Agent context update completed with errors"
        exit 1
    fi
}

# Execute main function if script is run directly
if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
    main "$@"
fi

