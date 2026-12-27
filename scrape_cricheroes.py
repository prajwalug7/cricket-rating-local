import argparse
import csv
import re
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

INPUT_FILE = "match_urls.txt"
MATCHES_CSV = "matches.csv"
BATTING_CSV = "batting.csv"
BOWLING_CSV = "bowling.csv"

# Leave empty [] to keep ALL teams, or list your teams in lowercase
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


def to_full_scorecard_url(url: str) -> str:
  """Converts .../summary (or any tab) to .../scorecard."""
  url = url.strip().rstrip("/")
  if url.endswith("/scorecard"):
    return url
  return re.sub(
      r"/(summary|live|info|commentary|mvp|squads)$", "/scorecard", url
  )


def extract_match_id(url: str) -> str:
  """Pulls the numeric match ID from a CricHeroes scorecard URL."""
  match = re.search(r"/scorecard/(\d+)", url)
  return match.group(1) if match else url


def load_existing_match_ids(matches_csv: str) -> set[str]:
  """Reads Match_IDs already saved in matches.csv."""
  path = Path(matches_csv)
  if not path.exists():
    return set()
  with open(path, newline="", encoding="utf-8") as f:
    return {
        (row.get("Match_ID") or "").strip()
        for row in csv.DictReader(f)
        if (row.get("Match_ID") or "").strip()
    }


def extract_match_date(body_text: str) -> str:
  """Extracts common date formats from the CricHeroes scorecard header text."""
  patterns = [
      r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})\b",
      r"\b(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b",
      r"\b(\d{4}[-/]\d{1,2}[-/]\d{1,2})\b",
  ]
  for pat in patterns:
    m = re.search(pat, body_text, re.IGNORECASE)
    if m:
      return m.group(1).strip()
  return ""


def clean_text(text: str) -> str:
  return re.sub(r"\s+", " ", text or "").strip()


def to_int(val) -> int:
  cleaned = re.sub(r"[^\d-]", "", str(val))
  return int(cleaned) if cleaned else 0


def to_float(val) -> float:
  cleaned = re.sub(r"[^\d.-]", "", str(val))
  return float(cleaned) if cleaned else 0.0


def calc_batting_runs(balls: int, sr: float) -> int:
  return int(round((balls * sr) / 100.0)) if balls > 0 else 0


def calc_bowling_runs(overs: float, economy: float) -> int:
  full_overs = int(overs)
  balls = int(round((overs - full_overs) * 10))
  decimal_overs = full_overs + (balls / 6.0)
  return int(round(decimal_overs * economy)) if decimal_overs > 0 else 0


def is_allowed_team(team_name: str) -> bool:
  if not ALLOWED_TEAMS:
    return True
  t_low = (team_name or "").lower()
  return any(allowed in t_low for allowed in ALLOWED_TEAMS)


def get_table_team_name(table) -> str:
  """Walks up/back in the DOM from the <table> to grab the nearest team heading."""
  return table.evaluate("""(tbl) => {
        let el = tbl;
        while (el) {
            let prev = el.previousElementSibling;
            while (prev) {
                const text = (prev.innerText || "").trim();
                if (text && text.length < 80) {
                    return text.split('\\n')[0].trim();
                }
                prev = prev.previousElementSibling;
            }
            el = el.parentElement;
        }
        return "";
    }""")


def extract_player_id(tr) -> str:
  """Extracts numeric CricHeroes Player_ID from a.playerLink href."""
  link = tr.locator("a.playerLink").first
  if link.count() == 0:
    return ""
  href = link.get_attribute("href") or ""
  m = re.search(r"/player-profile/(\d+)", href)
  return m.group(1) if m else ""


def get_header_map(table) -> dict[str, int]:
  """Maps normalized header keys -> column index (strips spaces/symbols)."""
  headers = [
      clean_text(th.inner_text()).lower()
      for th in table.locator("thead th").all()
  ]
  hmap = {}
  for i, h in enumerate(headers):
    norm = re.sub(r"[^a-z0-9]", "", h)
    if norm and norm not in hmap:
      hmap[norm] = i
  return hmap


def find_col(hmap: dict[str, int], candidates: list[str]):
  for c in candidates:
    if c in hmap:
      return hmap[c]
  return None


def safe_cell(tds: list[str], idx, default: str = "") -> str:
  if idx is None or idx >= len(tds):
    return default
  return tds[idx]

