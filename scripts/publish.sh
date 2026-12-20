#!/usr/bin/env bash
# Publish board changes safely: rebuild Emily's board, check every script,
# run the self-check, and only then commit and push. Usage: scripts/publish.sh "message"
set -euo pipefail
cd "$(dirname "$0")/.."
python3 scripts/make_emily_board.py >/dev/null
python3 - <<'PY'
import re,subprocess,tempfile,glob,sys
bad=0
for f in glob.glob('*.html'):
  for i,s in enumerate(re.findall(r'<script>(.*?)</script>',open(f).read(),re.S)):
    p=tempfile.mktemp(suffix='.js');open(p,'w').write(s)
    r=subprocess.run(['node','--check',p],capture_output=True,text=True)
    if r.returncode: print(f,i,r.stderr[:300]);bad=1
sys.exit(bad)
PY
node tests/selfcheck.js board.html
node tests/selfcheck.js emily.html
git add board.html emily.html version.json tests scripts .github img dayoff.html
git -c user.name="DumpTruckDave7" -c user.email="348004619+DumpTruckDave7@users.noreply.github.com" commit -qm "$1"
git push -q
git log --oneline -1
