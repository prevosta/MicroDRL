# The measurement of the raids: ../raids.md. Two containers at a time, two games in each: a third left only 2.8 GB of memory free.
#     [ORDER=1] bash raid_measure.sh COMMIT [check]      COMMIT: of master, with the chosen rule. check: one base and seed 2999, to see that all start
# Only the three players that decide, as Orchestrator chose on 2026-12-28: the rule cannot be taught any more. ALL=1 plays the other four too.
# ORDER=1: what the order to come back is worth, five players on other seeds, as raids.md says.
# ALONE=1 with it: all in one place, for when others play in the other two. The guard stops only ours.
# TEACHER=1: whether the rule is good enough to teach army/solo-9, three players in one place, step 1 of the raid lesson in raids.md. THIRD=1: only the third, as it was stopped once.
# It plays a copy of that commit, so that nobody changes the code while it runs. Those that decide come first.
set -u; export MSYS_NO_PATHCONV=1
P=C:/Workspace/MicroDRL; W=$P/runs/worktrees/raid-measure; commit=$(git -C $P rev-parse --short "$1") || exit 1
[ -e $W ] || git -C $P worktree add -q --detach $W $commit; cd $W || exit 1
[ -n "$(git status --porcelain)" ] || git checkout -q --detach $commit  # it may be there from a check
[ "$(git rev-parse --short HEAD)" = "$commit" ] && [ -z "$(git status --porcelain)" ] || { echo "$W is not a clean $commit"; exit 1; }
OUT=$P/runs/raids/measure; HOW="--bases 4 --seed 3000 --repeat 4"; FIRST="--bases 4 --seed 3000 --repeat 2"; LAST="--bases 4 --seed 3002 --repeat 2"
[ "${2:-}" = check ] && { OUT=$P/runs/raids/trial/check; HOW="--bases 1 --seed 2999 --repeat 1"; FIRST=$HOW; LAST=; }
[ -n "${ORDER:-}" ] && if [ "${2:-}" = check ]; then OUT=$P/runs/raids/trial/check-order; HOW="--bases 1 --seed 2998 --repeat 1"; FIRST=$HOW
else OUT=$P/runs/raids/order; HOW="--bases 4 --seed 4000 --repeat 2"; FIRST="--bases 4 --seed 4000 --repeat 1"; LAST="--bases 4 --seed 4001 --repeat 1"; fi
[ -n "${TEACHER:-}" ] && { ALONE=1; OUT=$P/runs/raids/teacher; HOW="--bases 4 --seed 5000 --repeat 2"
[ "${2:-}" = check ] && { OUT=$P/runs/raids/trial/check-teacher; HOW="--bases 1 --seed 2997 --repeat 1"; }; }
M=$P/runs/army/solo-7/model.zip; mkdir -p $OUT
rm -f "${OUT:?}/stopped-1" "${OUT:?}/stopped-2" "${OUT:?}/ended"
# A player that did not get to its end is not judged: its lines get another ending, and it has to be played again whole
one() {
  [ -n "$HOW" ] || return 0
  place=$1; shift; log=$OUT/$place.log
  [ -e $OUT/stopped-$place ] && { echo "$(date +%T) NOT PLAYED, as place $place was stopped: $*"; return; }
  echo "$(date +%T) starts $*"
  python raid_test.py --container raid-measure-$place --policy "$@" $HOW --maps PylonAIE_v4 LeyLinesAIE_v3 TorchesAIE_v4 --map-folder $P/maps --out $OUT > $log 2>&1; code=$?
  file=$(sed -n 's/^Saved to //p' $log | tr -d '\r' | tr '\\' /)
  if [ $code = 0 ]; then echo "$(date +%T) done $* $file $(grep 'left out' $log | tr '\n' ' ')"
  else [ -f "$file" ] && mv "$file" "$file.half"; echo "$(date +%T) PLAY AGAIN WHOLE, ended with $code: $* $(tail -1 $log)"; fi
}
# Whoever was stopped for the memory: nothing more starts at that place
# It looks every 2 seconds, in one PowerShell: starting one takes long, and three containers fill 1 GB in a few seconds
guard() {
  powershell.exe -NoProfile -Command "while (-not (Test-Path '$OUT/ended')) { [Console]::Out.WriteLine([int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1KB)); Start-Sleep 2 }" | while read -r free; do
    free=${free%$'\r'}
    [ "${free:-9999}" -ge ${LEAST:-3300} ] || [ -e $OUT/stopped-$LAST_PLACE ] && continue
    touch $OUT/stopped-$LAST_PLACE; echo "$(date +%T) only $free MB free: stops place $LAST_PLACE"; docker stop -t 2 raid-measure-$LAST_PLACE > /dev/null
  done
}
LAST_PLACE=2; [ -n "${ALONE:-}" ] && LAST_PLACE=1
WHOLE=$HOW; guard & g=$!
more() { [ -z "${ALL:-}" ] || one "$@"; }
if [ -n "${TEACHER:-}" ]; then  # share 0: back at the first defender that they see
HOW="$HOW --raids reapers-marines reapers-queen hellions-queen-spine hellions-stalkers marines-cannon marines-bunker not-reapers not-hellions"
[ -n "${THIRD:-}" ] || { one 1 $P/runs/army/solo-9/model.zip --reach --back-share 1 --mission raid; one 1 raid --back-share 1 --mission raid; }
one 1 raid --back-share 0 --mission raid
touch $OUT/ended; wait $g; date; exit
fi
if [ -n "${ORDER:-}" ] && [ -n "${ALONE:-}" ]; then
one 1 $M --reach --mission raid; one 1 $M --reach --back-share 1 --mission raid
one 1 raid --mission raid; one 1 raid --back-share 1 --mission raid; one 1 $M --reach --back-after 15 --mission raid
touch $OUT/ended; wait $g; date; exit
fi
if [ -n "${ORDER:-}" ]; then  # the two that decide at place 1, which is never stopped
(one 1 $M --reach --mission raid; one 1 $M --reach --back-share 1 --mission raid; HOW=$FIRST; one 1 $M --reach --back-after 15 --mission raid) & a=$!
(one 2 raid --mission raid; one 2 raid --back-share 1 --mission raid; HOW=$LAST; one 2 $M --reach --back-after 15 --mission raid) & b=$!
wait $a $b; touch $OUT/ended; wait $g; date; exit
fi
# The third player is played half at each place, two seeds each, so that both end together
(one 1 raid --mission raid; HOW=$FIRST; one 1 $M --reach --mission raid
 HOW=$WHOLE; more 1 raid-old --mission raid; more 1 $M --mission raid) & a=$!
(one 2 $M --mission attack; HOW=$LAST; one 2 $M --reach --mission raid
 HOW=$WHOLE; more 2 walk-in --mission attack; more 2 attack-move --mission attack) & b=$!
wait $a $b; touch $OUT/ended; wait $g; date
