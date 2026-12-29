# Source this file in Bash to switch the current shell to a Vein selection.
vein_cd() {
    local selected
    selected=$(command vein pick "$@") || return
    # Help, version and JSON output should never be passed to cd.
    if [[ $selected == /* && $selected != *$'\n'* ]]; then
        builtin cd -- "$selected"
    else
        printf '%s\n' "$selected"
    fi
}