def is_walkover_match(page) -> tuple[bool, str]:
    """Checks for a walkover result banner (partial class match avoids SCSS hash breakage)."""
    spans = page.locator('span[class*="infoSpan"]')
    count = spans.count()
    for i in range(count):
        text = (spans.nth(i).inner_text() or "").strip()
        if "won by walkover" in text.lower():
            return True, text
    # Fallback: check full page text just in case the class name changes
    body_text = (page.inner_text("body") or "").lower()
    if "won by walkover" in body_text:
        return True, "Walkover"
    return False, ""

def parse_batting_table(
    table, match_id: str, innings: int, team_name: str
) -> list[dict]:
  rows_out = []
  hmap = get_header_map(table)

  col_r = find_col(hmap, ["r", "run", "runs"])
  col_b = find_col(hmap, ["b", "ball", "balls"])
  col_4s = find_col(hmap, ["4s", "4"])
  col_6s = find_col(hmap, ["6s", "6"])
  col_sr = find_col(hmap, ["sr", "strikerate"])

  trs = table.locator("tbody tr").all()
  for tr in trs:
    tds = [clean_text(td.inner_text()) for td in tr.locator("td").all()]
    if len(tds) < 5:
      continue

    player_raw = tds[0]
    if any(
        skip in player_raw.lower()
        for skip in ["extras", "total", "did not bat", "fall of wickets"]
    ):
      continue

    first_cell_lines = [
        l.strip()
        for l in tr.locator("td").nth(0).inner_text().splitlines()
        if l.strip()
    ]
    player_name = first_cell_lines[0] if first_cell_lines else player_raw
    player_id = extract_player_id(tr)

    # Column 2 is always the Dismissal cell on CricHeroes
    dismissal = tds[2].strip() if len(tds) > 2 else ""
    d_low = dismissal.lower()
    is_not_out = (
        d_low == ""
        or "not out" in d_low
        or "batting" in d_low
        or "retired hurt" in d_low
        or d_low.startswith("not")
    )

    runs = to_int(safe_cell(tds, col_r))
    balls = to_int(safe_cell(tds, col_b))
    fours = to_int(safe_cell(tds, col_4s))
    sixes = to_int(safe_cell(tds, col_6s))
    sr = to_float(safe_cell(tds, col_sr))

    # Fallback for <canvas class="numberCanvas"> blank Runs cells
    if runs == 0 and balls > 0 and sr > 0:
      runs = calc_batting_runs(balls, sr)

    rows_out.append({
        "Match_ID": match_id,
        "Innings": innings,
        "Team_Name": team_name,
        "Player_ID": player_id,
        "Player_Name": player_name,
        "Dismissal": dismissal,
        "Is_Not_Out": "Y" if is_not_out else "N",
        "Runs": runs,
        "Balls_Faced": balls,
        "Fours": fours,
        "Sixes": sixes,
        "SR": sr,
    })
  return rows_out


def parse_bowling_table(
    table, match_id: str, innings: int, team_name: str
) -> list[dict]:
  rows_out = []
  hmap = get_header_map(table)

  col_o = find_col(hmap, ["o", "ov", "overs"])
  col_m = find_col(hmap, ["m", "md", "maidens"])
  col_r = find_col(hmap, ["r", "run", "runs"])
  col_w = find_col(hmap, ["w", "wk", "wkt", "wkts", "wickets"])
  col_eco = find_col(hmap, ["eco", "econ", "economy", "er"])

  trs = table.locator("tbody tr").all()
  for tr in trs:
    tds = [clean_text(td.inner_text()) for td in tr.locator("td").all()]
    if len(tds) < 5:
      continue

    player_name = tds[0].splitlines()[0].strip()
    if not player_name or player_name.lower() in ["bowler", "total"]:
      continue

    player_id = extract_player_id(tr)

    overs = to_float(safe_cell(tds, col_o))
    maidens = to_int(safe_cell(tds, col_m))
    runs_conceded = to_int(safe_cell(tds, col_r))
    wickets = to_int(safe_cell(tds, col_w))
    economy = to_float(safe_cell(tds, col_eco))

    # Fallback for <canvas class="numberCanvas"> blank Runs Conceded cells
    if runs_conceded == 0 and overs > 0 and economy > 0:
      runs_conceded = calc_bowling_runs(overs, economy)

    rows_out.append({
        "Match_ID": match_id,
        "Innings": innings,
        "Team_Name": team_name,
        "Player_ID": player_id,
        "Player_Name": player_name,
        "Overs_Bowled": overs,
        "Maidens": maidens,
        "Runs_Conceded": runs_conceded,
        "Wickets_Taken": wickets,
        "Economy": economy,
    })
  return rows_out


