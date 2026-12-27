"""Can the map's script give each player upgrades for one fight and take them back? And what do they change that view.py does not see?
Run in the microdrl image with the repository on /app and the maps on /maps: python -B FILE [number of the first case]

The map's script gets one more trigger: it reads chat messages like "1 Stimpack 1 2 Charge 1" (player, upgrade, level) and sets them.
The micro arena's own script gives and takes back upgrades with the same call."""
import sys; sys.path[:0] = ["/app"]
import bz2, hashlib, re
from pathlib import Path
import mpyq
from s2clientprotocol import query_pb2, raw_pb2, sc2api_pb2
from sc2.ids.ability_id import AbilityId as A
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
import battle, battlefield
from view import Kind

SCRIPT = b"""include "TriggerLibs/NativeLib"
trigger t;
bool f(bool a,bool b){string s=EventChatMessage(false);int i=1;while(StringWord(s,i)!=""){libNtve_gf_SetUpgradeLevelForPlayer(StringToInt(StringWord(s,i)),StringWord(s,i+1),StringToInt(StringWord(s,i+2)));i=i+3;}return true;}
void InitMap(){libNtve_InitLib();t=TriggerCreate("f");TriggerAddEventChatMessage(t,c_playerAny,"",false);}
"""


def with_upgrades(path, ai=False):
    archive = mpyq.MPQArchive(str(path)); block = archive.block_table[archive.get_hash_table_entry(battlefield.SCRIPT).block_table_index]
    packed = battlefield.BZIP2 + bz2.compress(SCRIPT.ljust(len(archive.read_file(battlefield.SCRIPT))))
    assert len(packed) <= block.archived_size, (len(packed), block.archived_size)
    packed = packed.ljust(block.archived_size, b"\0"); data = bytearray(path.read_bytes()); start = archive.header["offset"] + block.offset
    data[start : start + len(packed) + 16] = packed + hashlib.md5(packed).digest(); return bytes(data)


def upgrades(game, words):
    game.run(game.client.chat_send(words, False)); step(game, 4)


def step(game, frames): game.run(game.client.step(frames)); game.run(game._observe())
def mine(game): return [u for u in game.units if u.alliance in (1, 4)]


def clear(game):
    while old := [u.tag for u in mine(game)]: game.run(game.client.debug_kill_unit(old)); step(game, 8)


def make(game, kind, player, x=0.0):
    before = {u.tag for u in mine(game)}
    game.run(game.client.debug_create_unit([(kind, 1, Point2((game.x + x, game.y)), player)])); step(game, 4)
    return next(u.tag for u in mine(game) if u.tag not in before and u.unit_type == kind.value)


def unit(game, tag): return next((u for u in game.units if u.tag == tag), None)


def order(game, tag, ability, x=None, target=None):
    o = raw_pb2.ActionRawUnitCommand(unit_tags=[tag], ability_id=ability.value)
    if x is not None: o.target_world_space_pos.x, o.target_world_space_pos.y = game.x + x, game.y
    if target: o.target_unit_tag = target
    a = sc2api_pb2.Action(action_raw=raw_pb2.ActionRaw(unit_command=o))
    return list(game.run(game.client._execute(action=sc2api_pb2.RequestAction(actions=[a]))).action.result)


def speed(game, tag):
    """The most it moves in 8 frames, in distance per 16 frames."""
    best = 0.0
    for goal in (4, -4):
        order(game, tag, A.MOVE_MOVE, x=goal)
        for _ in range(6):
            a = unit(game, tag).pos; ax, ay = a.x, a.y; step(game, 8); b = unit(game, tag).pos; best = max(best, ((b.x - ax) ** 2 + (b.y - ay) ** 2) ** .5 * 2)
    return best


def period(game, tag, target):
    """Frames between the first and the last loss of life of a target that does nothing, per attack."""
    order(game, tag, A.ATTACK_ATTACK, target=target); hits, last = [], None
    for _ in range(160):
        u = unit(game, target)
        if u is None: break
        now = u.health + u.shield
        if last is not None and now < last - 1.5 and (not hits or game.frame - hits[-1][0] > 3): hits.append((game.frame, last - now))
        last = now; step(game, 1)
    return ((hits[-1][0] - hits[0][0]) / (len(hits) - 1) if len(hits) > 1 else None), [round(h[1], 1) for h in hits[:4]]


def offered(game, tag):
    q = query_pb2.RequestQuery(abilities=[query_pb2.RequestQueryAvailableAbilities(unit_tag=tag)])
    return {x.ability_id for x in game.run(game.client._execute(query=q)).query.abilities[0].abilities}


