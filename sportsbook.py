import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

ROOT = "https://eu-offering-api.kambicdn.com/offering/v2018/rsi2uspa/"
QUERY = "?lang=en_US&market=US"
BOOK = "BetRivers PA (Kambi)"
TEAMS = dict(zip(
    "ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS".split(),
    "Cardinals Falcons Ravens Bills Panthers Bears Bengals Browns Cowboys Broncos Lions Packers Texans Colts Jaguars Chiefs Rams Chargers Raiders Dolphins Vikings Patriots Saints Giants Jets Eagles Steelers Seahawks 49ers Buccaneers Titans Commanders".split()
))
LABELS = {"Pass Attempts": "attempts", "Pass Completions": "completions",
          "Passing Yards": "passing_yards", "Interceptions Thrown": "passing_interceptions",
          "Touchdown Passes Thrown": "passing_tds", "Rushing Attempts": "carries",
          "Rushing Yards": "rushing_yards", "Receptions": "receptions",
          "Receiving Yards": "receiving_yards", "Targets": "targets"}
MARKETS = {f"Total {label} by the Player - Including Overtime": key for label, key in LABELS.items()}


def player_key(name):
    return re.sub(r" (jr|sr|ii|iii|iv)$", "", re.sub(r"[^a-z0-9 ]", "", name.lower()).strip())


def pregame_props(schedule, current, fetch):
    raw, meta = fetch(ROOT + "listView/american_football/nfl/all/all/matches.json" + QUERY)
    if not raw:
        return {}, meta
    events = {}
    for item in json.loads(raw).get("events", []):
        event = item["event"]
        start = datetime.fromisoformat(event["start"].replace("Z", "+00:00"))
        events[(event["awayName"].split()[-1], event["homeName"].split()[-1], start)] = event["id"]
    matched = {}
    for game in schedule.values():
        start = datetime.fromisoformat(game["kickoff"])
        key = TEAMS.get(game["away_team"]), TEAMS.get(game["home_team"]), start
        if key in events and start > current:
            matched[game["game_id"]] = events[key]

    def get_game(entry):
        game, event = entry
        url = ROOT + f"betoffer/event/{event}.json" + QUERY
        body, source = fetch(url)
        offers, duplicates = {}, set()
        if not body:
            return game, offers
        for offer in json.loads(body).get("betOffers", []):
            criterion = offer["criterion"]
            market = MARKETS.get(criterion.get("englishLabel"))
            if not market or criterion.get("lifetime") != "FULL_TIME_OVERTIME" or "OFFERED_PREMATCH" not in offer.get("tags", []):
                continue
            sides = {o["type"]: o for o in offer["outcomes"] if o.get("status") == "OPEN"}
            over, under = sides.get("OT_OVER"), sides.get("OT_UNDER")
            available = [side for side in (over, under) if side and side.get("oddsAmerican")]
            if not available:
                continue
            first = available[0]
            line = first.get("line")
            if not isinstance(line, int) or not first.get("participant") or any(
                side.get("line") != line or side.get("participantId") != first.get("participantId")
                for side in available
            ):
                continue
            key = player_key(first["participant"]), market
            if key in offers:
                duplicates.add(key)
            offers[key] = dict(line=line / 1000, over=(over or {}).get("oddsAmerican"), under=(under or {}).get("oddsAmerican"),
                               book=BOOK, source=url, retrieved=source["retrieved"],
                               updated=max(side.get("changedDate", "") for side in available))
        return game, {key: quote for key, quote in offers.items() if key not in duplicates}

    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(get_game, matched.items())), meta
