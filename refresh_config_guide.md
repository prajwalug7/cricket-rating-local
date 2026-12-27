# Engrace Cricket Club — Weekly Refresh & Config Guide

## Weekly Refresh Flow

Keep all previous URLs in `match_urls.txt` as your permanent master list. The scraper checks `matches.csv` first and **automatically skips** any `Match_ID` that has already been scraped (plus duplicate URLs in the same file).

### 1. Add the new match URL(s)

Open `match_urls.txt` and paste the new CricHeroes scorecard URL(s) at the bottom (one per line).

*(Either `/summary` or `/scorecard` URLs work—the scraper automatically normalizes them to `/scorecard`.)*

### 2. Run the full refresh pipeline

```bash
python refresh_all.py
```

This single command runs all three stages in order, prints live progress and elapsed time, and stops cleanly if any step fails:

1. **`scrape_cricheroes.py`** — skips existing `Match_ID`s, scrapes only new matches (1 initial pass + up to 2 automatic retries), and appends them to `matches.csv`, `batting.csv`, and `bowling.csv`.

2. **`calculate_ratings.py`** — recalculates ratings and prints the Top 5 Batters, Bowlers, and All-Rounders for a quick sanity check.

3. **`generate_leaderboard.py`** — rebuilds **`leaderboard.html`** with today's updated date.

Open `leaderboard.html` in a browser to verify, then share the file directly in your WhatsApp/Telegram cricket group.

### Useful `refresh_all.py` Flags

```bash
# Preview which new Match_IDs would be scraped (no browser launched, no CSVs modified)
python refresh_all.py --dry-run

# Skip scraping and only recalculate ratings + rebuild leaderboard.html
python refresh_all.py --skip-scrape

# Forces a fresh copy of `rankings_*.csv` to `prev_rankings_*.csv` even if no new scored matches were scraped (can be combined with `--skip-scrape`)
python refresh_all.py --force-snapshot
	> **Example:** Manually snapshot current rankings and rebuild without scraping:
	> python refresh_all.py --skip-scrape --force-snapshot
```

*(After scraping, check `excluded_teams.txt` if a new internal team name appeared and add it to `ALLOWED_TEAMS` in `scrape_cricheroes.py`. Check `failed_urls.txt` if any match failed all 3 attempts.)*

---

## Interactive Leaderboard Features (`leaderboard.html`)

The generated dashboard works standalone in any desktop or mobile browser with these built-in controls:

* **Top 10 Toggle (Enabled by Default):** Opens each tab (Batting, Bowling, and All-Rounders) capped at the Top 10 players. Tap **Showing Top 10** to expand to the full roster (and **Show Top 10** to collapse back).
* **Smart Search Override:** Typing a player's name automatically searches the **entire roster** across all ranks—temporarily disabling the Top 10 button and changing its label to **Searching All**. Clearing the search box immediately re-enables the button and snaps back to your Top 10 view.
* **Reset Button:** Appears automatically whenever a search query, Tier filter, or non-default Top 10 state is active. Clicking **Reset** clears all filters and restores the default Top 10 view in one tap.
* **Clickable Hero Cards & Player Links:** Clicking anywhere inside the **#1 Batter**, **#1 Bowler**, or **#1 All-Rounder** highlight cards—or clicking any player's name in the tables—opens their CricHeroes match history in a new tab.
* **Tier Filter Dropdown *(when `SHOW_TIER = True`)*:** Filter players by **Marquee**, **Tier 1**, **Tier 2**, or **Tier 3** alongside search and sorting.
* **Clickable Column Sorting & Mobile Hint:** Tap any column header to toggle ascending/descending sort (`▲` / `▼`), preserving your active Top 10 cap and filters. On mobile/tablet screens (`≤ 768px`), a subtle *"Tap any column header to sort"* hint is displayed above the table.
* **Live Player Count & Empty State:** Displays a real-time count (e.g., `Showing 10 of 24 players`) and a clean *"No matching players found"* row if a search or Tier filter returns zero results.

---

### ICC-Style Rank Movement (`prev_rankings_*.csv`)

The leaderboard displays rank movement indicators next to each player's rank in the **Batting**, **Bowling**, and **All-Rounders** tabs:

- **▲ N** (green) — Moved up *N* places since the previous snapshot
- **▼ N** (red) — Moved down *N* places since the previous snapshot
- **–** (muted) — Unchanged rank
- **NEW** (blue) — Player did not appear in the previous snapshot

**How snapshots work:**
- `refresh_all.py` counts **scored** matches in `matches.csv` (`Batting_Rows > 0` or `Bowling_Rows > 0`) before and after scraping.
- **Walkover matches** (0 batting/bowling rows) are logged to `matches.csv` so they aren't retried, and they **do not** trigger a new ranking snapshot.
- If no new scored matches are found, `prev_rankings_*.csv` is left untouched so re-running the refresh won't reset every player to `–`.
- Passing `--dry-run` always exits early and never modifies snapshot files, even if `--force-snapshot` is also passed.

---

## Maintenance

* **Re-scrape a single corrected match:** Delete that match's rows (by `Match_ID`) from `matches.csv`, `batting.csv`, and `bowling.csv`, then run `python refresh_all.py`.

* **Full rebuild from scratch:** Delete `matches.csv`, `batting.csv`, and `bowling.csv`, then run `python refresh_all.py`.

* **Rebuild HTML only** (e.g., after changing `SHOW_TIER` or `SHOW_LAST_PLAYED`):

  ```bash
  python generate_leaderboard.py
  ```

---

## Quick Configuration & Toggles

### Team Filter (`scrape_cricheroes.py`)

```python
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
]
```

*(Case-insensitive partial matching; leave empty `[]` to include all teams.)*

### Rating Formula & Qualification (`calculate_ratings.py`)

* **Qualification:** `MIN_BAT_INNINGS = 7`, `MIN_BOWL_INNINGS = 7`

* **Time Decay:** `HALF_LIFE_DAYS = 180.0` (match weight halves every 6 months)

* **Bayesian Shrinkage:** `PRIOR_RATING = 500.0`, `PRIOR_WEIGHT = 3.0`

* **Inactivity Decay:** 60-day grace period, then 2% drop per month inactive (max 40% drop)

* **T20 Batting Score:** `200.0 + (runs * 22.0 * pitch_mult)` + strike rate bonus (+10% Not Out, +10% Win)

* **T20 Bowling Score:** `(wickets * 200.0) + ((match_econ - econ) * 40.0) + 230.0` (+10% Win)

* **All-Rounder Score:** `(Batting Rating × Bowling Rating) / 1000`

### Display Toggles (`generate_leaderboard.py`)

Flip these between `True` and `False`, then re-run `python generate_leaderboard.py`:

```python
SHOW_LAST_PLAYED = False  # Show/hide the Last Played column
SHOW_TIER = False         # Show/hide auction Tier badges & dropdown filter
```

---

## Auction Tier Thresholds (`calculate_ratings.py`)

| Tier | Batting / Bowling Rating | All-Rounder Rating |
| :--- | :---: | :---: |
| **Marquee** | ≥ 600 | ≥ 280 |
| **Tier 1** | 520 – 599.9 | 235 – 279.9 |
| **Tier 2** | 450 – 519.9 | 190 – 234.9 |
| **Tier 3** | < 450 | < 190 |