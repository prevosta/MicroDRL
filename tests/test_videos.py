"""How the video tool follows fights, chooses its view and places things in the picture."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from camera import SLOPE, Ground, Layout, View, main_groups, plan_camera, plan_view, render_size
from clip import draw_score, followed, from_left
from replays import HURT_TIME, Fights, map_of

MARINE, TANK, DEPOT = 48, 33, 19
VALUES = {MARINE: 50.0, TANK: 275.0}


def unit(tag, owner, kind=MARINE, x=0.0, y=0.0, health=45.0):
    return SimpleNamespace(
        tag=tag, owner=owner, unit_type=kind, pos=SimpleNamespace(x=x, y=y, z=8.0), radius=0.4, is_hallucination=False,
        health=health, shield=0.0, health_max=45.0, shield_max=0.0,
    )


def follow(*frames):
    """Each frame is its units and the tags that died."""
    fights = Fights(VALUES, {DEPOT})
    for frame, (units, dead) in enumerate(frames):
        fights.update(frame, units, set(dead))
    fights.finish()
    return fights.finished


def test_a_fight_ends_when_one_army_is_dead():
    a, tank, b = unit(1, 1), unit(2, 1, TANK), unit(3, 2)
    fight, = follow(([a], []), ([a, tank, b, unit(9, 2, DEPOT)], []), ([a, tank, b], []), ([tank], [1, 3]), ([tank], []))
    assert (fight.start, len(fight.frames), fight.winner) == (1, 3, 1)
    assert fight.armies[0] == {1: (325, 2), 2: (50, 1)}
    assert fight.armies[-1] == {1: (275, 1), 2: (0, 0)}
    assert fight.result(1) == "won" and fight.result(2) == "lost"


@pytest.mark.parametrize("dead", [[1, 2], []])
def test_removing_everything_is_no_kill(dead):
    armies = [unit(1, 1), unit(2, 2)]
    first, second = follow((armies, []), (armies, []), ([], dead), ([unit(3, 1), unit(4, 2)], []))
    assert first.winner is None and first.armies[-1] == {1: (50, 1), 2: (50, 1)}
    assert second.number == 2 and second.start == 3


def test_the_winner_of_one_fight_does_not_start_the_next():
    winner = unit(1, 1)
    fights = follow(([winner, unit(2, 2)], []), ([winner], [2]), ([winner, unit(4, 2)], []), ([unit(3, 1), unit(4, 2)], []))
    assert [f.start for f in fights] == [0, 3]


def test_units_out_of_sight_still_count():
    """Such as those in a Medivac."""
    a, b, c = unit(1, 1), unit(2, 1), unit(3, 2)
    fight, = follow(([a, b, c], []), ([a, c], []), ([a, b, c], []))
    assert [army[1] for army in fight.armies] == [(100, 2)] * 3
    assert fight.frames[1].keys() == {1, 3}


def test_hits_stay_visible_for_a_while():
    b = unit(2, 2)
    frames = [([unit(1, 1), b], []), ([unit(1, 1, health=39.0), b], []), ([unit(1, 1, health=33.0), b], [])]
    fight, = follow(*frames, *[frames[-1]] * HURT_TIME)
    assert [fight.frames[i][1].hit for i in (0, 1, 2, HURT_TIME, HURT_TIME + 1, HURT_TIME + 2)] == [0, 6, 12, 12, 6, 0]


def test_reinforcements_join_the_fight():
    ours, theirs = unit(1, 1), unit(2, 2)
    wave = [unit(3, 1, TANK, x=60), unit(4, 2, x=60)]
    fight, = follow(([ours, theirs], []), ([ours, theirs, *wave], []), ([*wave], [1, 2]), ([wave[0]], [4]))
    assert (len(fight.frames), fight.winner) == (4, 1)
    assert [army[1] for army in fight.armies] == [(50, 1), (325, 2), (275, 1), (275, 1)]
    # The bar of an army that grew still fits
    image = np.zeros((720, 1280, 3), np.uint8)
    draw_score(image, fight, 1, 1, "")
    assert not image[14:30, :12].any() and image[20, 20].any()


def test_damaged_buildings_are_shown_but_are_no_army():
    armies = [unit(1, 1, x=20), unit(2, 2, x=25)]
    near, old, far = (unit(tag, 2, DEPOT, x=x, health=h) for tag, x, h in ((7, 30, 45), (8, 30, 20), (9, 90, 45)))
    hit = [unit(7, 2, DEPOT, x=30, health=39), old, unit(9, 2, DEPOT, x=90, health=39)]
    fight, = follow(([*armies, near, old, far], []), ([*armies, *hit], []), *[([*armies, *hit], [])] * HURT_TIME)
    assert [set(buildings) for buildings in fight.buildings[:2]] == [set(), {7, 9}]
    assert fight.buildings[1][7].hit == 6 and fight.armies[1] == {1: (50, 1), 2: (50, 1)}
    # The view follows a building while it is attacked, but not to the other side of the map
    places = followed(fight)
    assert [sorted(p[:, 0]) for p in (places[0], places[1], places[HURT_TIME + 1])] == [[20, 25], [20, 25, 30], [20, 25]]


def test_the_view_still_shows_where_the_last_unit_fell():
    a, b = unit(1, 1, x=20), unit(2, 2, x=30)
    fight, = follow(([a, b], []), ([a], [2]))
    assert sorted(followed(fight)[-1][:, 0]) == [20, 30]


def test_the_view_stays_on_the_fight_until_reinforcements_get_there():
    def kept(reinforcements_at):
        spots = [(20.0 + i, 20.0) for i in range(3)] + [(reinforcements_at + i, 20.0) for i in range(8)] + [(30.0, 20.0)] * 4
        return main_groups(np.array(spots), np.array([1] * 11 + [2] * 4), np.full(15, 50.0))

    assert kept(70.0).tolist() == [True] * 3 + [False] * 8 + [True] * 4
    assert kept(42.0).all()


def test_the_view_leaves_out_stragglers():
    ours = [(20 + i, 20.0) for i in range(10)] + [(80, 80)]
    theirs = [(30.0, 25.0)]
    positions, sides = np.array(ours + theirs, dtype=float), np.array([1] * 11 + [2])
    keep = main_groups(positions, sides, np.full(12, 50.0))
    assert keep.tolist() == [True] * 10 + [False, True]
    # Before the fight, a split army is no straggler, and neither is one expensive unit
    positions[-1] = 30, 60
    assert main_groups(positions, sides, np.array([50.0] * 10 + [300, 50])).all()


@pytest.fixture
def ground():
    """A map of 100 x 80 with a cliff in the middle: 8 high on the left, 12 on the right."""
    levels = np.full((80, 100), (8 + 16) * 8, np.uint8)
    levels[:, 50:] = (12 + 16) * 8
    return Ground(SimpleNamespace(
        map_size=SimpleNamespace(x=100, y=80), terrain_height=SimpleNamespace(data=levels.tobytes()),
        playable_area=SimpleNamespace(p0=SimpleNamespace(x=5, y=5), p1=SimpleNamespace(x=95, y=75)),
    ))


def test_the_camera_height_blends_at_cliffs(ground):
    heights = ground.under(np.array([[20.0, 40.0], [48.0, 40.0], [80.0, 40.0]]))[:, 2]
    assert heights == pytest.approx([8, heights[1], 12]) and 8.1 < heights[1] < 11.9


@pytest.mark.parametrize("size", [(1280, 720), (1080, 1920), (640, 720), (1080, 960)])
@pytest.mark.parametrize("corner", [(40.0, 40.0), (6.0, 6.0), (90.0, 70.0)])
def test_every_followed_unit_is_in_the_picture(ground, size, corner):
    """Also at the edge of the map, where the camera cannot look at the fight itself."""
    rng, layout = np.random.default_rng(3), Layout(size)
    places = np.array(corner) + rng.uniform(0, 5, (20, 2))
    height = 8.0 if corner[0] < 50 else 12.0
    frames = [np.column_stack([places + [0.01 * i, 0], np.full(20, height)])[: 20 - i // 10] for i in range(100)]
    targets, distances = plan_view(frames, layout, ground)
    rendered = render_size(targets, distances, layout, ground)
    cameras, camera_distances = plan_camera(targets, distances, layout, ground, rendered[0] / rendered[1])
    assert (cameras[:, :2] >= ground.lowest).all() and (cameras[:, :2] <= ground.highest).all()
    for i in (0, 50, 99):
        view = View(targets[i], distances[i], cameras[i], camera_distances[i], rendered, layout)
        for point in frames[i]:
            x, y = view.place(point)
            assert 0 < x < size[0] and 0.05 * size[1] < y < 0.97 * size[1]
        # Nothing of the video lies outside of what the game rendered
        left, top = view.offset
        assert left < 1 and top < 1
        assert left + view.scale * rendered[0] > size[0] - 1 and top + view.scale * rendered[1] > size[1] - 1


def test_the_middle_of_the_view_is_the_target():
    view = View(np.array([20.0, 20, 8]), 20.0, np.array([20.0, 20, 8]), 20.0, (1280, 720), Layout((1280, 720), 0.5))
    assert view.place(np.array([20.0, 20, 8])) == pytest.approx([640, 360])
    # Half the height of the view, one unit per unit of distance
    assert view.place(np.array([21.0, 20, 8]))[0] - 640 == pytest.approx(360 / SLOPE / 20)
    assert math.isclose(view.unit, 360 / SLOPE / 20)


def test_scores_are_on_the_side_of_their_army():
    fight, = follow(([unit(1, 1, x=60), unit(2, 2, x=20)], []), ([unit(1, 1, x=10), unit(2, 2, x=20)], []))
    assert from_left(fight) == [2, 1]


def test_a_replay_finds_the_version_of_its_map(tmp_path, monkeypatch):
    monkeypatch.setattr("replays.mpyq.MPQArchive", lambda path: SimpleNamespace(
        read_file=lambda name: b'{"MapName": "Made_empty.SC2Map"}'))
    folder = tmp_path / "runs/tests"
    for version in ("one", "two"):
        (tmp_path / "runs/replays/maps" / version).mkdir(parents=True)
        (tmp_path / "runs/replays/maps" / version / "Made_empty.SC2Map").write_text(version)
    folder.mkdir()
    (folder / "new.map.txt").write_text("two")
    assert map_of(folder / "new.SC2Replay") == b"two"
    (folder / "Made_empty.SC2Map").write_text("beside")
    assert map_of(folder / "new.SC2Replay") == b"two"
    assert map_of(folder / "old.SC2Replay") == b"beside"
