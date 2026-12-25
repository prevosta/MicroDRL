"""Work with aiarena.net from the command line, using the API token in .env.

python aiarena.py upload MicroDRL bot.zip                               a new version of a bot you own
python aiarena.py join MicroDRL 38                                      enter a competition (leave: add --leave)
python aiarena.py request MicroDRL sharpy-micro-T Tier1MicroAIArena_v6  ask for a match on one map (-n 3 for three)
python aiarena.py request MicroDRL sharpy-micro-T "Some pool" --pool    ... or on the maps of a map pool
python aiarena.py matches MicroDRL                                      its latest matches and their results
python aiarena.py replays MicroDRL                                      download their replays and our bot's logs
python aiarena.py bot MicroDRL                                          a bot, its competitions and results
python aiarena.py competitions                                          the competitions, newest first
python aiarena.py ranking 29                                            the bots of a competition, best first

`--dry` on upload, join and request only shows what would be sent. The token is from https://aiarena.net/profile/token/.
Matches are asked for the way the site's own dashboard does it. A free account gets 30 per 30 days.
"""
import argparse
import base64
import collections
import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

SITE = "https://aiarena.net"
ROOT = Path(__file__).parent
REPLAYS = ROOT / "runs/ladder/replays"
REQUEST = "mutation($input: RequestMatchInput!) { requestMatch(input: $input) { match { id } errors { field messages } } }"
JOIN = (
    "mutation($input: UpdateCompetitionParticipationInput!) "
    "{ updateCompetitionParticipation(input: $input) { errors { field messages } } }"
)


def token() -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "AIARENA_API_TOKEN":
            return value.strip().strip("\"'")
    raise SystemExit("No AIARENA_API_TOKEN in .env. Get one at https://aiarena.net/profile/token/")


def send(url: str, body: bytes | None = None, content_type: str = "application/json", method: str | None = None) -> bytes:
    headers = {"User-Agent": "python-client", "Content-Type": content_type}
    if url.startswith(SITE + "/"):  # files are stored elsewhere, behind links that need no token
        headers["Authorization"] = f"Token {token()}"
    elif body is not None:
        raise SystemExit(f"Not sending anything to {url.split('?')[0]}")
    request = urllib.request.Request(url, body, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise SystemExit(f"{url.split('?')[0]} answered {error.code}: {error.read().decode(errors='replace')[:300]}")
    except (urllib.error.URLError, TimeoutError) as error:
        raise SystemExit(f"{url.split('?')[0]} gave no answer: {error}")


def get(path: str, **query) -> dict:
    """One answer of the REST API."""
    return json.loads(send(f"{SITE}/api/{path}" + ("?" + urllib.parse.urlencode(query) if query else "")))


def rows(path: str, most: int = 1000, **query) -> list[dict]:
    """The rows of a list of the REST API, over as many pages as needed."""
    found, page = [], get(path, limit=min(most, 100), **query)
    while True:
        found += page["results"]
        if not page.get("next") or len(found) >= most:
            return found[:most]
        page = json.loads(send(page["next"]))


def mutate(query: str, name: str, values: dict):
    """Run a mutation of the site's dashboard."""
    answer = json.loads(send(f"{SITE}/graphql/", json.dumps({"query": query, "variables": {"input": values}}).encode()))
    errors = answer.get("errors") or ((answer.get("data") or {}).get(name) or {}).get("errors")
    if errors:
        raise SystemExit(f"Refused: {json.dumps(errors)[:400]}")


def find(kind: str, name: str) -> dict:
    """The bot, map or map pool with exactly this name, or with this number."""
    if name.isdigit():
        return get(f"{kind}/{name}/")
    found = [x for x in rows(kind + "/", name=name) if x["name"] == name]
    if len(found) != 1:
        raise SystemExit(f"{len(found)} {kind} are named {name}")
    return found[0]


def global_id(kind: str, number: int) -> str:
    """How the dashboard names things."""
    return base64.b64encode(f"{kind}:{number}".encode()).decode()


def names(bots: set[int]) -> dict[int, str]:
    return {bot: get(f"bots/{bot}/")["name"] for bot in bots}


def played(bot: dict, most: int) -> list[dict]:
    """The latest matches of a bot, newest first, each with `result` (None until played) and our part in it."""
    matches = []
    for part in rows("match-participations/", most, bot=bot["id"], ordering="-id"):
        results = get("results/", match=part["match"])["results"]
        matches.append({"id": part["match"], "ours": part, "result": results[0] if results else None})
    return matches


def outcome(bot: dict, result: dict) -> str:
    if result["winner"] is None:
        return result["type"]
    return "won" if result["winner"] == bot["id"] else "lost"


def upload(args):
    bot, zipped = find("bots", args.bot), Path(args.zip)
    print(f"{zipped} ({zipped.stat().st_size / 1e6:.2f} MB) becomes the new version of {bot['name']} ({bot['id']})")
    if args.dry:
        return
    boundary = uuid.uuid4().hex
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="bot_zip"; filename="bot.zip"\r\n'
        "Content-Type: application/zip\r\n\r\n"
    ).encode() + zipped.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    send(f"{SITE}/api/bots/{bot['id']}/", body, f"multipart/form-data; boundary={boundary}", "PATCH")
    there, here = get(f"bots/{bot['id']}/"), hashlib.md5(zipped.read_bytes()).hexdigest()
    if there["bot_zip_md5hash"] != here:
        raise SystemExit(f"The zip there has checksum {there['bot_zip_md5hash']}, ours {here}: the upload did not arrive")
    print(f"Uploaded and checked: the zip there has our checksum, updated {there['bot_zip_updated'][:19]}")


