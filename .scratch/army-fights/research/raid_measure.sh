# The measurement of the raids: ../raids.md. Three containers at a time, two games in each.
#     bash raid_measure.sh COMMIT [check]      COMMIT: of master, with the chosen rule. check: one base and seed 2999, to see that all start
# It plays a copy of that commit, so that nobody changes the code while it runs. Those that decide come first.
set -u; export MSYS_NO_PATHCONV=1
P=C:/Workspace/MicroDRL; W=$P/runs/worktrees/raid-measure; commit=$(git -C $P rev-parse --short "$1") || exit 1
[ -e $W ] || git -C $P worktree add --detach $W $commit; cd $W || exit 1
[ "$(git rev-parse --short HEAD)" = "$commit" ] && [ -z "$(git status --porcelain)" ] || { echo "$W is not a clean $commit"; exit 1; }
OUT=$P/runs/raids/measure; HOW="--bases 4 --seed 3000 --repeat 4"
[ "${2:-}" = check ] && { OUT=$P/runs/raids/trial/check; HOW="--bases 1 --seed 2999 --repeat 1"; }
M=$P/runs/army/solo-7/model.zip; mkdir -p $OUT
one() { place=$1; shift; echo "$(date +%T) starts $*"; python raid_test.py --container raid-measure-$place --policy "$@" $HOW --maps PylonAIE_v4 LeyLinesAIE_v3 TorchesAIE_v4 --map-folder $P/maps --out $OUT > $OUT/$place.log 2>&1; echo "$(date +%T) ended with $? $* $(grep -E 'Saved|early|left out' $OUT/$place.log | tr '\n' ' ')"; }
guard() { while sleep 15; do free=$(powershell.exe -NoProfile -Command "[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1KB)" | tr -d '\r'); if [ "${free:-9999}" -lt 3300 ]; then echo "$(date +%T) only $free MB free: stops place 3"; docker stop raid-measure-3 > /dev/null; fi; done; }
guard & g=$!
(one 1 raid --mission raid;       one 1 raid-old --mission raid;       one 1 $M --mission raid) & a=$!
(one 2 $M --mission attack;       one 2 walk-in --mission attack) & b=$!
(one 3 $M --reach --mission raid; one 3 attack-move --mission attack) & c=$!
wait $a $b $c; kill $g; date
