#!/bin/zsh
# Strategy library live virtual test (user's call, 7 Dec 2026; research/library/forward.py, pre-registration research/library/forward.json).
#   scripts/library_forward.sh          nightly (launchd com.edgeanalyst.library-forward, weekdays 23:20 local): refresh the bars the tests
#                                       use, simulate every variant and adjusted version, freeze new closed trades, write
#                                       backtests/research/library_forward.json + library_live.json, commit, push, deploy.
#   scripts/library_forward.sh --live   every 15 minutes (launchd com.edgeanalyst.library-live), weekdays 14:30-21:15 UTC only: live
#                                       setups of the tests that qualify; commits and pushes only when the setups changed (the
#                                       15-minute scan job in GitHub Actions reads the committed file into the setup list and alerts).
#   --dry-run                           say what would run.
# Needs the Mac on (the Alpaca bar store and keys are here). Logs: data/library_forward.log, data/library_live.log. Paper only.
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
cd "${0:A:h}/.." || exit 1
PY=.venv/bin/python
if [[ "$1" == "--dry-run" || "$2" == "--dry-run" ]]; then
  echo "would run in $(pwd): research.library.forward ${1:---refresh}, then commit backtests/research/library_* , push, deploy"; exit 0
fi
if [[ "$1" == "--live" ]]; then
  dow=$(date -u +%u); hm=$(date -u +%H%M)
  [[ $dow -le 5 && $hm -ge 1430 && $hm -le 2115 ]] || exit 0
  {
    echo "===== $(date) library live"
    before=$(shasum backtests/research/library_live.json 2>/dev/null | cut -c1-40)
    $PY -W ignore -m research.library.forward --live
    n=$($PY -c "import json;print(len(json.load(open('backtests/research/library_live.json'))['setups']))" 2>/dev/null)
    if [[ "$n" != "0" && -n "$n" ]]; then
      git pull -q --rebase --autostash origin main && git add backtests/research/library_live.json && \
      git commit -qm "Strategy library live setups $(date -u +%Y-%m-%dT%H:%M)Z ($n; paper only)" && git push -q origin HEAD:main
    fi
  } >> data/library_live.log 2>&1
  exit 0
fi
{
  echo "===== $(date) library forward start"
  git pull -q --rebase --autostash origin main
  # caffeinate -i: keep the Mac from idle-sleeping mid-run (7-8 Dec 2026: it slept and the run took 9 hours)
  caffeinate -i $PY -W ignore -m research.library.forward --refresh --workers 5
  rc=$?
  # which strategies suit today's market: re-tag every strategy's dated trades by market regime (quantscreen/regime_fit.py)
  $PY -W ignore -m quantscreen.regime_fit build || echo "regime fit build failed"
  if [[ $rc -eq 0 ]]; then
    # add only the files that exist (the frozen-trades file appears with the first closed trade; a missing path stopped the commit)
    for f in backtests/research/library_forward.json backtests/research/library_forward_trades.csv.gz \
             backtests/research/library_forward_state.json backtests/research/library_live.json backtests/research/regime_fit.json; do
      [[ -f $f ]] && git add $f
    done
    git commit -qm "Strategy library live virtual test $(date +%Y-%m-%d) (frozen rules; paper only; Mac launchd)" && \
    git pull -q --rebase --autostash origin main && git push -q origin HEAD:main && $PY -m app.deploy
    rc=$?
  fi
  # Neon -> Aiven (11 Dec 2026): copy the old journal once Neon's monthly quota resets; retried nightly until it works
  if [[ ! -f data/neon_copied ]]; then
    $PY -W ignore -m quantscreen.journal.copy_pg && date > data/neon_copied || echo "Neon copy: not yet (Neon still locked?)"
  fi
  echo "===== $(date) library forward end (exit $rc)"
} >> data/library_forward.log 2>&1
