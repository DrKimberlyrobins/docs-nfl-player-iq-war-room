"""Refresh the public NFL board and append immutable pregame snapshots."""
from sportsbook import pregame_props, player_key, BOOK

import csv
import gzip
import io
import json
import math
import os
import statistics as st
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

DATA = Path("site/data")
ARCHIVE = DATA / "receipts"
ET, CT = ZoneInfo("America/New_York"), ZoneInfo("America/Chicago")
GAMES = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
RELEASE = "https://github.com/nflverse/nflverse-data/releases/download/"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/"
MARKETS = {
    "QB": ("attempts", "completions", "passing_yards", "passing_interceptions",
           "passing_tds", "carries", "rushing_yards"),
    "RB": ("carries", "rushing_yards", "targets", "receptions", "receiving_yards"),
    "WR": ("targets", "receptions", "receiving_yards"),
    "TE": ("targets", "receptions", "receiving_yards"),
}
DRIVER = {"completions": "attempts", "passing_yards": "attempts",
          "passing_interceptions": "attempts", "passing_tds": "attempts",
          "rushing_yards": "carries", "receptions": "targets", "receiving_yards": "targets"}
BLOCKED = {"out", "doubtful", "injured reserve", "inactive", "suspended", "pup"}
METHODS = ("season", "recent5", "opportunity")
OFFENSE = ("attempts", "completions", "passing_yards", "passing_interceptions",
           "passing_tds", "carries", "rushing_yards", "sacks_suffered", "targets")
VERSION = "1.0"


def now():
    return datetime.now(timezone.utc)


def timestamp(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def kickoff(row):
    return timestamp(row["kickoff"])


def num(value):
    return float(value) if value not in (None, "", "NA", "NaN") else 0.0


def mean(values):
    return st.mean(values) if values else None


def rounded(value):
    return round(value, 3) if value is not None else None


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": "DocsNFLPlayerIQ/1.0"}), timeout=45) as response:
        return response.read(), {"url": url, "retrieved": now().isoformat(),
                                 "modified": response.headers.get("Last-Modified")}


def optional(url):
    try:
        return fetch(url)
    except Exception as error:
        print(f"Source unavailable: {url.split('?')[0]} ({type(error).__name__})")
        return None, {"url": url.split("?")[0], "error": type(error).__name__, "retrieved": now().isoformat()}


def rows(raw):
    if raw is None:
        return iter(())
    payload = gzip.GzipFile(fileobj=io.BytesIO(raw)) if raw[:2] == b"\x1f\x8b" else io.BytesIO(raw)
    return csv.DictReader(io.TextIOWrapper(payload, encoding="utf-8-sig"))


def dump(path, value, immutable=False):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, separators=(",", ":"), allow_nan=False))
    if immutable:
        try:
            os.link(tmp, path)
        finally:
            tmp.unlink()
    else:
        tmp.replace(path)


def game_rows(raw, season):
    result = {}
    for row in rows(raw):
        if row["season"] != str(season) or not row["gametime"]:
            continue
        start = datetime.fromisoformat(f'{row["gameday"]}T{row["gametime"]}').replace(tzinfo=ET)
        row.update(kickoff=start.astimezone(timezone.utc).isoformat(),
                   date=start.astimezone(CT).date().isoformat())
        result[row["game_id"]] = row
    return result


def stat_rows(raw, schedule):
    for row in rows(raw):
        game = schedule.get(row["game_id"])
        if not game or not game["away_score"] or kickoff(game) >= now():
            continue
        pos = row["position"]
        if pos not in MARKETS or not row["player_id"]:
            continue
        yield dict({key: num(row[key]) for key in set(OFFENSE) | {"receptions", "receiving_yards"}},
                   id=row["player_id"], name=row["player_display_name"], pos=pos, team=row["team"],
                   opponent=row["opponent_team"], date=game["date"], game=row["game_id"],
                   start=game["kickoff"], home=row["team"] == game["home_team"])


def team_totals(stats):
    totals = defaultdict(Counter)
    for row in stats:
        team = totals[row["game"], row["team"]]
        team.update({key: row[key] for key in OFFENSE})
        if row["pos"] != "QB":
            team[f'{row["pos"]}_receptions'] += row["receptions"]
    return totals


