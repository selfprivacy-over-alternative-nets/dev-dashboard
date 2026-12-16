#!/usr/bin/env bash
# The pre-commit hook keeps each diagram's picture in step with its JSON IN THE COMMIT (flow_requirements.md FR21), without a
# person running gen_flow_svg.py. In a throwaway clone of this checkout's files (no network, nothing here touched):
#   bash tools/test_diagram_hook.sh
set -euo pipefail
SRC=$(cd "$(dirname "$0")/.." && pwd)
T=$(mktemp -d); trap '[ -n "${KEEP:-}" ] && echo "kept: $T" || rm -rf "$T"' EXIT   # KEEP=1: the clone is kept, to look into
fails=0
ok(){ echo "  ok    $1"; }
bad(){ echo "  FAIL  $1"; fails=$((fails + 1)); }
check(){ if eval "$2"; then ok "$1"; else bad "$1"; fi; }

git clone -q "$SRC" "$T/r"
cd "$T/r"
git config user.name test; git config user.email test@example.invalid; git config commit.gpgsign false
# this checkout's own hook, renderer and diagrams, committed as the starting point (hooks still off)
cp "$SRC/.githooks/pre-commit" .githooks/pre-commit
cp "$SRC/docs/gen_flow_svg.py" "$SRC/docs/icons.svg" "$SRC/docs/gen_levels.py" docs/
rm -f docs/diagrams/*; cp "$SRC"/docs/diagrams/*.json docs/diagrams/
python3 docs/gen_flow_svg.py >/dev/null
git add -A .githooks docs; git commit -q --no-verify -m base --allow-empty
git config core.hooksPath .githooks

draw(){   # draw <commit> <id>: the picture gen_flow_svg.py makes of <id>.json as it is in <commit>
  local d; d=$(mktemp -d -p "$T"); mkdir -p "$d/docs/diagrams"
  git archive "$1" docs/gen_flow_svg.py docs/icons.svg docs/diagrams | tar -x -C "$d"
  python3 "$d/docs/gen_flow_svg.py" >/dev/null; cat "$d/docs/diagrams/$2.svg"
}
relabel(){   # relabel <file> <text>: the first node's label changed
  python3 - "$1" "$2" <<'EOF'
import json, sys
p, t = sys.argv[1], sys.argv[2]
d = json.load(open(p)); d["nodes"][0]["label"] = t
open(p, "w").write(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
EOF
}

echo "1. a JSON change alone → its picture in the same commit, drawn from it"
relabel docs/diagrams/registrar.json "Hook test one"
git add docs/diagrams/registrar.json && git commit -q -m one
check "registrar.svg is in the commit" "git show --name-only --format= HEAD | grep -qx docs/diagrams/registrar.svg"
check "the committed picture is the committed JSON's" "[ \"\$(git show HEAD:docs/diagrams/registrar.svg)\" = \"\$(draw HEAD registrar)\" ]"
check "it shows the new label" "git show HEAD:docs/diagrams/registrar.svg | grep -q 'Hook test one'"
check "the working tree is clean (its picture replaced too)" "[ -z \"\$(git status --porcelain)\" ]"
check "no other picture in the commit" "[ \"\$(git show --name-only --format= HEAD | sort | tr '\n' ' ')\" = 'docs/diagrams/registrar.json docs/diagrams/registrar.svg ' ]"

echo "2. the working tree holds a further, unstaged edit → the commit's picture is the STAGED JSON's"
relabel docs/diagrams/tunnels.json "Hook test staged"; git add docs/diagrams/tunnels.json
relabel docs/diagrams/tunnels.json "Hook test unstaged"
before=$(cat docs/diagrams/tunnels.svg)
git commit -q -m two
check "the committed picture shows the staged label" "git show HEAD:docs/diagrams/tunnels.svg | grep -q 'Hook test staged'"
check "…and not the unstaged one" "! git show HEAD:docs/diagrams/tunnels.svg | grep -q 'Hook test unstaged'"
check "the committed picture is the committed JSON's" "[ \"\$(git show HEAD:docs/diagrams/tunnels.svg)\" = \"\$(draw HEAD tunnels)\" ]"
check "the working tree's picture is left alone (its JSON differs)" "[ \"\$(cat docs/diagrams/tunnels.svg)\" = \"\$before\" ]"
check "the unstaged JSON edit is still there, unstaged" "git diff --quiet --cached && ! git diff --quiet -- docs/diagrams/tunnels.json"
git checkout -q -- docs/diagrams/tunnels.json docs/diagrams/tunnels.svg

echo "3. a new diagram → its picture added"
cp docs/diagrams/registrar.json docs/diagrams/hooktest.json; relabel docs/diagrams/hooktest.json "Hook test new"
git add docs/diagrams/hooktest.json && git commit -q -m three
check "hooktest.svg is in the commit" "git cat-file -e HEAD:docs/diagrams/hooktest.svg"
check "…drawn from its JSON" "[ \"\$(git show HEAD:docs/diagrams/hooktest.svg)\" = \"\$(draw HEAD hooktest)\" ]"

echo "4. a diagram deleted → its picture goes with it"
git rm -q docs/diagrams/hooktest.json && git commit -q -m four
check "hooktest.svg is gone from the commit" "! git cat-file -e HEAD:docs/diagrams/hooktest.svg 2>/dev/null"
check "…and from the working tree" "[ ! -e docs/diagrams/hooktest.svg ]"

echo "5. gen_levels.py changed → only its own picture, never the PlantUML one"
printf '\n# hook test\n' >> docs/gen_levels.py
git add docs/gen_levels.py && git commit -q -m five
check "the commit holds gen_levels.py and nothing but levels.svg besides" "[ -z \"\$(git show --name-only --format= HEAD | grep -vxE 'docs/gen_levels\.py|docs/levels\.svg' || true)\" ]"
check "the working tree is clean" "[ -z \"\$(git status --porcelain)\" ]"

echo "6. nothing of the diagrams staged → the hook does nothing"
echo "hook test" >> README.md
out=$(git commit -q -am six 2>&1)
check "no message, no picture" "[ -z \"\$out\" ] && [ \"\$(git show --name-only --format= HEAD)\" = README.md ]"

echo
[ "$fails" = 0 ] && echo "all passed" || { echo "$fails FAILED"; exit 1; }
