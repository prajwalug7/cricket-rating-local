import csv
import html
from datetime import datetime
from pathlib import Path

BAT_CSV = "rankings_batting.csv"
BOWL_CSV = "rankings_bowling.csv"
AR_CSV = "rankings_allrounder.csv"
OUT_HTML = "leaderboard.html"
MATCHES_CSV = "matches.csv"

LEAGUE_TITLE = "Engrace Cricket Club"
LEAGUE_TAGLINE = "Unite, Compete, Conquer"
SUBTITLE = "Official T20 Player Rankings"

# Load previous rankings
PREV_BAT_CSV = "prev_rankings_batting.csv"
PREV_BOWL_CSV = "prev_rankings_bowling.csv"
PREV_AR_CSV = "prev_rankings_allrounder.csv"

# --- Display Toggles ---
SHOW_LAST_PLAYED = False  # Set to True to display the Last Played column
SHOW_TIER = False         # Set to True to display auction Tier badges & dropdown filter

try:
    from scrape_cricheroes import ALLOWED_TEAMS
except ImportError:
    ALLOWED_TEAMS = [
    "engrace challengers",
    "engrace knight riders",
    "engrace2 challengers",
    "engrace2 fighters",
    "power rangers engrace 2",
    "legends xi",
    "stormbreakers",
    "mighty mavericks",
    "thunder titans",
    "engracious xi",
    "meteors",
    "dynamos",
    "engrace dynamos",
    "hurricanes",
    "panthers",
    "willow warriors",
    "guns in fire (gif)",
    "curse breakers",
    # add all your club/tournament team names here
    ]