def matchup(totals, schedule, team, before, defense=False):
    values = []
    for (game_id, offense), counters in totals.items():
        game = schedule[game_id]
        if game["kickoff"] >= before:
            continue
        opponent = game["home_team"] if offense == game["away_team"] else game["away_team"]
        if (opponent if defense else offense) == team:
            values.append(counters)
    return values


def project(history, key, offense, defense, totals):
    values = [row[key] for row in history]
    base, recent = mean(values), mean(values[-5:])
    driver = DRIVER.get(key, key)
    rate = None
    if key in DRIVER:
        tries = sum(row[driver] for row in history)
        rate = sum(values) / tries if tries else None
    team_key = "attempts" if driver == "targets" else driver
    denominators = [totals[row["game"], row["team"]][team_key] for row in history]
    share = sum(row[driver] for row in history) / sum(denominators) if sum(denominators) else 0
    pace = mean([row[team_key] for row in offense])
    allowance = mean([row[team_key] for row in defense])
    volume = mean([v for v in (pace, allowance) if v is not None])
    opportunity = (mean([row[driver] for row in history[-5:]]) + volume * share) / 2 if volume is not None else mean([row[driver] for row in history[-5:]])
    if key in DRIVER:
        if key == "passing_interceptions":
            defense_attempts = sum(row["attempts"] for row in defense)
            if defense_attempts and rate is not None:
                rate = (rate + sum(row[key] for row in defense) / defense_attempts) / 2
        opportunity = opportunity * rate if rate is not None else base
    return {"season": base, "recent5": recent, "opportunity": opportunity}


def directional_errors(errors):
    high = [error for error in errors if error > 1e-9]
    low = [-error for error in errors if error < -1e-9]
    return dict(high_n=len(high), low_n=len(low), exact_n=len(errors)-len(high)-len(low),
                high_avg=rounded(mean(high)), low_avg=rounded(mean(low)),
                bias=rounded(mean(errors)))


