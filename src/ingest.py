"""Step 1 of the pipeline: Cricsheet JSON -> flat "raw" tables (parquet).

Each Cricsheet file is one match, stored as nested JSON (match -> innings -> overs
-> deliveries -> wickets/fielders). This script only *unnests* that structure into
flat tables. It does not clean or rename anything: team, venue, season and player
strings are kept exactly as they appear in the source files. Cleaning happens later
(IDs and flags in build_tables.py, semantic mapping in Power Query).

Output: data/processed/raw/<table>.parquet
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "data" / "processed" / "raw"


def parse_match(path: Path, rows: dict[str, list]) -> None:
    """Append every record of one match file to the row lists in `rows`."""
    doc = json.loads(path.read_text())
    info = doc["info"]
    match_id = int(path.stem)
    outcome = info.get("outcome", {})
    event = info.get("event", {})
    pom = info.get("player_of_match") or [None]

    rows["matches"].append({
        "match_id": match_id,
        "match_date": info["dates"][0],
        "season_label": str(info["season"]),
        "event_name": event.get("name"),
        "match_number": event.get("match_number"),
        "stage": event.get("stage"),
        "venue": info.get("venue"),
        "city": info.get("city"),
        "team1": info["teams"][0],
        "team2": info["teams"][1],
        "toss_winner": info["toss"]["winner"],
        "toss_decision": info["toss"]["decision"],
        "outcome_winner": outcome.get("winner"),
        "outcome_result": outcome.get("result"),        # "tie" / "no result" / None
        "outcome_eliminator": outcome.get("eliminator"),  # super-over winner of a tie
        "win_by_runs": outcome.get("by", {}).get("runs"),
        "win_by_wickets": outcome.get("by", {}).get("wickets"),
        "method": outcome.get("method"),                # "D/L" when rain rules applied
        "overs_scheduled": info.get("overs"),
        "balls_per_over": info.get("balls_per_over"),
        "player_of_match": pom[0],
        "data_version": doc["meta"].get("data_version"),
    })

    for name, person_id in info["registry"]["people"].items():
        rows["registry"].append({"match_id": match_id, "name": name, "person_id": person_id})

    for team, players in info.get("players", {}).items():
        for name in players:
            rows["appearances"].append({"match_id": match_id, "team": team, "player": name})

    for role, names in info.get("officials", {}).items():
        for name in names:
            rows["officials"].append({"match_id": match_id, "role": role, "official": name})

    for innings_no, inn in enumerate(doc.get("innings", []), start=1):
        target = inn.get("target", {})
        mandatory_pp = [p for p in inn.get("powerplays", []) if p.get("type") == "mandatory"]
        rows["innings"].append({
            "match_id": match_id,
            "innings_no": innings_no,
            "team": inn["team"],
            "is_super_over": bool(inn.get("super_over", False)),
            "target_runs": target.get("runs"),
            "target_overs": target.get("overs"),
            "powerplay_from": mandatory_pp[0]["from"] if mandatory_pp else None,
            "powerplay_to": mandatory_pp[0]["to"] if mandatory_pp else None,
            "has_miscounted_overs": "miscounted_overs" in inn,
            "absent_hurt": ", ".join(inn.get("absent_hurt", [])) or None,
        })

        for over in inn.get("overs", []):
            over_no = over["over"]
            for ball_seq, d in enumerate(over["deliveries"], start=1):
                key = {"match_id": match_id, "innings_no": innings_no,
                       "over_no": over_no, "ball_seq": ball_seq}
                runs, extras = d["runs"], d.get("extras", {})
                rows["deliveries"].append({
                    **key,
                    "batter": d["batter"],
                    "bowler": d["bowler"],
                    "non_striker": d["non_striker"],
                    "runs_batter": runs["batter"],
                    "runs_extras": runs["extras"],
                    "runs_total": runs["total"],
                    "non_boundary": bool(runs.get("non_boundary", False)),
                    "extras_wides": extras.get("wides", 0),
                    "extras_noballs": extras.get("noballs", 0),
                    "extras_byes": extras.get("byes", 0),
                    "extras_legbyes": extras.get("legbyes", 0),
                    "extras_penalty": extras.get("penalty", 0),
                })

                for wicket_seq, w in enumerate(d.get("wickets", []), start=1):
                    rows["wickets"].append({**key, "wicket_seq": wicket_seq,
                                            "player_out": w["player_out"], "kind": w["kind"],
                                            "fielder_count": len(w.get("fielders", []))})
                    for f in w.get("fielders", []):
                        rows["fielders"].append({**key, "wicket_seq": wicket_seq,
                                                 "fielder": f.get("name"),
                                                 "is_substitute": bool(f.get("substitute", False))})

                for scope, items in d.get("replacements", {}).items():   # "match" or "role"
                    for r in items:
                        rows["replacements"].append({**key, "scope": scope,
                                                     "team": r.get("team"), "player_in": r.get("in"),
                                                     "player_out": r.get("out"), "reason": r.get("reason"),
                                                     "role": r.get("role")})

                if "review" in d:
                    r = d["review"]
                    rows["reviews"].append({**key, "by_team": r.get("by"), "umpire": r.get("umpire"),
                                            "batter": r.get("batter"), "decision": r.get("decision"),
                                            "umpires_call": bool(r.get("umpires_call", False)),
                                            "review_type": r.get("type")})


def main() -> None:
    files = sorted(RAW_DIR.glob("*.json"))
    if not files:
        raise SystemExit(f"No JSON files in {RAW_DIR}. Download from cricsheet.org first.")

    tables = ["matches", "registry", "appearances", "officials", "innings", "deliveries",
              "wickets", "fielders", "replacements", "reviews"]
    rows: dict[str, list] = {t: [] for t in tables}
    for path in files:
        parse_match(path, rows)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name in tables:
        df = pd.DataFrame(rows[name])
        df.to_parquet(OUT_DIR / f"{name}.parquet", index=False)
        print(f"{name:13s} {len(df):>8,d} rows")
    print(f"Parsed {len(files)} match files.")


if __name__ == "__main__":
    main()