def look(game, kind, player, stim=None):
    clear(game); tag = make(game, kind, player); base = Kind(next(d for d in game.unit_data if d.unit_id == kind.value)); u = unit(game, tag)
    text = f"{kind.name:10} player {player}: life {u.health_max:.0f}, levels {u.attack_upgrade_level}/{u.armor_upgrade_level}/{u.shield_upgrade_level}"
    if stim: text += f", stim offered {stim.value in offered(game, tag)}, ordered {order(game, tag, stim)}"; step(game, 2)
    text += f", speed {speed(game, tag):.2f} (view {base.speed:.2f})"
    if stim and unit(game, tag): order(game, tag, stim)
    if kind == U.BANELING: return print(text, flush=True)  # it would blow itself up
    dummy = make(game, U.SUPPLYDEPOT, 3 - player, 3.0); every, hits = period(game, tag, dummy)
    text += f", period {every and round(every, 1)} (view {base.period:.1f}), hits {hits}, buffs {list(unit(game, tag).buff_ids)}"
    print(text, flush=True)


if __name__ == "__main__":
    battle.without_bases = with_upgrades
    g = battle.Game(); g.start(Path("/maps/PylonAIE_v4.SC2Map")); place = next(p for p in g.places(1) if p.kind == "open"); g.x, g.y = place.ends[0]
    data = g.run(g.client._execute(data=sc2api_pb2.RequestData(upgrade_id=True))).data.upgrades; names = {u.upgrade_id: u.name for u in data}
    print("names", [n for n in names.values() if re.search("Stim|Shield|Punish|Infantry|zergling|Charge|Adept|Glial|Centri|Missile|Melee|Ground", n)])
    known = lambda: [names[i] for i in g.observation.raw_data.player.upgrade_ids]
    CASES = [("Stimpack", U.MARINE, A.EFFECT_STIM_MARINE), ("Stimpack", U.MARAUDER, A.EFFECT_STIM_MARAUDER), ("ShieldWall", U.MARINE, None),
             ("TerranInfantryWeaponsLevel1", U.MARINE, None), ("TerranInfantryArmorsLevel1", U.MARINE, None), ("zerglingmovementspeed", U.ZERGLING, None),
             ("zerglingattackspeed", U.ZERGLING, None), ("Charge", U.ZEALOT, None), ("AdeptPiercingAttack", U.ADEPT, None),
             ("GlialReconstitution", U.ROACH, None), ("CentrificalHooks", U.BANELING, None), ("ProtossGroundWeaponsLevel1", U.ZEALOT, None),
             ("ProtossShieldsLevel1", U.ZEALOT, None), ("ZergMissileWeaponsLevel1", U.ROACH, None)]
    step(g, 4); print("known at the start", known())
    for name, kind, stim in CASES[int(sys.argv[1]) if len(sys.argv) > 1 else 0:]:
        for player in (1, 2):
            print(f"-- {name} for player {player}")
            look(g, kind, player); upgrades(g, f"{player} {name} 1"); print("   known", known()); look(g, kind, player, stim)
            other = 3 - player; clear(g); t = make(g, kind, other); print("   other player: life", unit(g, t).health_max, "stim offered", bool(stim and stim.value in offered(g, t)), "speed", round(speed(g, t), 2))
            upgrades(g, f"{player} {name} 0"); print("   after taking it back: known", known()); look(g, kind, player)
    print("-- both at once"); upgrades(g, "1 Stimpack 1 1 ShieldWall 1 2 zerglingmovementspeed 1 2 ZergMeleeWeaponsLevel1 1 2 ZergMeleeWeaponsLevel2 1"); print("known", known()); look(g, U.MARINE, 1); look(g, U.ZERGLING, 2)
    after = g.run(g.client._execute(data=sc2api_pb2.RequestData(unit_type_id=True))).data.units
    print("the game's data now: Zergling speed", next(u.movement_speed for u in after if u.unit_id == U.ZERGLING.value))
    print("-- units that are there when it changes"); clear(g); t = make(g, U.MARINE, 1); upgrades(g, "1 ShieldWall 0 1 Stimpack 0"); print("life", unit(g, t).health_max, "known", known())
    print("-- Concussive Shells"); upgrades(g, "1 PunisherGrenades 1 2 zerglingmovementspeed 0"); clear(g); m = make(g, U.MARAUDER, 1, -4); z = make(g, U.ZEALOT, 2, 0); order(g, z, A.MOVE_MOVE, x=8); order(g, m, A.ATTACK_ATTACK, target=z)
    for _ in range(14):
        a = unit(g, z).pos; ax = a.x; step(g, 4); u = unit(g, z); print(f"  {(u.pos.x - ax) * 4:.2f}", list(u.buff_ids), end=""); 
    print(); g.start(Path("/maps/LeyLinesAIE_v3.SC2Map")); step(g, 4); print("a new map: known", known()); g.close()