def load_csv(path: str) -> list[dict]:
    if not Path(path).exists():
        print(f"Warning: {path} not found, leaving table empty.")
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def load_prev_stats(path: str, rating_key: str = "Rating") -> dict[str, tuple[int, float]]:
    """Maps Player_ID -> (previous Rank, previous Rating) from the last snapshot CSV."""
    p = Path(path)
    if not p.exists():
        return {}
    stats = {}
    with open(p, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            pid = (r.get("Player_ID") or "").strip()
            if not pid:
                continue
            try:
                rank_val = int(str(r.get("Rank", "")).strip())
            except ValueError:
                rank_val = 0
            try:
                rating_val = float(str(r.get(rating_key, "")).strip())
            except ValueError:
                rating_val = 0.0
            stats[pid] = (rank_val, rating_val)
    return stats


def get_rank_delta_html(
    player_id: str, curr_rank: str, prev_stats: dict[str, tuple[int, float]]
) -> str:
    """Returns an ICC-style movement badge: ▲2 (gained), ▼1 (lost), – (same), or NEW."""
    if not prev_stats:
        return ""
    pid = (player_id or "").strip()
    try:
        curr = int(str(curr_rank).strip())
    except ValueError:
        return ""
    if pid not in prev_stats or prev_stats[pid][0] <= 0:
        return '<span class="delta delta-new" title="New entry">NEW</span>'
    diff = prev_stats[pid][0] - curr
    if diff > 0:
        return f'<span class="delta delta-up" title="Up {diff}">&#9650; {diff}</span>'
    if diff < 0:
        return f'<span class="delta delta-down" title="Down {abs(diff)}">&#9660; {abs(diff)}</span>'
    return '<span class="delta delta-same" title="No change">&ndash;</span>'


def get_rating_delta_html(
    player_id: str, curr_rating_str: str, prev_stats: dict[str, tuple[int, float]]
) -> str:
    """Returns a compact point-change badge (e.g., +14 or -8) for .rating-cell."""
    if not prev_stats:
        return ""
    pid = (player_id or "").strip()
    if pid not in prev_stats:
        return ""
    try:
        curr = float(str(curr_rating_str).strip())
    except (ValueError, TypeError):
        return ""

    diff = curr - prev_stats[pid][1]
    if abs(diff) < 0.05:
        return ""  # Hide when unchanged to keep the bar clean

    # Format as integer if whole number, otherwise 1 decimal place
    formatted = f"{diff:+.0f}" if abs(diff - round(diff)) < 0.05 else f"{diff:+.1f}"
    cls = "r-delta-up" if diff > 0 else "r-delta-down"
    return f'<span class="r-delta {cls}" title="Rating change">{formatted}</span>'

def get_rank_badge(rank: str) -> str:
    r = str(rank).strip()
    if r == "1":
        return '<span class="badge gold">1</span>'
    if r == "2":
        return '<span class="badge silver">2</span>'
    if r == "3":
        return '<span class="badge bronze">3</span>'
    return f'<span class="rank-num">{html.escape(r)}</span>'


def get_tier_badge(tier: str) -> str:
    t = (tier or "Tier 3").strip()
    cls_map = {
        "Marquee": "tier-marquee",
        "Tier 1": "tier-1",
        "Tier 2": "tier-2",
        "Tier 3": "tier-3",
    }
    cls = cls_map.get(t, "tier-3")
    return f'<span class="tier-badge {cls}">{html.escape(t)}</span>'


def get_tier_sort_val(tier: str) -> int:
    order = {"Marquee": 4, "Tier 1": 3, "Tier 2": 2, "Tier 3": 1}
    return order.get((tier or "Tier 3").strip(), 0)


def format_player_link(name: str, player_id: str) -> str:
    """Returns an HTML anchor tag linking to the player's CricHeroes profile."""
    safe_name = html.escape(name)
    pid = (player_id or "").strip()
    if not pid.isdigit():
        return safe_name
    url = f"https://cricheroes.com/player-profile/{pid}/profile/matches"
    return f'<a class="player-link" href="{url}" target="_blank" rel="noopener noreferrer">{safe_name}</a>'


def build_hero_card(
    label: str,
    row: dict | None,
    rating_key: str,
    prev_stats: dict[str, tuple[int, float]] | None = None,
) -> str:
    """Renders a highlight card where clicking anywhere opens the player's CricHeroes profile."""
    if not row:
        return f"""
    <div class="card">
      <div class="card-label">{html.escape(label)}</div>
      <div class="card-name">—</div>
      <div class="card-rating">— pts</div>
    </div>"""

    name = html.escape(row.get("Player_Name", ""))
    raw_rating = str(row.get(rating_key, "0"))
    rating = html.escape(raw_rating)
    pid = (row.get("Player_ID") or "").strip()

    delta_html = (
        get_rating_delta_html(pid, raw_rating, prev_stats)
        if prev_stats
        else ""
    )

    inner = f"""
      <div class="card-label">{html.escape(label)}</div>
      <div class="card-name">{name}</div>
      <div class="card-rating">{rating} pts {delta_html}</div>"""

    if pid.isdigit():
        url = f"https://cricheroes.com/player-profile/{pid}/profile/matches"
        return f'<a class="card card-link" href="{url}" target="_blank" rel="noopener noreferrer">{inner}\n    </a>'

    return f'<div class="card">{inner}\n    </div>'

def build_teams_info_html(match_count: int = 0) -> str:
    if not ALLOWED_TEAMS and match_count == 0:
        return ""

    items = "".join(
        f"<li>{html.escape(t.title())}</li>" for t in ALLOWED_TEAMS
    )
    teams_section = (
        f"""<div class="info-popup-title">Included Teams</div>
        <ul>{items}</ul>"""
        if items
        else ""
    )
    match_label = "match" if match_count == 1 else "matches"
    matches_section = (
        f'<div class="info-popup-footer">{match_count} {match_label} considered</div>'
        if match_count > 0
        else ""
    )

    return f"""
    <span class="info-wrap" tabindex="0" aria-label="Included teams and matches">
      <button type="button" class="info-btn" onclick="toggleTeamsPopup(event)" title="View included teams & match count">i</button>
      <div class="info-popup" id="teamsPopup">
        {teams_section}
        {matches_section}
      </div>
    </span>"""

def count_considered_matches(path: str = MATCHES_CSV) -> int:
    """Counts matches in matches.csv that have recorded batting or bowling rows (excludes walkovers)."""
    if not Path(path).exists():
        return 0
    with open(path, newline="", encoding="utf-8") as f:
        return sum(
            1
            for r in csv.DictReader(f)
            if int(r.get("Batting_Rows") or 0) > 0
            or int(r.get("Bowling_Rows") or 0) > 0
        )

def build_rating_bar(
    value_str: str, max_val: float, rating_delta_html: str = ""
) -> str:
    try:
        val = float(value_str)
    except (ValueError, TypeError):
        val = 0.0
    pct = max(0.0, min(100.0, (val / max_val) * 100.0)) if max_val > 0 else 0.0
    return f"""
        <div class="rating-cell">
            <span class="rating-val">{html.escape(str(value_str))}</span>
            {rating_delta_html}
            <div class="bar-track">
                <div class="bar-fill" style="width: {pct:.1f}%"></div>
            </div>
        </div>
    """


def build_batting_rows(rows: list[dict], max_rating: float, prev_stats: dict[str, tuple[int, float]], ) -> str:
    out = []
    for r in rows:
        name = html.escape(r.get("Player_Name", ""))
        rank = r.get("Rank", "")
        rating = r.get("Rating", "0")
        tier = r.get("Tier", "")
        last_played = r.get("Last_Played", "")
        delta_html = get_rank_delta_html(r.get("Player_ID", ""), rank, prev_stats)
        rating_delta = get_rating_delta_html(r.get("Player_ID", ""), rating, prev_stats)

        tier_td = (
            f'<td data-sort="{get_tier_sort_val(tier)}">{get_tier_badge(tier)}</td>'
            if SHOW_TIER
            else ""
        )
        last_played_td = (
            f'<td class="col-muted" data-sort="{html.escape(last_played)}">{html.escape(last_played)}</td>'
            if SHOW_LAST_PLAYED
            else ""
        )
        out.append(f"""
            <tr data-name="{name.lower()}" data-tier="{html.escape(tier)}">
                <td class="col-rank" data-sort="{html.escape(rank)}">{get_rank_badge(rank)}{delta_html}</td>
                <td class="col-name" data-sort="{name.lower()}">{format_player_link(r.get("Player_Name", ""), r.get("Player_ID", ""))}</td>
                {tier_td}
                <td class="col-rating" data-sort="{html.escape(rating)}">{build_rating_bar(rating, max_rating, rating_delta)}</td>
                <td data-sort="{html.escape(r.get('Innings', '0'))}">{html.escape(r.get("Innings", ""))}</td>
                <td data-sort="{html.escape(r.get('Runs', '0'))}">{html.escape(r.get("Runs", ""))}</td>
                <td data-sort="{html.escape(r.get('Avg', '0'))}">{html.escape(r.get("Avg", ""))}</td>
                <td data-sort="{html.escape(r.get('SR', '0'))}">{html.escape(r.get("SR", ""))}</td>
                {last_played_td}
            </tr>
        """)
    return "\n".join(out)


def build_bowling_rows(rows: list[dict], max_rating: float, prev_stats: dict[str, tuple[int, float]], ) -> str:
    out = []
    for r in rows:
        name = html.escape(r.get("Player_Name", ""))
        rank = r.get("Rank", "")
        rating = r.get("Rating", "0")
        tier = r.get("Tier", "")
        last_played = r.get("Last_Played", "")
        delta_html = get_rank_delta_html(r.get("Player_ID", ""), rank, prev_stats)
        rating_delta = get_rating_delta_html(r.get("Player_ID", ""), rating, prev_stats)

        tier_td = (
            f'<td data-sort="{get_tier_sort_val(tier)}">{get_tier_badge(tier)}</td>'
            if SHOW_TIER
            else ""
        )
        last_played_td = (
            f'<td class="col-muted" data-sort="{html.escape(last_played)}">{html.escape(last_played)}</td>'
            if SHOW_LAST_PLAYED
            else ""
        )
        out.append(f"""
            <tr data-name="{name.lower()}" data-tier="{html.escape(tier)}">
                <td class="col-rank" data-sort="{html.escape(rank)}">{get_rank_badge(rank)}{delta_html}</td>
                <td class="col-name" data-sort="{name.lower()}">{format_player_link(r.get("Player_Name", ""), r.get("Player_ID", ""))}</td>
                {tier_td}
                <td class="col-rating" data-sort="{html.escape(rating)}">{build_rating_bar(rating, max_rating, rating_delta)}</td>
                <td data-sort="{html.escape(r.get('Spells', '0'))}">{html.escape(r.get("Spells", ""))}</td>
                <td data-sort="{html.escape(r.get('Wickets', '0'))}">{html.escape(r.get("Wickets", ""))}</td>
                <td data-sort="{html.escape(r.get('Runs_Conceded', '0'))}">{html.escape(r.get("Runs_Conceded", ""))}</td>
                <td data-sort="{html.escape(r.get('Economy', '0'))}">{html.escape(r.get("Economy", ""))}</td>
                {last_played_td}
            </tr>
        """)
    return "\n".join(out)


def build_ar_rows(rows: list[dict], max_rating: float, prev_stats: dict[str, tuple[int, float]], ) -> str:
    out = []
    for r in rows:
        name = html.escape(r.get("Player_Name", ""))
        rank = r.get("Rank", "")
        ar_rating = r.get("AllRounder_Rating", "0")
        tier = r.get("Tier", "")
        delta_html = get_rank_delta_html(r.get("Player_ID", ""), rank, prev_stats)
        rating_delta = get_rating_delta_html(r.get("Player_ID", ""), ar_rating, prev_stats)

        tier_td = (
            f'<td data-sort="{get_tier_sort_val(tier)}">{get_tier_badge(tier)}</td>'
            if SHOW_TIER
            else ""
        )
        out.append(f"""
            <tr data-name="{name.lower()}" data-tier="{html.escape(tier)}">
                <td class="col-rank" data-sort="{html.escape(rank)}">{get_rank_badge(rank)}{delta_html}</td>
                <td class="col-name" data-sort="{name.lower()}">{format_player_link(r.get("Player_Name", ""), r.get("Player_ID", ""))}</td>
                {tier_td}
                <td class="col-rating" data-sort="{html.escape(ar_rating)}">{build_rating_bar(ar_rating, max_rating, rating_delta)}</td>
                <td data-sort="{html.escape(r.get('Batting_Rating', '0'))}">{html.escape(r.get("Batting_Rating", ""))}</td>
                <td data-sort="{html.escape(r.get('Bowling_Rating', '0'))}">{html.escape(r.get("Bowling_Rating", ""))}</td>
            </tr>
        """)
    return "\n".join(out)


def main():
    #Load Previous Stats before starting the current
    prev_bat = load_prev_stats(PREV_BAT_CSV, "Rating")
    prev_bowl = load_prev_stats(PREV_BOWL_CSV, "Rating")
    prev_ar = load_prev_stats(PREV_AR_CSV, "AllRounder_Rating")

    match_count = count_considered_matches(MATCHES_CSV)
    bat_rows = load_csv(BAT_CSV)
    bowl_rows = load_csv(BOWL_CSV)
    ar_rows = load_csv(AR_CSV)

    bat_max = max((float(r.get("Rating") or 0) for r in bat_rows), default=700.0)
    bowl_max = max((float(r.get("Rating") or 0) for r in bowl_rows), default=700.0)
    ar_max = max(
        (float(r.get("AllRounder_Rating") or 0) for r in ar_rows), default=400.0
    )

    top_bat = bat_rows[0] if bat_rows else None
    top_bowl = bowl_rows[0] if bowl_rows else None
    top_ar = ar_rows[0] if ar_rows else None

    tier_th = (
        '<th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Tier</th>'
        if SHOW_TIER
        else ""
    )
    last_played_th = (
        '<th class="sortable" data-type="str" data-default="desc" onclick="sortTable(this)">Last Played</th>'
        if SHOW_LAST_PLAYED
        else ""
    )
    tier_filter_html = (
        """<select id="tierFilter" class="tier-select" onchange="filterPlayers()">
      <option value="">All Tiers</option>
      <option value="Marquee">Marquee</option>
      <option value="Tier 1">Tier 1</option>
      <option value="Tier 2">Tier 2</option>
      <option value="Tier 3">Tier 3</option>
    </select>"""
        if SHOW_TIER
        else ""
    )

    updated_str = datetime.now().strftime("%d %b %Y")

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(LEAGUE_TITLE)} — {html.escape(SUBTITLE)}</title>
<style>
  :root {{
    --bg: #0f172a;
    --surface: #1e293b;
    --surface-hover: #273449;
    --border: #334155;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --gold: #facc15;
    --silver: #cbd5e1;
    --bronze: #fb923c;
  }}

  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
    padding: 24px 16px 48px;
  }}
  .container {{
    max-width: 980px;
    margin: 0 auto;
  }}
  header {{
    text-align: center;
    margin-bottom: 28px;
  }}
  .title {{
    font-size: 2rem;
    font-weight: 800;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: #ffffff;
  }}
  .tagline {{
    font-size: 0.9rem;
    color: var(--accent);
    letter-spacing: 0.12em;
    text-transform: uppercase;
    margin-top: 4px;
    font-weight: 600;
  }}
  .meta {{
    font-size: 0.85rem;
    color: var(--muted);
    margin-top: 6px;
  }}
  .info-wrap {{
    position: relative;
    display: inline-block;
    margin-left: 6px;
    vertical-align: middle;
  }}
  .info-btn {{
    width: 18px;
    height: 18px;
    border-radius: 50%;
    border: 1px solid var(--muted);
    background: transparent;
    color: var(--muted);
    font-size: 0.72rem;
    font-weight: 700;
    font-style: italic;
    font-family: Georgia, serif;
    line-height: 1;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    transition: all 0.15s ease;
  }}
  .info-btn:hover,
  .info-wrap.open .info-btn {{
    border-color: var(--accent);
    color: var(--accent);
  }}
  .info-popup {{
    display: none;
    position: absolute;
    top: 26px;
    left: 50%;
    transform: translateX(-50%);
    min-width: 220px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px;
    text-align: left;
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.45);
    z-index: 50;
  }}
  .info-wrap:hover .info-popup,
  .info-wrap.open .info-popup {{
    display: block;
  }}
  .info-popup-title {{
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--accent);
    font-weight: 700;
    margin-bottom: 6px;
  }}
  .info-popup ul {{
    list-style: none;
    padding: 0;
    margin: 0;
  }}
  .info-popup li {{
    font-size: 0.82rem;
    color: var(--text);
    padding: 3px 0;
    border-bottom: 1px solid rgba(51, 65, 85, 0.5);
  }}
  .info-popup li:last-child {{
    border-bottom: none;
  }}
  .info-popup-footer {{
    margin-top: 8px;
    padding-top: 6px;
    border-top: 1px solid var(--border);
    font-size: 0.78rem;
    color: var(--muted);
    font-weight: 600;
  }}

  /* Hero Cards */
  .highlights {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
    margin-bottom: 24px;
  }}
  .card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px 18px;
  }}
  .card-link {{
    display: block;
    text-decoration: none;
    color: inherit;
    transition: border-color 0.15s ease, transform 0.15s ease, background 0.15s ease;
  }}
  .card-link:hover {{
    border-color: var(--accent);
    background: var(--surface-hover);
    transform: translateY(-2px);
  }}
  .card-label {{
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--muted);
    font-weight: 600;
  }}
  .card-name {{
    font-size: 1.2rem;
    font-weight: 700;
    margin-top: 4px;
    color: #ffffff;
  }}
  .card-rating {{
    display: flex;
    align-items: baseline;
    gap: 8px;
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--accent);
    margin-top: 2px;
  }}

  /* Controls */
  .controls {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    margin-bottom: 14px;
  }}
  .tabs {{
    display: flex;
    gap: 8px;
    background: var(--surface);
    padding: 4px;
    border-radius: 10px;
    border: 1px solid var(--border);
  }}
  .tab-btn {{
    background: transparent;
    color: var(--muted);
    border: none;
    padding: 8px 16px;
    border-radius: 7px;
    cursor: pointer;
    font-size: 0.9rem;
    font-weight: 600;
    transition: all 0.15s ease;
  }}
  .tab-btn.active {{
    background: var(--accent);
    color: #0f172a;
  }}
  .filter-group {{
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }}
  .tier-select {{
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 9px 12px;
    border-radius: 8px;
    font-size: 0.9rem;
    outline: none;
    cursor: pointer;
  }}
  .tier-select:focus {{
    border-color: var(--accent);
  }}
  .toggle-btn {{
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--muted);
    padding: 9px 14px;
    border-radius: 8px;
    font-size: 0.88rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s ease;
    white-space: nowrap;
  }}
  .toggle-btn:hover {{
    color: #ffffff;
    border-color: var(--accent);
  }}
  .toggle-btn.active {{
    background: var(--accent);
    border-color: var(--accent);
    color: #0f172a;
  }}
  .toggle-btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
    background: var(--surface);
    border-color: var(--border);
    color: var(--muted);
  }}
  .reset-btn {{
    background: transparent;
    border: 1px solid var(--border);
    color: var(--muted);
    padding: 9px 12px;
    border-radius: 8px;
    font-size: 0.85rem;
    font-weight: 600;
    cursor: pointer;
    transition: all 0.15s ease;
    white-space: nowrap;
  }}
  .reset-btn:hover {{
    color: #ffffff;
    border-color: #f87171;
  }}
  .search-input {{
    background: var(--surface);
    border: 1px solid var(--border);
    color: var(--text);
    padding: 9px 14px;
    border-radius: 8px;
    font-size: 0.9rem;
    width: 220px;
    max-width: 100%;
    outline: none;
  }}
  .search-input:focus {{
    border-color: var(--accent);
  }}
  .meta-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin: -4px 0 10px 4px;
  }}
  .player-count {{
    font-size: 0.82rem;
    color: var(--muted);
    font-weight: 500;
    margin: 0;
  }}
  .sort-hint {{
    font-size: 0.78rem;
    color: var(--muted);
    opacity: 0.75;
    display: none;
  }}
  @media (max-width: 768px) {{
    .sort-hint {{
      display: block;
    }}
    body {{
      padding: 12px 10px 32px;
    }}

    /* Compact Header */
    header {{
      margin-bottom: 14px;
    }}
    .title {{
      font-size: 1.35rem;
      letter-spacing: 0.03em;
    }}
    .tagline {{
      font-size: 0.72rem;
      letter-spacing: 0.1em;
      margin-top: 2px;
    }}
    .meta {{
      font-size: 0.75rem;
      margin-top: 3px;
    }}

    /* Compact Controls & Tabs */
    .controls {{
      gap: 8px;
      margin-bottom: 10px;
    }}
    .tabs {{
      width: 100%;
      padding: 3px;
      gap: 4px;
    }}
    .tab-btn {{
      flex: 1;
      padding: 6px 8px;
      font-size: 0.8rem;
      text-align: center;
    }}
    .filter-group {{
      width: 100%;
      gap: 6px;
    }}
    .search-input {{
      flex: 1;
      width: auto;
      min-width: 110px;
      padding: 7px 10px;
      font-size: 0.82rem;
    }}
    .toggle-btn,
    .reset-btn,
    .tier-select {{
      padding: 7px 10px;
      font-size: 0.78rem;
    }}
    .meta-bar {{
      margin: 0 0 6px 2px;
    }}
    .player-count,
    .sort-hint {{
      font-size: 0.72rem;
    }}
    .highlights {{
      grid-template-columns: 1fr;
      gap: 8px;
      margin-bottom: 16px;
    }}
    .card {{
      padding: 10px 14px;
      border-radius: 10px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }}
    .card-label {{
      font-size: 0.65rem;
      white-space: nowrap;
    }}
    .card-name {{
      font-size: 0.95rem;
      margin-top: 0;
      flex: 1;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }}
    .card-rating {{
      font-size: 0.88rem;
      margin-top: 0;
      white-space: nowrap;
    }}

    /* Sticky Rank + Player columns on horizontal scroll */
    table th.col-rank,
    table td.col-rank {{
      position: sticky;
      left: 0;
      z-index: 2;
      width: 68px;
      min-width: 68px;
      max-width: 68px;
      padding-left: 8px;
      padding-right: 6px;
      background: var(--surface);
    }}
    table th.col-name,
    table td.col-name {{
      position: sticky;
      left: 68px;
      z-index: 2;
      min-width: 120px;
      max-width: 150px;
      padding-left: 8px;
      padding-right: 10px;
      background: var(--surface);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      box-shadow: 2px 0 6px -2px rgba(0, 0, 0, 0.45);
    }}
    /* Keep table header background opaque above sticky body cells */
    table thead th.col-rank,
    table thead th.col-name {{
      z-index: 3;
      background: #172133;
    }}
    /* Match hover highlight on sticky cells */
    table tbody tr:hover td.col-rank,
    table tbody tr:hover td.col-name {{
      background: var(--surface-hover);
    }}
    /* Ensure empty-state row stays un-pinned and readable */
    table tbody tr.empty-row td {{
      position: static;
      box-shadow: none;
    }}
  }}

  /* Table */
  .table-wrap {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow-x: auto;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    min-width: 580px;
  }}
  thead th {{
    text-align: left;
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--muted);
    padding: 12px 14px;
    border-bottom: 1px solid var(--border);
    background: rgba(15, 23, 42, 0.45);
    user-select: none;
    white-space: nowrap;
  }}
  thead th.sortable {{
    cursor: pointer;
    transition: color 0.15s ease;
  }}
  thead th.sortable:hover {{
    color: #ffffff;
  }}
  thead th.sortable::after {{
    content: " ↕";
    font-size: 0.68rem;
    opacity: 0.35;
  }}
  thead th.sort-asc {{
    color: var(--accent);
  }}
  thead th.sort-asc::after {{
    content: " ▲";
    opacity: 1;
  }}
  thead th.sort-desc {{
    color: var(--accent);
  }}
  thead th.sort-desc::after {{
    content: " ▼";
    opacity: 1;
  }}

  tbody td {{
    padding: 12px 14px;
    border-bottom: 1px solid var(--border);
    font-size: 0.92rem;
  }}
  tbody tr:last-child td {{ border-bottom: none; }}
  tbody tr:hover {{ background: var(--surface-hover); }}

  .empty-row td {{
    text-align: center;
    color: var(--muted);
    padding: 28px 14px;
    font-size: 0.92rem;
    font-style: italic;
  }}
  .empty-row:hover {{
    background: transparent !important;
  }}

  <!-- .col-rank {{ width: 56px; text-align: center; }} -->
  .col-rank {{ width: 84px; text-align: center; }}
  .rank-cell {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    white-space: nowrap;
  }}
  .delta {{
    font-size: 0.7rem;
    font-weight: 700;
    line-height: 1;
    min-width: 26px;
    text-align: left;
  }}
  .delta-up {{ color: #4ade80; }}
  .delta-down {{ color: #f87171; }}
  .delta-same {{ color: var(--muted); opacity: 0.65; }}
  .delta-new {{
    font-size: 0.62rem;
    padding: 2px 5px;
    border-radius: 4px;
    background: rgba(56, 189, 248, 0.16);
    color: var(--accent);
    letter-spacing: 0.03em;
  }}
  .col-name {{ font-weight: 600; color: #ffffff; }}
  .col-muted {{ color: var(--muted); font-size: 0.84rem; }}

  .player-link {{
    color: #ffffff;
    text-decoration: none;
    transition: color 0.15s ease;
  }}
  .player-link:hover {{
    color: var(--accent);
    text-decoration: underline;
  }}

  .badge {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 26px;
    height: 26px;
    border-radius: 50%;
    font-weight: 800;
    font-size: 0.82rem;
    color: #0f172a;
  }}
  .badge.gold {{ background: var(--gold); }}
  .badge.silver {{ background: var(--silver); }}
  .badge.bronze {{ background: var(--bronze); }}
  .rank-num {{ color: var(--muted); font-weight: 600; }}

  .tier-badge {{
    display: inline-block;
    padding: 3px 9px;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    white-space: nowrap;
  }}
  .tier-marquee {{
    background: rgba(250, 204, 21, 0.16);
    color: #facc15;
    border: 1px solid rgba(250, 204, 21, 0.45);
  }}
  .tier-1 {{
    background: rgba(56, 189, 248, 0.16);
    color: #38bdf8;
    border: 1px solid rgba(56, 189, 248, 0.45);
  }}
  .tier-2 {{
    background: rgba(168, 85, 247, 0.16);
    color: #c084fc;
    border: 1px solid rgba(168, 85, 247, 0.45);
  }}
  .tier-3 {{
    background: rgba(148, 163, 184, 0.14);
    color: #94a3b8;
    border: 1px solid rgba(148, 163, 184, 0.35);
  }}

  .rating-cell {{
    display: flex;
    align-items: center;
    gap: 8px;
    min-width: 170px;
  }}
  .r-delta {{
    font-size: 0.72rem;
    font-weight: 700;
    min-width: 30px;
    text-align: left;
    white-space: nowrap;
  }}
  .r-delta-up {{ color: #4ade80; }}
  .r-delta-down {{ color: #f87171; }}
  .rating-val {{
    font-weight: 700;
    color: var(--accent);
    width: 48px;
  }}
  .bar-track {{
    flex: 1;
    height: 7px;
    background: var(--bg);
    border-radius: 99px;
    overflow: hidden;
  }}
  .bar-fill {{
    height: 100%;
    background: linear-gradient(90deg, #0284c7, #38bdf8);
    border-radius: 99px;
  }}

  .panel {{ display: none; }}
  .panel.active {{ display: block; }}

  footer {{
    text-align: center;
    color: var(--muted);
    font-size: 0.78rem;
    margin-top: 28px;
  }}
</style>
</head>
<body>
<div class="container">
  <header>
    <div class="title">{html.escape(LEAGUE_TITLE)}</div>
    <div class="tagline">{html.escape(LEAGUE_TAGLINE)}</div>
    <!-- <div class="meta">{html.escape(SUBTITLE)} &bull; Updated {updated_str}</div> -->
    <div class="meta">
      {html.escape(SUBTITLE)} &bull; Updated {updated_str}
      {build_teams_info_html(match_count)}
    </div>
  </header>

  <section class="highlights">
    {build_hero_card("#1 Batter", top_bat, "Rating", prev_bat)}
    {build_hero_card("#1 Bowler", top_bowl, "Rating", prev_bowl)}
    {build_hero_card("#1 All-Rounder", top_ar, "AllRounder_Rating", prev_ar)}
  </section>

  <div class="controls">
    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('batting', this)">Batting</button>
      <button class="tab-btn" onclick="switchTab('bowling', this)">Bowling</button>
      <button class="tab-btn" onclick="switchTab('allrounder', this)">All-Rounders</button>
    </div>
    <div class="filter-group">
      {tier_filter_html}
      <button type="button" id="top10Toggle" class="toggle-btn active" onclick="toggleTop10()">Showing Top 10</button>
      <input type="text" id="searchBox" class="search-input" placeholder="Search player..." oninput="filterPlayers()" />
      <button type="button" id="resetBtn" class="reset-btn" onclick="resetFilters()" style="display:none;">Reset</button>
    </div>
  </div>
  <div class="meta-bar">
    <div id="playerCount" class="player-count"></div>
    <div class="sort-hint">Tap any column header to sort</div>
  </div>

  <div id="panel-batting" class="panel active table-wrap">
    <table>
      <thead>
        <tr>
          <th class="col-rank sortable" data-type="num" data-default="asc" onclick="sortTable(this)">#</th>
          <th class="sortable" data-type="str" data-default="asc" onclick="sortTable(this)">Player</th>
          {tier_th}
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Rating</th>
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Inns</th>
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Runs</th>
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Avg</th>
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">SR</th>
          {last_played_th}
        </tr>
      </thead>
      <tbody>
        {build_batting_rows(bat_rows, bat_max, prev_bat)}
      </tbody>
    </table>
  </div>

  <div id="panel-bowling" class="panel table-wrap">
    <table>
      <thead>
        <tr>
          <th class="col-rank sortable" data-type="num" data-default="asc" onclick="sortTable(this)">#</th>
          <th class="sortable" data-type="str" data-default="asc" onclick="sortTable(this)">Player</th>
          {tier_th}
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Rating</th>
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Spells</th>
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Wkts</th>
          <th class="sortable" data-type="num" data-default="asc" onclick="sortTable(this)">Runs</th>
          <th class="sortable" data-type="num" data-default="asc" onclick="sortTable(this)">Econ</th>
          {last_played_th}
        </tr>
      </thead>
      <tbody>
        {build_bowling_rows(bowl_rows, bowl_max, prev_bowl)}
      </tbody>
    </table>
  </div>

  <div id="panel-allrounder" class="panel table-wrap">
    <table>
      <thead>
        <tr>
          <th class="col-rank sortable" data-type="num" data-default="asc" onclick="sortTable(this)">#</th>
          <th class="sortable" data-type="str" data-default="asc" onclick="sortTable(this)">Player</th>
          {tier_th}
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">All-Rounder Rating</th>
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Batting Rating</th>
          <th class="sortable" data-type="num" data-default="desc" onclick="sortTable(this)">Bowling Rating</th>
        </tr>
      </thead>
      <tbody>
        {build_ar_rows(ar_rows, ar_max, prev_ar)}
      </tbody>
    </table>
  </div>

  <footer>
    Ratings calculated with 180-day time decay, Bayesian sample-size smoothing, and inactivity adjustment.
  </footer>
</div>

<script>
  let showTop10Only = true;

  function switchTab(tabName, btn) {{
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById('panel-' + tabName).classList.add('active');
    filterPlayers();
  }}

  function toggleTop10() {{
    showTop10Only = !showTop10Only;
    const btn = document.getElementById('top10Toggle');
    if (btn) {{
      btn.classList.toggle('active', showTop10Only);
      btn.textContent = showTop10Only ? 'Showing Top 10' : 'Show Top 10';
    }}
    filterPlayers();
  }}

  function filterPlayers() {{
    const q = document.getElementById('searchBox').value.trim().toLowerCase();
    const tierEl = document.getElementById('tierFilter');
    const selectedTier = tierEl ? tierEl.value : '';

    // Temporarily bypass the Top 10 cap while actively searching by name
    const applyTop10 = showTop10Only && !q;

    const top10Btn = document.getElementById('top10Toggle');
    if (top10Btn) {{
      if (q) {{
        top10Btn.disabled = true;
        top10Btn.classList.remove('active');
        top10Btn.textContent = 'Searching All';
      }} else {{
        top10Btn.disabled = false;
        top10Btn.classList.toggle('active', showTop10Only);
        top10Btn.textContent = showTop10Only ? 'Showing Top 10' : 'Show Top 10';
      }}
    }}

    document.querySelectorAll('.panel').forEach(panel => {{
      const tbody = panel.querySelector('tbody');
      const rows = Array.from(tbody.querySelectorAll('tr:not(.empty-row)'));
      let visibleCount = 0;

      rows.forEach((row, idx) => {{
        const name = row.getAttribute('data-name') || '';
        const tier = row.getAttribute('data-tier') || '';
        const matchesName = name.includes(q);
        const matchesTier = !selectedTier || tier === selectedTier;
        const inTop10 = !applyTop10 || idx < 10;

        const isVisible = matchesName && matchesTier && inTop10;
        row.style.display = isVisible ? '' : 'none';
        if (isVisible) visibleCount++;
      }});

      // Show or hide the "No matching players found" row
      let emptyRow = tbody.querySelector('tr.empty-row');
      if (visibleCount === 0) {{
        if (!emptyRow) {{
          const colCount = panel.querySelectorAll('thead th').length;
          emptyRow = document.createElement('tr');
          emptyRow.className = 'empty-row';
          emptyRow.innerHTML = `<td colspan="${{colCount}}">No matching players found</td>`;
          tbody.appendChild(emptyRow);
        }}
        emptyRow.style.display = '';
      }} else if (emptyRow) {{
        emptyRow.style.display = 'none';
      }}
    }});

    const resetBtn = document.getElementById('resetBtn');
    if (resetBtn) {{
      const hasActiveFilter = Boolean(q || selectedTier || !showTop10Only);
      resetBtn.style.display = hasActiveFilter ? '' : 'none';
    }}

    updatePlayerCount(q, selectedTier);
  }}

  function resetFilters() {{
    document.getElementById('searchBox').value = '';
    const tierEl = document.getElementById('tierFilter');
    if (tierEl) tierEl.value = '';

    showTop10Only = true;
    const btn = document.getElementById('top10Toggle');
    if (btn) {{
      btn.classList.add('active');
      btn.textContent = 'Showing Top 10';
    }}

    filterPlayers();
  }}

  function updatePlayerCount(q, selectedTier) {{
    const activePanel = document.querySelector('.panel.active');
    const countEl = document.getElementById('playerCount');
    if (!activePanel || !countEl) return;

    const rows = Array.from(activePanel.querySelectorAll('tbody tr:not(.empty-row)'));
    const total = rows.length;
    const visible = rows.filter(r => r.style.display !== 'none').length;
    const label = visible === 1 ? 'player' : 'players';

    if (q || selectedTier || showTop10Only) {{
      countEl.textContent = `Showing ${{visible}} of ${{total}} ${{label}}`;
    }} else {{
      countEl.textContent = `Showing ${{total}} ${{label}}`;
    }}
  }}

  function sortTable(th) {{
    const table = th.closest('table');
    const tbody = table.querySelector('tbody');
    const headerRow = th.parentElement;
    const colIndex = Array.from(headerRow.children).indexOf(th);
    const type = th.getAttribute('data-type') || 'str';
    const defaultDir = th.getAttribute('data-default') || 'desc';

    let dir = defaultDir;
    if (th.classList.contains('sort-asc')) {{
      dir = 'desc';
    }} else if (th.classList.contains('sort-desc')) {{
      dir = 'asc';
    }}

    headerRow.querySelectorAll('th.sortable').forEach(h => {{
      h.classList.remove('sort-asc', 'sort-desc');
    }});
    th.classList.add(dir === 'asc' ? 'sort-asc' : 'sort-desc');

    const rows = Array.from(tbody.querySelectorAll('tr:not(.empty-row)'));
    rows.sort((a, b) => {{
      const aCell = a.children[colIndex];
      const bCell = b.children[colIndex];
      const aVal = aCell ? (aCell.getAttribute('data-sort') || aCell.innerText).trim() : '';
      const bVal = bCell ? (bCell.getAttribute('data-sort') || bCell.innerText).trim() : '';

      let cmp = 0;
      if (type === 'num') {{
        const aNum = parseFloat(aVal) || 0;
        const bNum = parseFloat(bVal) || 0;
        cmp = aNum - bNum;
      }} else {{
        cmp = aVal.localeCompare(bVal, undefined, {{ sensitivity: 'base' }});
      }}
      return dir === 'asc' ? cmp : -cmp;
    }});

    rows.forEach(r => tbody.appendChild(r));
    filterPlayers();
  }}

  document.addEventListener('DOMContentLoaded', filterPlayers);

  function toggleTeamsPopup(event) {{
    event.stopPropagation();
    const wrap = event.currentTarget.closest('.info-wrap');
    if (wrap) wrap.classList.toggle('open');
  }}

  document.addEventListener('click', () => {{
    document.querySelectorAll('.info-wrap.open').forEach(el => el.classList.remove('open'));
  }});

</script>
</body>
</html>
"""
    Path(OUT_HTML).write_text(html_doc, encoding="utf-8")
    print(f"Generated {OUT_HTML} successfully!")
    print(
        f"  Batters: {len(bat_rows)} | Bowlers: {len(bowl_rows)} | All-Rounders: {len(ar_rows)}"
    )
    print(
        f"  Flags: SHOW_TIER={SHOW_TIER} | SHOW_LAST_PLAYED={SHOW_LAST_PLAYED}"
    )


if __name__ == "__main__":
    main()