def scrape_scorecard(page, url: str, excluded_teams: set[str]):
  url = to_full_scorecard_url(url)
  match_id = extract_match_id(url)
  page.goto(url, wait_until="networkidle", timeout=45000)
  
  # Give the SPA a moment to render the result banner before checking for tables
  time.sleep(1.5)

  # Check for walkover BEFORE wait_for_selector("table") so it doesn't time out
  is_wo, wo_text = is_walkover_match(page)
  if is_wo:
    print(f"  [SKIP - WALKOVER] Match {match_id}: {wo_text}")
    title = clean_text(page.title())
    body_text = page.locator("body").inner_text()
    match_date = extract_match_date(body_text)
    match_row = {
          "Match_ID": match_id,
          "Match_Date": match_date,
          "URL": url,
          "Title": title,
          "Result": wo_text,
          "Total_Batting_Runs_Recorded": 0,
          "Batting_Rows": 0,
          "Bowling_Rows": 0,
    }
    return match_row, [], []

  page.wait_for_selector("table", timeout=20000)
  # Give the SPA a moment to render the result banner before checking for tables
  time.sleep(1.5)

  title = clean_text(page.title())
  body_text = page.locator("body").inner_text()
  match_date = extract_match_date(body_text)
  won_match = re.search(r"([A-Za-z0-9 &.'-]+ won by .+)", body_text)
  result_text = won_match.group(1).strip() if won_match else ""

  raw_bat_tables = []
  raw_bowl_tables = []
  all_match_runs = 0
  bat_inn = 0
  bowl_inn = 0

  tables = page.locator("table").all()
  for table in tables:
    headers = [
        clean_text(th.inner_text()).lower()
        for th in table.locator("thead th").all()
    ]
    header_str = " ".join(headers)
    heading = get_table_team_name(table)

    if (
        any(k in header_str for k in ["bat", "batter", "batsman"])
        and "sr" in header_str
    ):
      bat_inn += 1
      parsed = parse_batting_table(table, match_id, bat_inn, heading)
      all_match_runs += sum(r["Runs"] for r in parsed)
      raw_bat_tables.append((bat_inn, heading, parsed))
    elif "bowl" in header_str and ("eco" in header_str or "econ" in header_str):
      bowl_inn += 1
      parsed = parse_bowling_table(table, match_id, bowl_inn, heading)
      raw_bowl_tables.append((bowl_inn, parsed))

  # Map each batting innings -> team name
  bat_teams = {inn: team for inn, team, _ in raw_bat_tables}

  # Filter batting rows & record excluded teams
  batting_rows = []
  for inn, team, parsed in raw_bat_tables:
    if is_allowed_team(team):
      batting_rows.extend(parsed)
    elif team:
      excluded_teams.add(team)

  # Assign bowling team = the OPPOSITE innings' batting team
  bowling_rows = []
  for inn, parsed in raw_bowl_tables:
    if inn == 1:
      bowl_team = bat_teams.get(2, "")
    elif inn == 2:
      bowl_team = bat_teams.get(1, "")
    else:
      bowl_team = ""

    # Stamp the real bowling Team_Name onto every row
    for row in parsed:
      row["Team_Name"] = bowl_team

    if is_allowed_team(bowl_team):
      bowling_rows.extend(parsed)
    elif bowl_team:
      excluded_teams.add(bowl_team)

  match_row = {
      "Match_ID": match_id,
      "Match_Date": match_date,
      "URL": url,
      "Title": title,
      "Result": result_text,
      "Total_Batting_Runs_Recorded": all_match_runs,
      "Batting_Rows": len(batting_rows),
      "Bowling_Rows": len(bowling_rows),
  }
  return match_row, batting_rows, bowling_rows


