"""A small five-over game. Every row contains the score AFTER that delivery."""
import random

TEAMS = ["Hyderabad", "Vizag"]
PLAYERS = [
    "Kiran Isha Ravi Maya Asha Jai Surya Sam Dev Aadi Tara".split(),
    "Nikhil Uma Arjun Neha Rohit Leela Sid Prem Gita Yash Arun".split(),
]
OVERS = 5


def next_ball(last, outcome=None):
    # The game and innings can reset. The event number never resets.
    game = last["game"] if last else 1
    innings = last["innings"] if last else 1
    if not last or last["finished"]:
        if last and innings == 2:
            game += 1
            innings = 1
        elif last:
            innings = 2
        target = last["runs"] + 1 if innings == 2 else None
        runs = wickets = legal = striker = 0
        partner = 1
    else:
        target = last["target"]
        runs, wickets, legal = last["runs"], last["wickets"], last["legal"]
        striker, partner = last["striker"], last["partner"]

    batter = PLAYERS[innings - 1][striker]
    over = legal // 6 + 1
    if outcome is None:
        outcome = random.choice([0, 0, 1, 1, 1, 2, 3, 4, 4, 6, "W", "Wd", "Nb"])
    # W is a bowled wicket. Wides and no-balls give one extra, no bat runs.
    bat_runs = outcome if isinstance(outcome, int) else 0
    extra = int(outcome in ("Wd", "Nb"))
    runs += bat_runs + extra
    if not extra:
        legal += 1
        if outcome == "W":
            wickets += 1
            if wickets < 10:
                striker = wickets + 1
        elif bat_runs % 2:
            striker, partner = partner, striker
        if legal % 6 == 0:
            striker, partner = partner, striker

    finished = legal == OVERS * 6 or wickets == 10 or (target is not None and runs >= target)
    return {
        "type": "ball", "matchId": "demo", "seq": last["seq"] + 1 if last else 1,
        "game": game, "innings": innings, "team": TEAMS[innings - 1],
        "batter": batter, "outcome": str(outcome), "batRuns": bat_runs, "extras": extra,
        "runs": runs, "wickets": wickets, "legal": legal, "over": over,
        "overs": f"{legal // 6}.{legal % 6}", "runRate": round(runs * 6 / legal, 2) if legal else 0,
        "striker": striker, "partner": partner, "target": target, "finished": finished,
    }
