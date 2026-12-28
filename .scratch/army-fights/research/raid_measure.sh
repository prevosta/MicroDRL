# The measurement of the raids: ../raids.md. Three containers at a time, two games in each.
#     bash raid_measure.sh COMMIT [check]      COMMIT: of master, with the chosen rule. check: one base and seed 2999, to see that all start
# Only the three players that decide, as Orchestrator chose on 2026-12-28: the rule cannot be taught any more. ALL=1 plays the other four too.
# It plays a copy of that commit, so that nobody changes the code while it runs. Those that decide come first.
set -u; export MSYS_NO_PATHCONV=1
P=C:/Workspace/MicroDRL; W=$P/runs/worktrees/raid-measure; commit=$(git -C $P rev-parse --short "$1") || exit 1
[ -e $W ] || git -C $P worktree add -q --detach $W $commit; cd $W || exit 1
[ -n "$(git status --porcelain)" ] || git checkout -q --detach $commit  # it may be there from a check
[ "$(git rev-parse --short HEAD)" = "$commit" ] && [ -z "$(git status --porcelain)" ] || { echo "$W is not a clean $commit"; exit 1; }
OUT=$P/runs/raids/measure; HOW="--bases 4 --seed 3000 --repeat 4"
[ "${2:-}" = check ] && { OUT=$P/runs/raids/trial/check; HOW="--bases 1 --seed 2999 --repeat 1"; }
M=$P/runs/army/solo-7/model.zip; mkdir -p $OUT
rm -f $OUT/stopped-*
# A player that did not get to its end is not judged: its lines get another ending, and it has to be played again whole
one() {
  place=$1; shift; log=$OUT/$place.log
  [ -e $OUT/stopped-$place ] && { echo "$(date +%T) NOT PLAYED, as place $place was stopped: $*"; return; }
  echo "$(date +%T) starts $*"
  python raid_test.py --container raid-measure-$place --policy "$@" $HOW --maps PylonAIE_v4 LeyLinesAIE_v3 TorchesAIE_v4 --map-folder $P/maps --out $OUT > $log 2>&1; code=$?
  file=$(sed -n 's/^Saved to //p' $log | tr -d '\r' | tr '\\' /)
  if [ $code = 0 ]; then echo "$(date +%T) done $* $file $(grep 'left out' $log | tr '\n' ' ')"
  else [ -f "$file" ] && mv "$file" "$file.half"; echo "$(date +%T) PLAY AGAIN WHOLE, ended with $code: $* $(tail -1 $log)"; fi
}
# Whoever was stopped for the memory: nothing more starts at that place
guard() {
  while sleep 15; do
    free=$(powershell.exe -NoProfile -Command "[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1KB)" | tr -d '\r')
    [ "${free:-9999}" -ge ${LEAST:-3300} ] || [ -e $OUT/stopped-3 ] && continue
    touch $OUT/stopped-3; echo "$(date +%T) only $free MB free: stops place 3"; docker stop raid-measure-3 > /dev/null
  done
}
guard & g=$!
more() { [ -z "${ALL:-}" ] || one "$@"; }
(one 1 raid --mission raid;       more 1 raid-old --mission raid;       more 1 $M --mission raid) & a=$!
(one 2 $M --mission attack;       more 2 walk-in --mission attack) & b=$!
(one 3 $M --reach --mission raid; more 3 attack-move --mission attack) & c=$!
wait $a $b $c; kill $g; date
