"""Several games at once, each in a process of its own."""
from stable_baselines3.common.vec_env import SubprocVecEnv

# The longest a game may take for one answer, in seconds. battle.py gives up earlier, unless the process itself hangs
LIMIT = 300


class GameFrozen(ConnectionError):
    pass


class Remote:
    """The connection to one game, which fails instead of waiting forever for its answer."""

    def __init__(self, connection, name: str):
        self.connection, self.name = connection, name
        self.send = connection.send

    def recv(self):
        if not self.connection.poll(LIMIT):
            raise GameFrozen(f"{self.name} gave no answer for {LIMIT} seconds")
        return self.connection.recv()


class ParallelGames(SubprocVecEnv):
    """Ends with an error when a game fails or freezes. The original waits forever then."""

    def __init__(self, env_fns: list, **options):
        super().__init__(env_fns, **options)
        self.remotes = [Remote(r, f"Game {i} of {len(env_fns)}") for i, r in enumerate(self.remotes, 1)]

    def reset(self):
        return self._or_stop(super().reset)

    def step_wait(self):
        return self._or_stop(super().step_wait)

    def _or_stop(self, method):
        try:
            return method()
        except (EOFError, ConnectionError) as error:
            for process in self.processes:
                process.kill()
            self.closed = True
            frozen = isinstance(error, GameFrozen)
            raise RuntimeError(str(error) if frozen else "A game failed. Its error is printed above") from error