def join(args):
    bot, competition = find("bots", args.bot), get(f"competitions/{args.competition}/")
    print(f"{bot['name']} {'leaves' if args.leave else 'enters'} {competition['name']} ({competition['status']})")
    if args.dry:
        return
    mutate(JOIN, "updateCompetitionParticipation", {
        "bot": global_id("BotType", bot["id"]), "competition": global_id("CompetitionType", competition["id"]),
        "active": not args.leave,
    })
    print("Done")


def request(args):
    bot1, bot2 = find("bots", args.bot), find("bots", args.opponent)
    where = find("map-pools" if args.pool else "maps", args.map)
    print(f"{bot1['name']} ({bot1['id']}) against {bot2['name']} ({bot2['id']}) on {where['name']}, {args.n} time(s)")
    values = {"bot1": global_id("BotType", bot1["id"]), "bot2": global_id("BotType", bot2["id"]), "matchCount": args.n}
    if args.pool:
        values |= {"mapSelectionType": "map_pool", "mapPool": global_id("MapPoolType", where["id"])}
    else:
        values |= {"mapSelectionType": "specific_map", "chosenMap": global_id("MapType", where["id"])}
    if args.dry:
        print(json.dumps(values, indent=2))
        return
    mutate(REQUEST, "requestMatch", values)
    print(f"Requested. See them with: python aiarena.py matches {bot1['name']}")


def matches(args):
    bot = find("bots", args.bot)
    for match in played(bot, args.n):
        result = match["result"]
        if not result:
            print(f"{match['id']}  not played yet  {SITE}/matches/{match['id']}/")
            continue
        change = match["ours"].get("elo_change")
        print(
            f"{match['id']}  {result['created'][:16]}  {outcome(bot, result):5}  {result['bot1_name']} against "
            f"{result['bot2_name']}  {result['game_steps']} frames"
            + (f"  elo {change:+}" if change else "") + f"  {SITE}/matches/{match['id']}/"
        )


def replays(args):
    bot = find("bots", args.bot)
    REPLAYS.mkdir(parents=True, exist_ok=True)
    for match in played(bot, args.n):
        result = match["result"]
        files = {".SC2Replay": result and result.get("replay_file"), "_log.zip": match["ours"].get("match_log")}
        for ending, url in files.items():
            name = f"{match['id']}_{outcome(bot, result)}{ending}" if result else ""
            if url and not (REPLAYS / name).exists():
                (REPLAYS / name).write_bytes(send(url))
                print(f"Saved {REPLAYS / name}")
    print(f"Replays of {bot['name']} are in {REPLAYS}")


def show_bot(args):
    bot = find("bots", args.bot)
    print(
        f"{bot['name']} ({bot['id']})  {bot['type']}  race {bot['plays_race']['label']}  created {bot['created'][:10]}  "
        f"zip of {bot['bot_zip_updated'][:16]}  checksum {bot['bot_zip_md5hash']}"
    )
    for part in rows("competition-participations/", bot=bot["id"]):
        print(
            f"  {get('competitions/%d/' % part['competition'])['name']}: elo {part['elo']}, {part['match_count']} "
            f"matches, {part['win_perc']:.1f}% won, {part['crash_perc']:.1f}% crashed, {'active' if part['active'] else 'left'}"
        )
    results = [(m, m["result"]) for m in played(bot, args.n) if m["result"]]
    if not results:
        print(f"  No finished match among its latest {args.n}")
        return
    tally, opponents = collections.Counter(), collections.defaultdict(collections.Counter)
    for _, result in results:
        tally[outcome(bot, result)] += 1
        other = result["bot2_name"] if result["bot1_name"] == bot["name"] else result["bot1_name"]
        opponents[other][outcome(bot, result)] += 1
    steps = [m["ours"]["avg_step_time"] for m, _ in results if m["ours"].get("avg_step_time")]
    print(f"  Latest {len(results)} finished matches: {dict(tally)}" + (
        f", {1000 * sum(steps) / len(steps):.1f} ms per step" if steps else ""
    ))
    for other, counts in sorted(opponents.items()):
        print(f"    against {other}: {dict(counts)}")


def competitions(args):
    for c in rows("competitions/", ordering="-id"):
        mode = {1: "melee", 2: "micro"}.get(c["game_mode"], c["game_mode"])
        print(f"{c['id']:3}  {c['status']:8}  {mode:5}  {c['name']}  {(c['date_opened'] or '')[:10]} to {(c['date_closed'] or '')[:10]}")


def ranking(args):
    parts = [p for p in rows("competition-participations/", competition=args.competition, ordering="-elo") if p["match_count"]]
    called = names({p["bot"] for p in parts})
    for place, part in enumerate(parts, 1):
        print(
            f"{place:3}  elo {part['elo']:5}  {part['win_perc']:5.1f}% won  {part['crash_perc']:4.1f}% crashed  "
            f"{part['match_count']:6} matches  {called[part['bot']]}"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(run, *arguments: str, n: str | None = None, flags: tuple[str, ...] = ()):
        p = commands.add_parser(run.__name__.removeprefix("show_"))
        for argument in arguments:
            p.add_argument(argument)
        if n:
            p.add_argument("-n", type=int, default=int(n.split()[0]), help=n.split(maxsplit=1)[1])
        for flag in flags:
            p.add_argument(f"--{flag}", action="store_true")
        p.set_defaults(run=run)

    command(upload, "bot", "zip", flags=("dry",))
    command(join, "bot", "competition", flags=("leave", "dry"))
    command(request, "bot", "opponent", "map", n="1 how many matches", flags=("pool", "dry"))
    command(matches, "bot", n="5 how many to show")
    command(replays, "bot", n="5 how many of its latest matches")
    command(show_bot, "bot", n="50 how many of its latest matches to count")
    command(competitions)
    command(ranking, "competition")
    args = parser.parse_args()
    args.run(args)
