"""Draws the model's thoughts over a vertical video: what it sees at the top, its neurons below, wired to the units on
the field, and its decision on the right. The design was chosen from several prototypes."""
import math
from functools import cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import micro
from thoughts import ACTIONS, Mind, Thought

SIZE = (1080, 1920)  # everything below is in pixels of this
MIDDLE, ROOM = 1240 / 1920, 600 / 1920  # where the fight goes: its center and its height, as shares of the picture
# good: positive numbers and titles, bad: negative numbers, chosen: the decision
SCHEMES = {
    "original": {
        "good": "#50aaff", "bad": "#ff6e5a", "chosen": "#ffbe3c", "ink": "#ffffff", "soft": "#cdd2e0", "dim": "#9aa1b5",
        "off": "#5b6278", "faint": "#3a4054", "track": "#1c2130", "empty": "#141824", "panel": "#0c0f17",
    },
    "mono": {
        "good": "#e4e9f2", "bad": "#66728c", "chosen": "#ff4b4b", "ink": "#ffffff", "soft": "#ced2d9", "dim": "#9298a3",
        "off": "#62666f", "faint": "#3b3f48", "track": "#202227", "empty": "#141518", "panel": "#0b0c0e",
    },
}
SHORT_NAMES = {f"live_grenade{end}": f"live gren.{end.replace('_', ' ')}" for end in ("_x", "_y", "_time")}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans{}.ttf"
TABLE_TOP, TABLE_HEIGHT = 66, 405
LANES = ("move", "attack", "grenade")
THROWS = range(micro.GRENADE, micro.GRENADE_HERE + 1)
COMPASS = 118  # height of the drawing of walls and cliffs
MARKS = {micro.GRENADE: "AT IT", micro.GRENADE_AHEAD: "AHEAD", micro.GRENADE_HERE: "AT FEET"}  # where a grenade goes
NODE, COLUMNS = 24, 22  # size of a neuron, and how many are in a row
LAYER_TOPS = (824, 624)  # first and second layer: the thoughts go up


