#!/bin/bash
# Trains one model with fights and raids, then runs its four tests. From Git Bash on Windows, in the project folder:
#
#   bash experiment.sh FOLDER NAME SEED [options of train and eval, such as --without cliffs]
#
# Everything goes to runs/FOLDER/NAME/. All runs of a FOLDER use the same code: the commit that was checked out when its
# first run started, copied to runs/FOLDER/code/. So work on the project can go on meanwhile.
# Runs one at a time, and only while 3 GB of memory stay free for the rest of the computer.
set -u
[ $# -ge 3 ] || { sed -n '2,9p' "$0"; exit 1; }
export MSYS_NO_PATHCONV=1
ROOT=$(cd "$(dirname "$0")" && pwd -W)
FOLDER=$ROOT/runs/$1; NAME=$2; SEED=$3; shift 3
OUT=$FOLDER/$NAME; IMAGE=${IMAGE:-microdrl}; STEPS=${STEPS:-2000000}
BOX=microdrl-experiment
NEEDED=11300  # free MB before the start: about 8 GB for 5 games, and the 3 GB

[ -e "$OUT/queue.txt" ] && { echo "$OUT has results already"; exit 1; }
mkdir -p "$OUT"
if [ ! -e "$FOLDER/commit.txt" ]; then
  [ -z "$(git -C "$ROOT" status --porcelain --untracked-files=no)" ] || { echo "Commit your changes first"; exit 1; }
  mkdir -p "$FOLDER/code/maps"
  git -C "$ROOT" archive HEAD | tar -x -C "$(cygpath -u "$FOLDER")/code" || exit 1
  cp "$ROOT/maps/Tier1MicroAIArena_v3.SC2Map" "$FOLDER/code/maps/" || exit 1
  git -C "$ROOT" rev-parse --short HEAD > "$FOLDER/commit.txt"
fi

say(){ echo "$(date +%H:%M) $*" | tee -a "$OUT/queue.txt"; }
free_memory(){ powershell -NoProfile -c "[int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory/1KB)" | tr -d '\r'; }

# run LOG MINUTES COMMAND: stops the command when its log stands still for that long. train.py itself stops when a game
# freezes, this is for everything else.
run(){
  local log=$OUT/$1 still=$2 hung= pid code; shift 2
  docker run --rm --init --name $BOX --memory 9g -v "$FOLDER/code:/app:ro" -v "$OUT:/out" "$IMAGE" "$@" > "$log" 2>&1 & pid=$!
  while kill -0 $pid 2>/dev/null; do
    sleep 5
    if [ $(( $(date +%s) - $(stat -c %Y "$log") )) -gt $(( still * 60 )) ] && kill -0 $pid 2>/dev/null; then
      hung=1; docker kill $BOX > /dev/null 2>&1; break
    fi
  done
  wait $pid; code=$?
  if [ $hung ]; then say "$(basename "$log") stopped, it stood still for $still minutes"; return 1; fi
  say "$(basename "$log") exit $code"; return $code
}
train_py(){ local log=$1 still=$2; shift 2; run "$log" "$still" python -B train.py "$@" --without-actions targets --envs 4 --out /out; }
failed=0
# Tests only print at the end, so their logs stand still for long
test_model(){ local name=$1; shift; train_py "eval-$name.txt" 40 eval --policies model --seed 12345 --save "/out/eval-$name.json" "$@" || failed=1; }

[ -n "$(docker ps -q)" ] && say "waits for another container"
until [ -z "$(docker ps -q)" ] && [ "$(free_memory)" -gt $NEEDED ]; do sleep 10; done
say "training starts, seed $SEED, $STEPS decisions, code $(cat "$FOLDER/commit.txt"), options: ${*:-none}"
train_py log.txt 5 train --curriculum --raids --steps "$STEPS" --seed "$SEED" "$@" || exit 1
test_model levels --curriculum "$@"
test_model usual "$@"
test_model raids --raids "$@"
test_model raid-levels --raids --curriculum "$@"
[ $failed = 0 ] && say "all done"
exit $failed