def evaluate(stats, totals, schedule):
    players, selection, holdout = defaultdict(list), defaultdict(list), defaultdict(list)
    dates = sorted({row["date"] for row in stats})
    weeks = sorted({int(schedule[row["game"]]["week"]) for row in stats})
    test_week = weeks[max(0, len(weeks) * 2 // 3)] if weeks else 100
    for date in dates:
        cached = {}
        day = [row for row in stats if row["date"] == date]
        for row in day:
            hist = players[row["id"]]
            if row["pos"] == "QB":
                hist = [game for game in hist if game["attempts"] >= 15]
            if len(hist) < 3:
                continue
            team, opp = row["team"], row["opponent"]
            for club, defensive in [(team, False), (opp, True)]:
                if (club, defensive) not in cached:
                    cached[club, defensive] = matchup(totals, schedule, club, date, defensive)
            for key in MARKETS[row["pos"]]:
                prediction = project(hist, key, cached[team, False], cached[opp, True], totals)
                target = holdout if int(schedule[row["game"]]["week"]) >= test_week else selection
                target[key].append({method: value - row[key] for method, value in prediction.items()})
        for row in day:
            players[row["id"]].append(row)
    table = {}
    for key in sorted(set().union(*MARKETS.values())):
        train, test = selection[key], holdout[key]
        errors = lambda sample: {m: rounded(mean([abs(row[m]) for row in sample])) for m in METHODS}
        training, validation = errors(train), errors(test)
        method = min(METHODS, key=lambda m: training[m]) if len(train) >= 30 else "season"
        baseline = validation["season"]
        skill = 1 - validation[method] / baseline if baseline else None
        table[key] = dict(method=method, selection_n=len(train), holdout_n=len(test),
                          selection_mae=training, holdout_mae=validation, skill=rounded(skill),
                          holdout_direction={m: directional_errors([row[m] for row in test]) for m in METHODS})
    return table, players, test_week


def summarize(history, key, opponent):
    values = [r[key] for r in history]
    def split(sample):
        return [rounded(mean(sample)), len(sample)]
    return dict(season=split(values), last3=split(values[-3:]), last5=split(values[-5:]),
                last10=split(values[-10:]), median=rounded(st.median(values)) if values else None,
                sd=rounded(st.stdev(values)) if len(values) > 1 else None,
                home=split([r[key] for r in history if r["home"]]),
                away=split([r[key] for r in history if not r["home"]]),
                opponent=split([r[key] for r in history if r["opponent"] == opponent]))


def play_context(raw, schedule, cutoff):
    offense, scripts, defense = defaultdict(dict), defaultdict(Counter), defaultdict(dict)
    for row in rows(raw):
        game = schedule.get(row["game_id"])
        team = row["posteam"]
        if not game or not game["away_score"] or kickoff(game) >= cutoff or not team:
            continue
        dropback = row["qb_dropback"] == "1"
        rush = row["rush_attempt"] == "1" and row["qb_kneel"] != "1" and not dropback
        if not (dropback or rush):
            continue
        game_id = row["game_id"]
        counts = offense[team].setdefault(game_id, Counter())
        allowed = defense[row["defteam"]].setdefault(game_id, Counter())
        margin = num(row["score_differential"])
        script = "leading" if margin > 0 else "trailing" if margin < 0 else "tied"
        counts[script] += 1
        counts[script + "_pass"] += dropback
        counts["neutral"] += abs(margin) <= 7 and num(row["qtr"]) <= 3
        counts["neutral_pass"] += dropback and abs(margin) <= 7 and num(row["qtr"]) <= 3
        counts["plays"] += 1
        counts["passes"] += dropback
        counts[("drive", row["drive"])] = 1
        allowed["dropbacks"] += dropback
        allowed["sacks"] += row["sack"] == "1"
        allowed["attempts"] += dropback and row["sack"] != "1" and row["qb_scramble"] != "1"
        for col, market, condition in (
            ("passer_player_id", "attempts", dropback and row["sack"] != "1" and row["qb_scramble"] != "1"),
            ("receiver_player_id", "targets", bool(row["receiver_player_id"])),
            ("rusher_player_id", "carries", rush or row["qb_scramble"] == "1"),
        ):
            if condition and row[col]:
                scripts[row[col]][f"{script}_{market}"] += 1
    result = {}
    for team, game_counts in offense.items():
        counts = sum(game_counts.values(), Counter())
        n = len(game_counts)
        allowed = sum(defense[team].values(), Counter())
        result[team] = {
            "Games": n, "Offensive plays/game": rounded(counts["plays"] / n),
            "Possessions/game (drives with an offensive play)": rounded(sum(sum(isinstance(k, tuple) for k in c) for c in game_counts.values()) / n),
            "Dropback share": rounded(counts["passes"] / counts["plays"]),
            "Sack rate on opposing dropbacks": rounded(allowed["sacks"] / allowed["dropbacks"]) if allowed["dropbacks"] else None,
        }
        for label in ("neutral", "leading", "trailing"):
            result[team][f"{label.title()} dropback share"] = rounded(counts[label + "_pass"] / counts[label]) if counts[label] else None
    return result, scripts


def grade(receipts, stats):
    actual = {(row["game"], row["id"]): row for row in stats}
    results, tracker = {}, defaultdict(list)
    primary = {}
    for receipt in receipts:
        previous = primary.get(receipt["game"])
        if previous is None or receipt["capture"] > previous["capture"]:
            primary[receipt["game"]] = receipt
    for receipt in receipts:
        for row in receipt["rows"]:
            current = actual.get((receipt["game"], row["id"]))
            if not current:
                continue
            key = row["market"]
            value = current[key]
            error = value - row["projection"]
            driver = DRIVER.get(key)
            opportunity_actual = current[driver] if driver else None
            opportunity_projected = row.get("opportunity")
            volume_error = None
            if driver and opportunity_projected:
                volume_error = (opportunity_actual - opportunity_projected) * row["projection"] / opportunity_projected
            settlement = None
            if row.get("line") is not None and row.get("direction"):
                line = row["line"]
                settlement = "push" if value == line else "win" if (value > line) == (row["direction"] == "over") else "loss"
            result = dict(actual=value, error=rounded(error), settlement=settlement,
                          actual_opportunity=opportunity_actual, volume_error=rounded(volume_error),
                          efficiency_error=rounded(error - volume_error) if volume_error is not None else None)
            results[f'{receipt["game"]}:{receipt["capture"]}:{row["id"]}:{key}'] = result
            if receipt is primary[receipt["game"]]:
                tracker[key].append((result, abs(value - row["baseline"])))
    summary = {}
    for key, samples in tracker.items():
        counts = Counter(r["settlement"] for r, _ in samples)
        trials = counts["win"] + counts["loss"]
        summary[key] = dict(n=len(samples), wins=counts["win"], losses=counts["loss"],
                            pushes=counts["push"], hit_rate=rounded(counts["win"] / trials) if trials else None,
                            mae=rounded(mean([abs(r["error"]) for r, _ in samples])),
                            baseline_mae=rounded(mean([b for _, b in samples])))
    return results, summary


def main():
    current = now()
    today = current.astimezone(CT).date()
    year = today.year - (today.month <= 2)
    end = today + timedelta(days=8)
    start = today - timedelta(days=21)
    sources = {"schedule": GAMES, "injuries": ESPN + "injuries",
               "scoreboard": ESPN + f"scoreboard?dates={today:%Y%m%d}",
               "tomorrow_scoreboard": ESPN + f"scoreboard?dates={today + timedelta(days=1):%Y%m%d}"}
    for key, path in {"stats": f"stats_player/stats_player_week_{year}",
                      "depth": f"depth_charts/depth_charts_{year}",
                      "rosters": f"weekly_rosters/roster_weekly_{year}",
                      "snaps": f"snap_counts/snap_counts_{year}",
                      "plays": f"pbp/play_by_play_{year}"}.items():
        sources[key] = RELEASE + path + ".csv.gz"
    with ThreadPoolExecutor(max_workers=8) as pool:
        downloads = dict(zip(sources, pool.map(optional, sources.values())))
    metadata = {key: meta for key, (_, meta) in downloads.items()}
    raw = {key: content for key, (content, _) in downloads.items()}
    for key in ("schedule", "stats"):
        if not raw[key]:
            raise RuntimeError(f"Required feed unavailable: {key}")
    schedule = game_rows(raw["schedule"], year)
    if not schedule:
        raise RuntimeError("Schedule contains no games")
    stats = sorted(stat_rows(raw["stats"], schedule), key=lambda row: row["start"])
    totals = team_totals(stats)
    metrics, history, holdout_week = evaluate(stats, totals, schedule)
    team_context, scripts = play_context(raw["plays"], schedule, current)
    roster, depth, injuries, active, snaps = {}, {}, {}, {}, defaultdict(list)
    for row in rows(raw["rosters"]):
        key = row["team"], row["gsis_id"]
        old = roster.get(key)
        if not old or int(row["week"]) >= int(old["week"]):
            roster[key] = row
    for row in roster.values():
        active[row["team"]] = max(active.get(row["team"], 0), int(row["week"]))
    for row in rows(raw["depth"]):
        if row["pos_grp"] != "3WR 1TE" or timestamp(row["dt"]) > current:
            continue
        team = row["team"]
        previous = depth.get(team)
        if previous is None or row["dt"] > previous[0]:
            depth[team] = (row["dt"], [])
        if row["dt"] == depth[team][0]:
            depth[team][1].append(row)
    injury_feed = json.loads(raw["injuries"]) if raw["injuries"] else {}
    metadata["injuries"]["source_timestamp"] = injury_feed.get("timestamp")
    for group in injury_feed.get("injuries", []):
        for row in group["injuries"]:
            athlete = row["athlete"]
            player_id = athlete.get("id") or athlete.get("links", [{}])[0].get("href", "").split("/id/")[-1].split("/")[0]
            key = group["id"], str(player_id)
            if timestamp(row["date"]) <= current and (key not in injuries or row["date"] > injuries[key]["date"]):
                injuries[key] = {k: row[k] for k in ("status", "date", "shortComment")}
                injuries[key]["name"] = athlete["displayName"]
                injuries[key]["position"] = athlete.get("position", {}).get("abbreviation")
    scoreboard = [event for key in ("scoreboard", "tomorrow_scoreboard") if raw[key]
                  for event in json.loads(raw[key]).get("events", [])]
    event_map = {event["id"]: event for event in scoreboard}
    for row in rows(raw["snaps"]):
        game = schedule.get(row["game_id"])
        if game and game["away_score"] and kickoff(game) < current and row["offense_pct"]:
            snaps[row["pfr_player_id"]].append((game["kickoff"], num(row["offense_pct"])))
    defense_all = {}
    for team in {game[side] for game in schedule.values() for side in ("away_team", "home_team")}:
        allowed = matchup(totals, schedule, team, current.isoformat(), True)
        defense_all[team] = {key: rounded(mean([r[key] for r in allowed])) for key in
                             ("attempts", "completions", "passing_yards", "carries", "rushing_yards",
                              "RB_receptions", "WR_receptions", "TE_receptions")}
        denominator = sum(row["attempts"] for row in allowed)
        defense_all[team]["INT per attempt"] = rounded(sum(row["passing_interceptions"] for row in allowed) / denominator) if denominator else None
    ranking = {}
    for key in next(iter(defense_all.values())):
        ordered = sorted(v[key] for v in defense_all.values() if v[key] is not None)
        ranking[key] = ordered[::-1] if key == "INT per attempt" else ordered
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    sportsbook, metadata['kambi'] = pregame_props(schedule, current, optional)
    board = []
    for game in sorted(schedule.values(), key=kickoff):
        if not start.isoformat() <= game["date"] <= end.isoformat():
            continue
        game_id = game["game_id"]
        event = event_map.get(game["espn"])
        espn_state = event.get("status", {}).get("type", {}).get("state") if event else None
        item = dict(id=game_id, date=game["date"], kickoff=game["kickoff"], stadium=game["stadium"],
                    roof=game["roof"], weather=((event or {}).get("competitions") or [{}])[0].get("weather"), players=[], teams={},
                    score=[game["away_score"], game["home_score"]], espn=game["espn"])
        names = (game["away_team"], game["home_team"])
        item["away"], item["home"] = names
        if kickoff(game) <= current or espn_state in {"in", "post"}:
            board.append(item)
            continue
        comp = (event or {}).get("competitions", [{}])[0]
        for team, opp, side in [(names[0], names[1], "away"), (names[1], names[0], "home")]:
            team_id = next((a["id"] for a in comp.get("competitors", []) if a["homeAway"] == side), None)
            if team_id is None:
                team_id = next((a["id"] for e in scoreboard for c in e.get("competitions", []) for a in c["competitors"]
                                if a["team"]["abbreviation"] == {"LA":"LAR","JAX":"JAX","WAS":"WSH"}.get(team, team)), None)
            chart_date, chart = depth.get(team, (None, []))
            injury_rows = [v for (t, _), v in injuries.items() if t == team_id]
            item["teams"][team] = dict(coach=game[side + "_coach"], injuries=injury_rows, chart=chart_date,
                                       context=team_context.get(team, {}), defense=defense_all[team],
                                       rank={k: ranking[k].index(v) + 1 for k, v in defense_all[team].items() if v is not None})
            offense = matchup(totals, schedule, team, game["kickoff"])
            defense = matchup(totals, schedule, opp, game["kickoff"], True)
            chosen = {}
            for entry in sorted(chart, key=lambda r: int(r["pos_rank"])):
                player_id = entry["gsis_id"]
                pos = entry["pos_abb"]
                pos = "WR" if pos.startswith("WR") else "RB" if pos in {"HB", "RB", "FB"} else pos
                rank = int(entry["pos_rank"])
                if pos not in MARKETS or not player_id or rank > (3 if pos == "RB" else 2):
                    continue
                status = injuries.get((team_id, entry["espn_id"]), {})
                if not status:
                    status = next((row for row in injury_rows if row["name"] == entry["player_name"]), {})
                roster_row = roster.get((team, player_id), {})
                if status.get("status", "").lower() in BLOCKED or (
                    roster_row and int(roster_row["week"]) == active[team] and roster_row["status"] not in {"ACT", "A01"}
                    and status.get("status") != "Active"):
                    continue
                if pos == "QB" and any(p[0] == "QB" for p in chosen.values()):
                    continue
                chosen.setdefault(player_id, (pos, entry, status, roster_row, rank))
            for player_id, (pos, entry, status, roster_row, depth_rank) in chosen.items():
                hist = history[player_id]
                if not hist and depth_rank > 1 and pos != "QB":
                    continue
                starts_proxy = [r for r in hist if r["attempts"] >= 15] if pos == "QB" else hist
                usable = starts_proxy if pos == "QB" else hist
                player = dict(id=player_id, name=entry["player_name"], pos=pos, team=team, opponent=opp,
                              injury=status, depth_rank=depth_rank, history=hist[-18:], roster_status=roster_row.get("status"),
                              roster_week=roster_row.get("week"), splits=scripts[player_id], markets={})
                pfr = roster_row.get("pfr_id")
                player["snap_share"] = rounded(mean([value for _, value in sorted(snaps[pfr])[-5:]]))
                team_attempts = sum(totals[r["game"], r["team"]]["attempts"] for r in hist)
                player["target_share"] = rounded(sum(r["targets"] for r in hist) / team_attempts) if pos != "QB" and team_attempts else None
                forecasts = {}
                for key in MARKETS[pos]:
                    method = metrics[key]["method"]
                    calc = project(usable, key, offense, defense, totals) if len(usable) >= 3 else None
                    quote = sportsbook.get(game_id, {}).get((player_key(player["name"]), key))
                    forecasts[key] = dict(offer=quote, projection=rounded(calc[method]) if calc else None,
                                          baseline=rounded(calc["season"]) if calc else None, method=method,
                                          history=summarize(hist, key, opp))
                player["markets"] = forecasts
                item["players"].append(player)
        item["players"].sort(key=lambda p: (p["team"] != names[0], list(MARKETS).index(p["pos"]), p["depth_rank"], p["name"]))
        board.append(item)
        captured = now()
        receipt_path = ARCHIVE / (game_id + ".json")
        required = ("depth", "rosters", "injuries", "scoreboard")
        depth_fresh = all(t["chart"] and captured - timestamp(t["chart"]) < timedelta(days=2) for t in item["teams"].values())
        injury_stamp = metadata["injuries"].get("source_timestamp")
        injuries_recent = injury_stamp and timedelta(0) <= captured - timestamp(injury_stamp) <= timedelta(days=2)
        window = timedelta(hours=24) if os.getenv("CAPTURE_EARLY") == today.isoformat() and game["date"] == today.isoformat() else timedelta(minutes=80)
        edition = "early" if window > timedelta(minutes=80) else "pregame"
        if edition == "early":
            receipt_path = ARCHIVE / (game_id + "-early.json")
        if (receipt_path.exists() or os.getenv("PREVIEW_ONLY") or not depth_fresh or not injuries_recent
                or not all(raw[k] for k in required) or espn_state != "pre"
                or timestamp(event["date"]) != kickoff(game)
                or not timedelta(minutes=3) < kickoff(game) - captured <= window):
            continue
        saved = []
        for p in item["players"]:
            for key, market in p["markets"].items():
                if market["projection"] is None:
                    continue
                driver = DRIVER.get(key)
                offer = market.get("offer")
                line = offer["line"] if offer else None
                direction = None if line is None or market["projection"] == line else (
                    "over" if market["projection"] > line else "under"
                )
                if direction and not offer.get(direction):
                    direction = None
                saved.append(dict(id=p["id"], player=p["name"], position=p["pos"], team=p["team"], market=key,
                                  projection=market["projection"], baseline=market["baseline"], method=market["method"],
                                  opportunity=p["markets"][driver]["projection"] if driver else None,
                                  recent_values=[entry[key] for entry in p['history'][-10:]],
                                  line=line, offer=offer, direction=direction, probability=None))
        if saved:
            dump(receipt_path, dict(game=game_id, date=game["date"], kickoff=game["kickoff"], capture=captured.isoformat(), edition=edition,
                                     matchup=f'{names[0]} at {names[1]}', rows=saved, version=VERSION, sources=metadata), immutable=True)
    receipts = [json.loads(path.read_text()) for path in sorted(ARCHIVE.glob("*.json"))]
    receipt_history = {}
    for receipt in receipts:
        for row in receipt["rows"]:
            if "recent_values" not in row:
                key = row["market"]
                receipt_history[f'{receipt["game"]}:{row["id"]}:{key}'] = [
                    game[key] for game in history[row["id"]] if game["start"] < receipt["kickoff"]
                ][-10:]
    results, tracker = grade(receipts, stats)
    dump(DATA / "board.json", dict(generated=now().isoformat(), sources=metadata, games=board, metrics=metrics,
                                   holdout_week=holdout_week, receipts=receipts, receipt_history=receipt_history, results=results, tracker=tracker,
                                   latest_stat_date=max((r["date"] for r in stats), default=None),
                                   kambi=f"{BOOK} · {sum(m.get('offer') is not None for g in board for p in g['players'] for m in p['markets'].values())} matched pregame player lines"))
    print(f"{len(stats)} player games, {len(board)} schedule games, {len(receipts)} archived games")


if __name__ == "__main__":
    main()
