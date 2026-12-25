#!/usr/bin/env bash
# DESC: Assemble docs from fragments (docgen) + manage README<->CLAUDE.md symlinks
# Usage: ./dev docs [--link | --check]
#
# One canonical source per fact: authored prose lives in docs/_fragments/*.md and is
# injected into every surface via `frag:` docgen markers. Consumer guides keep ONE body
# under two discovery names: README.md (the real file) + CLAUDE.md (a symlink to it).
#
#   ./dev docs          assemble fragment bodies into the managed surfaces (docgen --update)
#   ./dev docs --link   create/repair the README -> CLAUDE.md symlinks for consumer guides
#   ./dev docs --check  GATE: bodies not drifted AND consumer-guide symlinks correct
source "$(dirname "$0")/lib/dev.sh"

# Markdown roots scanned for frag:/docgen markers: the surfaces the docs system manages.
# A file without markers is scanned as a harmless no-op.
DOCS_ROOTS=(
    README.md CLAUDE.md
    src
    demos/CLAUDE.md tests/CLAUDE.md
    docs/PRIMITIVES.md docs/DATA_PATTERNS.md docs/ARCHITECTURE.md
    docs/MODE_RESOLUTION.md
    docs/guides demos/slides
)
DOCS_STORE="docs/.extract/docs-system.v1.json"
# Consumer guides: README.md is the real body; CLAUDE.md is a symlink to it.
CONSUMER_GUIDES=(src/painted src/painted/views src/painted/tui src/painted/cli)

_docgen() {
    run_uv python -m tools.docgen "$@" --roots "${DOCS_ROOTS[@]}" --snippets-out "$DOCS_STORE"
}

link_guides() {
    local made=0
    for dir in "${CONSUMER_GUIDES[@]}"; do
        local readme="$PROJECT_ROOT/$dir/README.md"
        local claude="$PROJECT_ROOT/$dir/CLAUDE.md"
        [ -f "$readme" ] || continue   # not collapsed yet — skip
        if [ -L "$claude" ]; then
            [ "$(readlink "$claude")" = "README.md" ] && continue
            echo "  fix:  $dir/CLAUDE.md -> README.md"
            rm "$claude"; ln -s README.md "$claude"; made=1
        elif [ -e "$claude" ]; then
            echo "  ERROR: $dir/CLAUDE.md is a real file, not a symlink (refusing to clobber)"
            return 1
        else
            echo "  link: $dir/CLAUDE.md -> README.md"
            ln -s README.md "$claude"; made=1
        fi
    done
    [ $made -eq 0 ] && echo "  symlinks already correct"
    return 0
}

check_links() {
    local bad=0
    for dir in "${CONSUMER_GUIDES[@]}"; do
        local readme="$PROJECT_ROOT/$dir/README.md"
        local claude="$PROJECT_ROOT/$dir/CLAUDE.md"
        [ -f "$readme" ] || continue
        if [ ! -L "$claude" ] || [ "$(readlink "$claude")" != "README.md" ]; then
            echo "  MISSING/WRONG symlink: $dir/CLAUDE.md -> README.md"
            bad=1
        fi
    done
    return $bad
}

main() {
    cd "$PROJECT_ROOT"
    case "${1:-}" in
        --link)
            step "Link"; echo; link_guides && ok || { fail; exit 1; }
            ;;
        --check)
            step "Bodies"; _docgen --check > /dev/null 2>&1 && ok || { fail; _docgen --check; exit 1; }
            step "Symlinks"; check_links > /dev/null 2>&1 && ok || { fail; check_links; exit 1; }
            ;;
        "")
            step "Assemble"; _docgen --update > /dev/null 2>&1 && ok || { fail; _docgen --update; exit 1; }
            ;;
        --help|-h)
            echo "Usage: ./dev docs [--link | --check]"; exit 0
            ;;
        *)
            echo "Unknown option: $1"; echo "Usage: ./dev docs [--link | --check]"; exit 1
            ;;
    esac
}

main "$@"
