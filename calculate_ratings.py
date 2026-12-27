import csv
import math
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
# import shutil

MATCHES_CSV = "matches.csv"
BATTING_CSV = "batting.csv"
BOWLING_CSV = "bowling.csv"

OUT_BATTING = "rankings_batting.csv"
OUT_BOWLING = "rankings_bowling.csv"
OUT_ALLROUNDER = "rankings_allrounder.csv"

# --- Tuning Parameters ---
HALF_LIFE_DAYS = 180.0      # Match weight halves every 6 months
MIN_BAT_INNINGS = 7         # Minimum innings for Batting leaderboard
MIN_BOWL_INNINGS = 7        # Minimum spells for Bowling leaderboard
MIN_OVERS_PER_SPELL = 1.0   # Ignore tiny part-time spells (< 1 over)

# Bayesian Shrinkage (prevents small-sample hot streaks from dominating)
PRIOR_RATING = 500.0        # Baseline league-average anchor
PRIOR_WEIGHT = 3.0          # Equivalent to 3 average matches added to denominator

# Inactivity Decay (drops ratings for players who stop playing)
INACTIVITY_GRACE_DAYS = 60  # No penalty if played within the last 60 days
MONTHLY_DECAY_RATE = 0.02   # Lose 2% per month inactive after grace period
MIN_ACTIVITY_MULT = 0.60    # Max 40% inactivity drop

# def snapshot_previous_rankings():
#    """Copies current ranking CSVs to prev_* snapshots before overwriting them."""
#    for filename in [
#        "rankings_batting.csv",
#        "rankings_bowling.csv",
#        "rankings_allrounder.csv",
#    ]:
#        src = Path(filename)
#        if src.exists():
#            shutil.copy2(src, Path(f"prev_{filename}"))

def get_tier(rating: float, category: str = "single") -> str:
    """Assigns auction tier calibrated to the league's T20 rating spread."""
    if category == "allrounder":
        if rating >= 280.0:
            return "Marquee"
        if rating >= 235.0:
            return "Tier 1"
        if rating >= 190.0:
            return "Tier 2"
        return "Tier 3"

    # Batting & Bowling
    if rating >= 600.0:
        return "Marquee"
    if rating >= 520.0:
        return "Tier 1"
    if rating >= 450.0:
        return "Tier 2"
    return "Tier 3"