def append_csv(filename: str, rows: list[dict], fieldnames: list[str]):
  """Appends rows to a CSV, writing the header only if the file is new or empty."""
  if not rows:
    return
  path = Path(filename)
  write_header = not path.exists() or path.stat().st_size == 0
  with open(path, "a", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    if write_header:
      writer.writeheader()
    writer.writerows(rows)


def main():
  parser = argparse.ArgumentParser(
      description="Incrementally scrape CricHeroes scorecards into CSVs."
  )
  parser.add_argument(
      "--dry-run",
      action="store_true",
      help="Print new Match_IDs that would be scraped without launching Playwright.",
  )
  args = parser.parse_args()

  if not Path(INPUT_FILE).exists():
    print(f"Error: {INPUT_FILE} not found.")
    return

  urls = [
      line.strip()
      for line in Path(INPUT_FILE).read_text(encoding="utf-8").splitlines()
      if line.strip()
  ]

  existing_ids = load_existing_match_ids(MATCHES_CSV)
  seen_this_run = set(existing_ids)
  pending_urls = []
  skipped = 0

  for url in urls:
    norm_url = to_full_scorecard_url(url)
    mid = extract_match_id(norm_url)
    if mid in seen_this_run:
      skipped += 1
      continue
    seen_this_run.add(mid)
    pending_urls.append(norm_url)

  print(
      f"Found {len(urls)} URL(s) in {INPUT_FILE} | "
      f"Skipped {skipped} already scraped/duplicate | "
      f"{len(pending_urls)} new match(es) to scrape."
  )

  if not pending_urls:
    print("Everything is up to date! No new matches to scrape.")
    return
  
  if args.dry_run:
    print(f"\n[DRY RUN] {len(pending_urls)} new match(es) would be scraped:")
    for idx, url in enumerate(pending_urls, start=1):
      print(f"  {idx}. Match_ID={extract_match_id(url)} | {url}")
    print("\nNo browser launched and no CSV files were modified.")
    return

  all_matches, all_batting, all_bowling = [], [], []
  failed_urls = []
  excluded_teams = set()

  with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    context = browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    )
    page = context.new_page()

    # Speed up scraping by blocking images, fonts, and media
    page.route(
        "**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf,mp4}",
        lambda route: route.abort(),
    )

    max_attempts = 3  # 1 initial run + 2 automatic retries

    for attempt in range(1, max_attempts + 1):
      if not pending_urls:
        break

      print(
          f"\n=== Pass {attempt}/{max_attempts}: "
          f"{len(pending_urls)} URL(s) to scrape ==="
      )
      still_failed = []

      for idx, url in enumerate(pending_urls, start=1):
        print(
            f"[Pass {attempt} | {idx}/{len(pending_urls)}] Scraping {url} ..."
        )
        try:
          m_row, bat_rows, bowl_rows = scrape_scorecard(page, url, excluded_teams)
          all_matches.append(m_row)
          all_batting.extend(bat_rows)
          all_bowling.extend(bowl_rows)
          print(
              f"   -> OK: {len(bat_rows)} batters, "
              f"{len(bowl_rows)} bowlers (Date: {m_row['Match_Date'] or 'N/A'})"
          )
        except Exception as e:
          print(f"   -> FAILED: {e}")
          still_failed.append(url)

        time.sleep(1.0 * attempt)

      pending_urls = still_failed
      if pending_urls and attempt < max_attempts:
        print(
            f"Waiting 5s before retrying {len(pending_urls)} failed URL(s)..."
        )
        time.sleep(5)

    failed_urls = pending_urls
    browser.close()

  append_csv(
      MATCHES_CSV,
      all_matches,
      [
          "Match_ID",
          "Match_Date",
          "URL",
          "Title",
          "Result",
          "Total_Batting_Runs_Recorded",
          "Batting_Rows",
          "Bowling_Rows",
      ],
  )
  append_csv(
      BATTING_CSV,
      all_batting,
      [
          "Match_ID",
          "Innings",
          "Team_Name",
          "Player_ID",
          "Player_Name",
          "Dismissal",
          "Is_Not_Out",
          "Runs",
          "Balls_Faced",
          "Fours",
          "Sixes",
          "SR",
      ],
  )
  append_csv(
      BOWLING_CSV,
      all_bowling,
      [
          "Match_ID",
          "Innings",
          "Team_Name",
          "Player_ID",
          "Player_Name",
          "Overs_Bowled",
          "Maidens",
          "Runs_Conceded",
          "Wickets_Taken",
          "Economy",
      ],
  )

  print(
      f"\nDone! Appended {len(all_matches)} new match(es), "
      f"{len(all_batting)} batting rows, {len(all_bowling)} bowling rows."
  )
  if failed_urls:
    Path("failed_urls.txt").write_text("\n".join(failed_urls), encoding="utf-8")
    print(f"Logged {len(failed_urls)} failed URLs to failed_urls.txt")

  if excluded_teams:
    print(f"\n=== Excluded Teams ({len(excluded_teams)}) ===")
    for t in sorted(excluded_teams):
      print(f"  - {t}")
    Path("excluded_teams.txt").write_text(
        "\n".join(sorted(excluded_teams)), encoding="utf-8"
    )
    print("Saved excluded team list to excluded_teams.txt")


if __name__ == "__main__":
  main()