class Overlay:
    def __init__(self, mind: Mind, thoughts: list[Thought], tag: int, scheme: str):
        self.mind, self.thoughts, self.tag = mind, thoughts, tag
        self.colors = {k: np.array([int(v[i : i + 2], 16) for i in (1, 3, 5)]) for k, v in SCHEMES[scheme].items()}
        self.frames = np.array([t.frame for t in thoughts])
        # How dark the panel makes the game behind it: a lot at the top, then less until it ends
        self.shade = np.interp(np.arange(1010), [0, 808, 1010], [0.96, 0.88, 0])[:, None, None].astype(np.float32)

    def numbers(self, frame: int) -> dict[int, int]:
        """The column of the table that each enemy is in, by tag."""
        return {tag: i + 1 for i, tag in enumerate(self.thoughts[self._index(frame)].enemies)}

    def draw(self, image: np.ndarray, frame: int, places: dict[int, np.ndarray], locate):
        """Everything but the health bars. places: where the units are in the picture, by tag.
        locate: gives the place in the picture of a point on the map."""
        index = self._index(frame)
        now, before = self.thoughts[index], self.thoughts[max(index - 1, 0)]
        # Numbers glide from one decision to the next, except the chances: the chosen one must stay the highest
        share = min((frame - now.frame + 1) / micro.GAME_STEP, 1)
        layers = [a + (b - a) * share for a, b in zip(before.layers, now.layers)]
        height = len(self.shade)
        top = image[:height]
        top[:] = top * (1 - self.shade) + self.colors["panel"].astype(np.float32) * self.shade

        self.image, self.texts, self.labels, self.ink = image, [], [], Ink(image.shape)
        self._own(now)
        self._enemies(now)
        self._timeline(index, frame)
        ports = self._decisions(now)
        spots = [[(44 + i % COLUMNS * 32, y + i // COLUMNS * 30) for i in range(len(l))] for l, y in zip(layers, LAYER_TOPS)]
        self._wires(now, places, spots, ports)
        self._arrows(now, places)
        self._throws(index, frame, places, locate)
        self.ink.put(image)
        for text, x, y in self.labels:  # on top of the lines
            self._box(x - 66, y + 78, 132, 38, "panel")
            self._text(text, x, y + 97, 28, "bad", "mm", True)
        for values, points in zip(layers, spots):
            for value, (x, y) in zip(values, points):
                stamp(image, x, y, self._tint(value))
        write(image, self.texts)

    def _index(self, frame: int) -> int:
        return max(int(np.searchsorted(self.frames, frame, "right")) - 1, 0)

    def _tint(self, value: float) -> np.ndarray:
        share = 0.1 + 0.8 * min(abs(value), 1)
        return self.colors["panel"] * (1 - share) + self.colors["bad" if value < 0 else "good"] * share

    def _text(self, text, x, y, size, color="ink", anchor="lm", bold=False):
        color = self.colors[color] if isinstance(color, str) else color
        self.texts.append((str(text), x, y, size, tuple(int(c) for c in color), anchor, bold))

    def _box(self, x, y, width, height, color):
        if width > 0:
            color = self.colors[color] if isinstance(color, str) else color
            corners = [(round(a * 16), round(b * 16)) for a, b in ((x, y), (x + width, y + height))]
            cv2.rectangle(self.image, *corners, [float(c) for c in color], cv2.FILLED, cv2.LINE_AA, shift=4)

    def _own(self, now: Thought):
        values = dict(zip(micro.OWN_INPUTS, now.observation[: self.mind.inputs.own]))
        height = TABLE_HEIGHT
        if "cliff_e" in values:  # too many distances for a list, so draw them
            height -= COMPASS
            self._compass(values, 230, TABLE_TOP + height + COMPASS / 2 + 4)
            values = {k: v for k, v in values.items() if not k.startswith(("wall_", "cliff_"))}
        row = min(height / len(values), 44)
        size = min(row * 0.72, 25)
        for i, (name, value) in enumerate(values.items()):
            y = TABLE_TOP + (i + 0.5) * row
            quiet = abs(value) < 0.005
            self._text(SHORT_NAMES.get(name, name.replace("_", " ")), 34, y, size, "off" if quiet else "soft")
            length = 48 * min(abs(value), 1)
            self._box(288 - (length if value < 0 else 0), y - row * 0.28, length, row * 0.56, "bad" if value < 0 else "good")
            self._box(287, y - row / 2, 2, row, "faint")
            self._text(f"{value:.2f}", 419, y, size, "off" if quiet else "ink", "rm")

    def _compass(self, values: dict[str, float], x: float, y: float):
        """How far it is to walls, and to cliffs, which it can jump, in the 8 directions."""
        radius = COMPASS / 2 - 6
        for kind, color, width in (("cliff", "bad", 9), ("wall", "ink", 3)):
            ends = []
            for i, name in enumerate(micro.DIRECTIONS):
                length = radius * min(values[f"{kind}_{name}"] / 1.5, 1)  # 15 away is the edge of the drawing
                ends.append((x + length * math.cos(i * math.pi / 4), y - length * math.sin(i * math.pi / 4)))
            for start, end in zip(ends, ends[1:] + ends[:1]):
                self.ink.line(start, end, self.colors[color], 0.9, width)
        self._text("walls", 34, y - 14, 18, "ink")
        self._text("cliffs", 34, y + 14, 18, "bad")

    def _enemies(self, now: Thought):
        inputs = self.mind.inputs
        end = inputs.own + inputs.enemies * inputs.enemy
        table = now.observation[inputs.own : end].reshape(inputs.enemies, inputs.enemy)
        row = min(TABLE_HEIGHT / (inputs.enemy + 1), 44)
        size, left = min(row * 0.72, 25), 626
        cell = (1046 - left) / inputs.enemies
        for slot, enemy in enumerate(table):
            x = left + (slot + 0.5) * cell
            self._text(slot + 1, x, TABLE_TOP + row / 2, size, "ink" if enemy[0] else "faint", "mm", True)
            for i, value in enumerate(enemy):
                y = TABLE_TOP + (i + 1) * row
                color = self._tint(value) if enemy[0] else self.colors["empty"]
                self._box(left + slot * cell + 1, y + 1, cell - 3, row - 3, color)
                if enemy[0]:
                    bright = color @ [0.3, 0.59, 0.11] > 128
                    ink = "dim" if abs(value) < 0.05 else "panel" if bright else "ink"
                    self._text(f"{value + 0.0:.1f}".replace("-0.0", "0.0"), x, y + row / 2, size * 0.86, ink, "mm")
        for i, name in enumerate(list(micro.ENEMY_INPUTS)[: inputs.enemy]):
            self._text(name.replace("_", " "), 470, TABLE_TOP + (i + 1.5) * row, size, "soft")

    def _timeline(self, index: int, frame: int):
        """The reward it expects, and what it does, over the whole fight."""
        left, width, top, curve, row = 130, 590, 484, 52, 21
        end = self.frames[-1] + micro.GAME_STEP
        values = np.array([t.value for t in self.thoughts])
        span = max(np.ptp(values), 0.01)
        xs = left + width * self.frames / end
        points = np.stack([xs, top + curve - 8 - (values - values.min()) / span * (curve - 16)], axis=1)
        self._text("reward", left - 14, top + 24, 19, "good", "rm", True)
        for part, color, thickness in ((points, "faint", 3), (points[: index + 1], "good", 4)):
            line = np.round(part * 16).astype(np.int32)
            cv2.polylines(self.image, [line], False, [float(c) for c in self.colors[color]], thickness, cv2.LINE_AA, 4)
        inks = ("good", "chosen", "bad")
        for lane, (name, ink) in enumerate(zip(LANES, inks)):
            self._text(name, left - 14, top + curve + (lane + 0.5) * row, 19, ink, "rm", True)
        for i, thought in enumerate(self.thoughts):
            # A throw does nothing while the grenade is not ready
            if thought.action != micro.KEEP and (thought.action not in THROWS or thought.thrown):
                lane = 2 if thought.action in THROWS else 0 if thought.action < micro.ATTACK else 1
                color = inks[lane] if i <= index else "faint"
                self._box(xs[i], top + curve + lane * row + 3, width * micro.GAME_STEP / end + 0.5, row - 6, color)
        self._box(left + width * min(frame / end, 1) - 2, top, 4, curve + 3 * row, "ink")

    def _decisions(self, now: Thought) -> dict[int, tuple[float, float]]:
        """The chance of every action, with all attacks in one row. Returns where the wires of each action end."""
        attacks = [a for a in self.mind.actions if micro.ATTACK <= a < micro.GRENADE]
        rows = [[a] for a in self.mind.actions if a < micro.ATTACK]
        rows += [attacks] + [[a] for a in self.mind.actions if a >= micro.GRENADE]
        left, right, top, row = 804, 1046, 588, min(341 / len(rows), 31)
        self._text("IT DECIDES", left, 512, 24, "good", bold=True)
        title = f"{ACTIONS[now.action].upper()}  {now.chances[now.action]:.0%}"
        self._text(title, left, 556, min(30, 30 * 14 / len(title)), "chosen", bold=True)
        ports = {}
        for i, actions in enumerate(rows):
            y, chosen, chance = top + (i + 0.5) * row, now.action in actions, now.chances[actions].sum()
            color = "chosen" if chosen else "dim"
            self._text("attack" if actions is attacks else ACTIONS[actions[0]], left, y, row * 0.7, color, bold=chosen)
            if len(actions) == 1:
                self._box(936, y - row / 4, 50, row / 2, "track")
                self._box(936, y - row / 4, 50 * chance, row / 2, color)
            else:  # a cell for each enemy, brighter for a higher chance
                cell = 106 / len(actions)
                for slot, action in enumerate(actions):
                    share = now.chances[action]
                    ink = self.colors["chosen" if action == now.action else "good"]
                    self._box(880 + slot * cell, y - row / 4, cell - 2, row / 2, "track")
                    if share > 0.02:
                        self._box(880 + slot * cell, y + row / 4 - row / 2 * share, cell - 2, row / 2 * share, ink)
            self._text(f"{chance:.0%}", right, y, row * 0.68, color, "rm", chosen)
            ports |= {action: (left - 14, y) for action in actions}
        return ports

    def _wires(self, now: Thought, places, spots, ports):
        """The strongest pushes: from the units to the first layer, to the second, to the decision."""
        inputs = self.mind.inputs

        def unit(i):
            tag = self.tag
            if i >= inputs.own:
                slot = (i - inputs.own) // inputs.enemy
                tag = now.enemies[slot] if slot < len(now.enemies) else None
            # From the ring around our unit, or just above an enemy
            return places[tag] - [0, 82 if tag == self.tag else 30] if tag in places else None

        for layer, count, start, ends in ((0, 60, unit, spots[0]), (1, 50, lambda i: spots[0][i], spots[1])):
            pushes = self.mind.pushes(now, layer)
            strongest = np.argsort(-np.abs(pushes), axis=None)[:count]
            for rank, flat in reversed(list(enumerate(strongest))):  # the strongest on top
                neuron, source = np.unravel_index(flat, pushes.shape)
                begin = start(source)
                if begin is not None:
                    color = self.colors["good" if pushes[neuron, source] > 0 else "bad"]
                    self.ink.curve(begin, ends[neuron], color, 0.6 * (1 - 0.7 * rank / count), 2, vertical=True)
        pushes = np.abs(self.mind.pushes(now, 2)[now.action])
        for rank, source in reversed(list(enumerate(np.argsort(-pushes)[:12]))):
            self.ink.curve(spots[1][source], ports[now.action], self.colors["chosen"], 0.85 - rank * 0.05, 3)

    def _arrows(self, now: Thought, places):
        """The chances again, around our unit: an arrow for each direction, and a line to each enemy it may attack."""
        if self.tag not in places:
            return
        middle, ring, white = places[self.tag], 82, np.array([255, 255, 255])
        self.ink.circle(middle, ring, white, 0.4, 3)
        for i in range(8):
            chance = now.chances[micro.MOVE + i]
            if chance > 0.01:
                chosen = now.action == micro.MOVE + i
                color, strength = (self.colors["chosen"], 1) if chosen else (white, min(0.35 + chance, 1))
                self.ink.arrow(middle, i * math.pi / 4, ring + 6, ring + 44 + 130 * chance, 8 + 16 * chance, color, strength)
        attacks = [*enumerate(now.enemies, micro.ATTACK), (micro.ATTACK_WORKER, now.worker)]
        for action, enemy in sorted(attacks, key=lambda a: now.chances[a[0]]):
            chance, target = now.chances[action], places.get(enemy)
            if target is not None and chance > 0.02:
                color, strength = self.colors["chosen"] if now.action == action else white, 0.25 + 0.75 * chance
                self._dashes(middle, target, ring + 6, 44, color, strength, round(3 + 7 * chance))
                self.ink.circle(target, 44, color, strength, round(3 + 7 * chance))

    def _dashes(self, start, end, after: float, before: float, color, strength: float, width: int):
        """A dashed line that leaves room at both ends."""
        length = np.hypot(*(end - start))
        direction = (end - start) / max(length, 1)
        for at in np.arange(after, length - before, 32):
            stop = min(at + 16, length - before)
            self.ink.line(start + direction * at, start + direction * stop, color, strength, width)

    def _throws(self, index: int, frame: int, places, locate):
        """Where grenades go: the throws it considers, then the real one with the time left until it explodes."""
        now, white = self.thoughts[index], np.array([255, 255, 255])
        for action, spot in now.spots.items():
            chance, place = now.chances[action], locate(*spot)
            if chance > 0.02 and action != now.action:
                self._mark(place, 40, white, 0.25 + 0.75 * chance, 3)
                if self.tag in places:
                    self._dashes(places[self.tag], place, 88, 40, white, 0.25 + 0.75 * chance, 3)
        for thought in self.thoughts[: index + 1]:
            age = frame - thought.frame
            if thought.thrown and age < micro.GRENADE_DELAY:
                place, color = locate(*thought.thrown), self.colors["bad"]  # like the grenades of the timeline
                self._mark(place, 46, color, 1, 5)
                self.ink.arc(place, 62, 1 - age / micro.GRENADE_DELAY, color, 1, 10)
                self.labels.append((MARKS.get(thought.recorded, "GRENADE"), *place))

    def _mark(self, place, radius: float, color, strength: float, width: int):
        """A target: a circle with a cross that sticks out."""
        self.ink.circle(place, radius, color, strength, width)
        for along in np.array([(1, 0), (0, 1), (-1, 0), (0, -1)]):
            self.ink.line(place + along * radius * 0.4, place + along * radius * 1.2, color, strength, width)


class Ink:
    """A see-through sheet to draw lines on, put over the picture in one go."""

    def __init__(self, shape):
        self.color = np.zeros(shape, np.uint8)
        self.strength = np.zeros(shape[:2], np.uint8)

    def _path(self, points, color, strength, width, closed=False):
        line = [np.round(np.asarray(points) * 16).astype(np.int32)]
        # Wider in the color, so that the soft edges are only in the strength
        cv2.polylines(self.color, line, closed, [float(c) for c in color], width + 3, cv2.LINE_8, 4)
        cv2.polylines(self.strength, line, closed, float(255 * strength), width, cv2.LINE_AA, 4)

    def line(self, start, end, color, strength, width):
        self._path([start, end], color, strength, width)

    def curve(self, start, end, color, strength, width, vertical=False):
        (x1, y1), (x2, y2) = start, end
        t = np.linspace(0, 1, 24)
        bend, steady = 3 * t**2 - 2 * t**3, 1.5 * t - 1.5 * t**2 + t**3  # a Bezier curve that leaves and arrives straight
        x, y = (bend, steady) if vertical else (steady, bend)
        self._path(np.stack([x1 + (x2 - x1) * x, y1 + (y2 - y1) * y], axis=1), color, strength, width)

    def circle(self, middle, radius, color, strength, width):
        angles = np.linspace(0, 2 * math.pi, 48, endpoint=False)
        points = np.asarray(middle) + radius * np.stack([np.cos(angles), np.sin(angles)], axis=1)
        self._path(points, color, strength, width, closed=True)

    def arc(self, middle, radius, share, color, strength, width):
        """Part of a circle, from the top and clockwise."""
        angles = np.linspace(0, 2 * math.pi * share, 48)
        points = np.asarray(middle) + radius * np.stack([np.sin(angles), -np.cos(angles)], axis=1)
        self._path(points, color, strength, width)

    def arrow(self, middle, angle, start, end, width, color, strength):
        head, half = 1.5 * width, width / 2
        along = np.array([start, end - head, end - head, end, end - head, end - head, start])
        across = np.array([-half, -half, -head, 0, head, half, half])
        x, y = math.cos(angle), -math.sin(angle)  # up in the game is up in the picture
        points = np.asarray(middle) + np.stack([along * x - across * y, along * y + across * x], axis=1)
        shape = [np.round(points * 16).astype(np.int32)]
        cv2.polylines(self.color, shape, True, [float(c) for c in color], 4, cv2.LINE_8, 4)
        cv2.fillPoly(self.color, shape, [float(c) for c in color], cv2.LINE_8, 4)
        cv2.fillPoly(self.strength, shape, float(255 * strength), cv2.LINE_AA, 4)

    def put(self, image):
        rows = np.flatnonzero(self.strength.any(axis=1))
        if len(rows):
            part = slice(rows[0], rows[-1] + 1)
            strength = self.strength[part, :, None].astype(np.uint16)
            image[part] = (image[part] * (255 - strength) + self.color[part] * strength + 127) // 255


@cache
def _node() -> np.ndarray:
    """How much of each pixel a neuron covers: a square with round corners."""
    big = Image.new("L", (NODE * 8, NODE * 8))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, NODE * 8 - 1, NODE * 8 - 1), 64, 255)
    return np.asarray(big.resize((NODE, NODE), Image.LANCZOS), np.float32)[..., None] / 255


def stamp(image, x: int, y: int, color):
    part = image[y - NODE // 2 : y + NODE // 2, x - NODE // 2 : x + NODE // 2]
    part[:] = part * (1 - _node()) + color * _node()


@cache
def _font(size: float, bold: bool):
    # This font is wider than most
    return ImageFont.truetype(FONT.format("-Bold" if bold else ""), size * 0.86)


def write(image, texts: list[tuple]):
    height = min(round(max(y for _, _, y, *_ in texts)) + 40, len(image))
    picture = Image.fromarray(image[:height])
    draw = ImageDraw.Draw(picture)
    for text, x, y, size, color, anchor, bold in texts:
        draw.text((x, y), text, color, _font(round(size, 1), bold), anchor)
    image[:height] = np.asarray(picture)