def parse_date(date_str: str):
    """Parses common date formats extracted from CricHeroes."""
    if not date_str:
        return None
    s = date_str.strip()
    for fmt in (
        "%d %b %Y", "%d %B %Y",
        "%d-%m-%Y", "%d/%m/%Y",
        "%d-%m-%y", "%d/%m/%y",
        "%Y-%m-%d", "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def overs_to_decimal(overs: float) -> float:
    """Converts cricket overs (e.g. 1.3 -> 1.5 decimal overs)."""
    full = int(overs)
    balls = int(round((overs - full) * 10))
    return full + (balls / 6.0)


def clean_display_name(name: str) -> str:
    """Strips (C), (WK), etc. strictly for cleaner leaderboard display."""
    cleaned = re.sub(
        r"\s*\(\s*(?:c|wk|vc|cap|sub|impact)(?:\s*(?:&|and|/|,)\s*(?:c|wk|vc|cap|sub|impact))*\s*\)\s*",
        " ",
        name or "",
        flags=re.IGNORECASE,
    )
    return re.sub(r"\s+", " ", cleaned).strip()


def load_csv(path: str) -> list[dict]:
    if not Path(path).exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def did_player_win(team_name: str, result_text: str) -> bool:
    if not team_name or not result_text:
        return False
    res_low = result_text.lower()
    team_low = team_name.lower()
    if " won by " in res_low:
        winner = res_low.split(" won by ")[0].strip()
        return team_low in winner or winner in team_low
    return False


def get_activity_mult(last_dt, ref_date: datetime) -> float:
    """Applies a gentle monthly decay after INACTIVITY_GRACE_DAYS."""
    if not last_dt:
        return 0.85
    days_since = max(0, (ref_date - last_dt).days)
    months_inactive = max(0.0, (days_since - INACTIVITY_GRACE_DAYS) / 30.0)
    return max(MIN_ACTIVITY_MULT, 1.0 - (MONTHLY_DECAY_RATE * months_inactive))


def main():
    # Store a copy of previous rankings
    # snapshot_previous_rankings() -- moved to refresh_all.py

    matches_rows = load_csv(MATCHES_CSV)
    batting_rows = load_csv(BATTING_CSV)
    bowling_rows = load_csv(BOWLING_CSV)

    # 1. Index match metadata and find reference (latest) date
    matches = {}
    parsed_dates = []
    match_totals = []

    for r in matches_rows:
        mid = r["Match_ID"].strip()
        dt = parse_date(r.get("Match_Date", ""))
        if dt:
            parsed_dates.append(dt)

        tot_runs = float(r.get("Total_Batting_Runs_Recorded") or 0)
        if tot_runs > 0:
            match_totals.append(tot_runs)

        matches[mid] = {
            "date": dt,
            "result": r.get("Result", ""),
            "total_runs": tot_runs,
        }

    ref_date = max(parsed_dates) if parsed_dates else datetime.now()
    league_par_total = (
        sum(match_totals) / len(match_totals) if match_totals else 160.0
    )

    # Calculate time-decay weight for each match
    for mid, m in matches.items():
        if m["date"]:
            age_days = max(0, (ref_date - m["date"]).days)
            m["weight"] = math.pow(0.5, age_days / HALF_LIFE_DAYS)
        else:
            m["weight"] = 0.5

    # Compute per-match batting SR & bowling economy baselines
    match_bat_runs = defaultdict(float)
    match_bat_balls = defaultdict(float)
    for r in batting_rows:
        mid = r["Match_ID"].strip()
        match_bat_runs[mid] += float(r.get("Runs") or 0)
        match_bat_balls[mid] += float(r.get("Balls_Faced") or 0)

    match_bowl_runs = defaultdict(float)
    match_bowl_overs = defaultdict(float)
    for r in bowling_rows:
        mid = r["Match_ID"].strip()
        match_bowl_runs[mid] += float(r.get("Runs_Conceded") or 0)
        match_bowl_overs[mid] += overs_to_decimal(
            float(r.get("Overs_Bowled") or 0)
        )

    id_names = defaultdict(Counter)
    last_played_bat = {}
    last_played_bowl = {}

    # 2. Score Batting Performances
    bat_weighted_sum = defaultdict(float)
    bat_weight_total = defaultdict(float)
    bat_stats = defaultdict(
        lambda: {"innings": 0, "runs": 0, "balls": 0, "not_outs": 0}
    )

    for r in batting_rows:
        pid = (r.get("Player_ID") or "").strip()
        if not pid:
            continue

        mid = r["Match_ID"].strip()
        m = matches.get(mid)
        if not m:
            continue

        if m["date"] and (
            pid not in last_played_bat or m["date"] > last_played_bat[pid]
        ):
            last_played_bat[pid] = m["date"]

        name = clean_display_name(r.get("Player_Name", ""))
        if name:
            id_names[pid][name] += 1

        runs = int(float(r.get("Runs") or 0))
        balls = int(float(r.get("Balls_Faced") or 0))
        sr = float(r.get("SR") or 0)
        is_not_out = r.get("Is_Not_Out", "").strip().upper() == "Y"
        won = did_player_win(r.get("Team_Name", ""), m["result"])

        match_tot = m["total_runs"] if m["total_runs"] > 0 else league_par_total
        pitch_mult = max(0.7, min(1.5, league_par_total / match_tot))

        m_sr = (
            (match_bat_runs[mid] / match_bat_balls[mid] * 100.0)
            if match_bat_balls[mid] > 0
            else 120.0
        )

        # Batting Performance Score (0 - 1000 scale, tuned for T20)
        base_score = 200.0 + (runs * 22.0 * pitch_mult)
        sr_bonus = (sr - m_sr) * 1.5 if balls >= 5 else 0.0
        score = base_score + sr_bonus

        if is_not_out:
            score *= 1.10
        if won:
            score *= 1.10

        score = max(0.0, min(1000.0, score))

        w = m["weight"]
        bat_weighted_sum[pid] += score * w
        bat_weight_total[pid] += w

        s = bat_stats[pid]
        s["innings"] += 1
        s["runs"] += runs
        s["balls"] += balls
        if is_not_out:
            s["not_outs"] += 1

    # 3. Score Bowling Performances
    bowl_weighted_sum = defaultdict(float)
    bowl_weight_total = defaultdict(float)
    bowl_stats = defaultdict(
        lambda: {"spells": 0, "overs_dec": 0.0, "runs": 0, "wickets": 0}
    )

    for r in bowling_rows:
        pid = (r.get("Player_ID") or "").strip()
        if not pid:
            continue

        mid = r["Match_ID"].strip()
        m = matches.get(mid)
        if not m:
            continue

        overs_dec = overs_to_decimal(float(r.get("Overs_Bowled") or 0))
        if overs_dec < MIN_OVERS_PER_SPELL:
            continue

        if m["date"] and (
            pid not in last_played_bowl or m["date"] > last_played_bowl[pid]
        ):
            last_played_bowl[pid] = m["date"]

        name = clean_display_name(r.get("Player_Name", ""))
        if name:
            id_names[pid][name] += 1

        runs_c = int(float(r.get("Runs_Conceded") or 0))
        wickets = int(float(r.get("Wickets_Taken") or 0))
        econ = float(r.get("Economy") or 0)
        won = did_player_win(r.get("Team_Name", ""), m["result"])

        m_econ = (
            (match_bowl_runs[mid] / match_bowl_overs[mid])
            if match_bowl_overs[mid] > 0
            else 8.0
        )

        # Bowling Performance Score (0 - 1000 scale, calibrated for T20)
        wicket_pts = wickets * 200.0
        econ_bonus = (m_econ - econ) * 40.0
        score = wicket_pts + econ_bonus + 230.0

        if won:
            score *= 1.10

        score = max(0.0, min(1000.0, score))

        w = m["weight"]
        bowl_weighted_sum[pid] += score * w
        bowl_weight_total[pid] += w

        s = bowl_stats[pid]
        s["spells"] += 1
        s["overs_dec"] += overs_dec
        s["runs"] += runs_c
        s["wickets"] += wickets

    def get_name(pid: str) -> str:
        if id_names[pid]:
            return id_names[pid].most_common(1)[0][0]
        return f"Player_{pid}"

    # 4. Build Final Leaderboards
    bat_board = []
    bat_rating_map = {}
    for pid, w_tot in bat_weight_total.items():
        s = bat_stats[pid]
        if s["innings"] < MIN_BAT_INNINGS or w_tot <= 0:
            continue

        raw_rating = (bat_weighted_sum[pid] + (PRIOR_RATING * PRIOR_WEIGHT)) / (
            w_tot + PRIOR_WEIGHT
        )
        last_dt = last_played_bat.get(pid)
        act_mult = get_activity_mult(last_dt, ref_date)
        rating = round(raw_rating * act_mult, 1)

        bat_rating_map[pid] = rating
        outs = s["innings"] - s["not_outs"]
        avg = round(s["runs"] / outs, 2) if outs > 0 else float(s["runs"])
        sr = round((s["runs"] / s["balls"]) * 100.0, 2) if s["balls"] > 0 else 0.0

        bat_board.append({
            "Player_ID": pid,
            "Player_Name": get_name(pid),
            "Tier": get_tier(rating, "single"),
            "Rating": rating,
            "Innings": s["innings"],
            "Runs": s["runs"],
            "Avg": avg,
            "SR": sr,
            "Last_Played": last_dt.strftime("%Y-%m-%d") if last_dt else "N/A",
            "Activity_Mult": round(act_mult, 2),
        })
    bat_board.sort(key=lambda x: x["Rating"], reverse=True)
    for i, row in enumerate(bat_board, 1):
        row["Rank"] = i

    bowl_board = []
    bowl_rating_map = {}
    for pid, w_tot in bowl_weight_total.items():
        s = bowl_stats[pid]
        if s["spells"] < MIN_BOWL_INNINGS or w_tot <= 0:
            continue

        raw_rating = (bowl_weighted_sum[pid] + (PRIOR_RATING * PRIOR_WEIGHT)) / (
            w_tot + PRIOR_WEIGHT
        )
        last_dt = last_played_bowl.get(pid)
        act_mult = get_activity_mult(last_dt, ref_date)
        rating = round(raw_rating * act_mult, 1)

        bowl_rating_map[pid] = rating
        econ = round(s["runs"] / s["overs_dec"], 2) if s["overs_dec"] > 0 else 0.0

        bowl_board.append({
            "Player_ID": pid,
            "Player_Name": get_name(pid),
            "Tier": get_tier(rating, "single"),
            "Rating": rating,
            "Spells": s["spells"],
            "Wickets": s["wickets"],
            "Runs_Conceded": s["runs"],
            "Economy": econ,
            "Last_Played": last_dt.strftime("%Y-%m-%d") if last_dt else "N/A",
            "Activity_Mult": round(act_mult, 2),
        })
    bowl_board.sort(key=lambda x: x["Rating"], reverse=True)
    for i, row in enumerate(bowl_board, 1):
        row["Rank"] = i

    # Exact ICC All-Rounder Formula: (Batting Rating * Bowling Rating) / 1000
    ar_board = []
    for pid in set(bat_rating_map) & set(bowl_rating_map):
        b_rat = bat_rating_map[pid]
        bw_rat = bowl_rating_map[pid]
        ar_rating = round((b_rat * bw_rat) / 1000.0, 1)
        ar_board.append({
            "Player_ID": pid,
            "Player_Name": get_name(pid),
            "Tier": get_tier(ar_rating, "allrounder"),
            "AllRounder_Rating": ar_rating,
            "Batting_Rating": b_rat,
            "Bowling_Rating": bw_rat,
        })
    ar_board.sort(key=lambda x: x["AllRounder_Rating"], reverse=True)
    for i, row in enumerate(ar_board, 1):
        row["Rank"] = i

    # 5. Export CSVs
    def write_board(path: str, rows: list[dict], fields: list[str]):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    write_board(
        OUT_BATTING,
        bat_board,
        [
            "Rank",
            "Player_ID",
            "Player_Name",
            "Tier",
            "Rating",
            "Innings",
            "Runs",
            "Avg",
            "SR",
            "Last_Played",
            "Activity_Mult",
        ],
    )
    write_board(
        OUT_BOWLING,
        bowl_board,
        [
            "Rank",
            "Player_ID",
            "Player_Name",
            "Tier",
            "Rating",
            "Spells",
            "Wickets",
            "Runs_Conceded",
            "Economy",
            "Last_Played",
            "Activity_Mult",
        ],
    )
    write_board(
        OUT_ALLROUNDER,
        ar_board,
        [
            "Rank",
            "Player_ID",
            "Player_Name",
            "Tier",
            "AllRounder_Rating",
            "Batting_Rating",
            "Bowling_Rating",
        ],
    )

    # Print Top 5 preview in terminal
    print(f"\nReference Date (latest match): {ref_date.strftime('%Y-%m-%d')}")
    print(f"League Par Match Total: {league_par_total:.1f} runs\n")

    print("=== TOP 5 BATTERS ===")
    for r in bat_board[:5]:
        print(
            f"  #{r['Rank']} {r['Player_Name']} [{r['Tier']}] - "
            f"Rating: {r['Rating']} | {r['Runs']} runs ({r['Innings']} inns, SR {r['SR']})"
        )

    print("\n=== TOP 5 BOWLERS ===")
    for r in bowl_board[:5]:
        print(
            f"  #{r['Rank']} {r['Player_Name']} [{r['Tier']}] - "
            f"Rating: {r['Rating']} | {r['Wickets']} wkts ({r['Spells']} spells, Econ {r['Economy']})"
        )

    print("\n=== TOP 5 ALL-ROUNDERS ===")
    for r in ar_board[:5]:
        print(
            f"  #{r['Rank']} {r['Player_Name']} [{r['Tier']}] - "
            f"Rating: {r['AllRounder_Rating']} (Bat: {r['Batting_Rating']}, Bowl: {r['Bowling_Rating']})"
        )

    print(
        f"\nSaved full rankings to {OUT_BATTING}, {OUT_BOWLING}, and {OUT_ALLROUNDER}."
    )


if __name__ == "__main__":
    main()