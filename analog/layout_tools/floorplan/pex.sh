#!/bin/bash
# C-only Magic extraction of a floorplan trial: trials/<trial>/SNN_signed/ -> its pex/ folder.
# Runs ../top_pex.sh unchanged, except for the macro folder and the scratch folder.
# Usage, with PDK_ROOT and PDK set: pex.sh <trial>
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
D=$HERE/trials/${1:?usage: pex.sh <trial>}/SNN_signed
[ -f "$D/SNN_signed.gds" ] || { echo "no $D/SNN_signed.gds: run floorplan.py trial first"; exit 1; }
RUN=$(mktemp -d)
trap 'rm -rf "$RUN"' EXIT
bash <(sed "s|^D=.*|D=$D|; s|^RUN=.*|RUN=$RUN|" "$HERE/../top_pex.sh") SNN_signed
