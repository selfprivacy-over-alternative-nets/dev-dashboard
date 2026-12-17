#!/usr/bin/env bash
# Draw every picture in docs/ from its source, DETERMINISTICALLY: each docs/gen_*.py (pure stdlib) writes its own .svg —
# gen_flow_svg.py every docs/diagrams/<id>.svg from its <id>.json, gen_levels.py levels.svg, gen_l3_coverage.py l3-coverage.svg.
# Used by the diagrams CI workflow (.github/workflows/diagrams.yml); the pre-commit hook (.githooks/pre-commit) runs the
# generator a commit needs. (The PlantUML diagrams are gone since 2026-12-17: the diagram site, flow.html, replaces them.)
#
#   bash docs/render-diagrams.sh
set -euo pipefail
DOCS=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

shopt -s nullglob
for gen in "$DOCS"/gen_*.py; do
  echo "running $(basename "$gen")…"
  python3 "$gen"
done
echo "done → $DOCS/*.svg"
