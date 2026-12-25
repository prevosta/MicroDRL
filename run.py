"""Entry point. aiarena starts this with --LadderServer; without it, play a local test game."""
import os
import sys

# aiarena runs bots as a user without a name, and loading a model asks for it. This has to come before the other imports
os.environ.setdefault("USER", "bot")
os.environ.setdefault("TORCHINDUCTOR_CACHE_DIR", "/tmp/torch")

from sc2 import maps
from sc2.data import Difficulty, Race
from sc2.main import run_game
from sc2.player import Bot, Computer

from bot import MicroBot
from ladder import run_ladder_game

if __name__ == "__main__":
    bot = Bot(Race.Terran, MicroBot(), "MicroDRL")
    if "--LadderServer" in sys.argv:
        result, opponent = run_ladder_game(bot)
        print(result, "against opponent", opponent)
    else:
        map_name = sys.argv[1] if len(sys.argv) > 1 else "Tier1MicroAIArena_v3"
        run_game(maps.get(map_name), [bot, Computer(Race.Protoss, Difficulty.VeryEasy)], realtime=False)
