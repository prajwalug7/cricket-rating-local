# Engrace Cricket Club — T20 Player Rankings

Automated pipeline that scrapes match scorecards from CricHeroes, deduplicates players strictly by their unique `Player_ID`, calculates ICC-style T20 ratings with time decay, and generates a mobile-friendly HTML leaderboard (`leaderboard.html`).

---

## Project Structure

| File | Purpose |
| :--- | :--- |
| `match_urls.txt` | Master log of CricHeroes match URLs (one URL per line). |
| `refresh_all.py` | **One-command runner** that executes scraping, rating calculation, and HTML generation in sequence (stops cleanly if any step fails). |
| `scrape_cricheroes.py` | Incrementally scrapes new scorecards using Playwright, skips already-scraped `Match_ID`s, filters by `ALLOWED_TEAMS`, and appends new rows to the CSVs. |
| `calculate_ratings.py` | Groups players by `Player_ID`, calculates T20 Batting, Bowling, and All-Rounder ratings with time decay, Bayesian smoothing, and inactivity adjustment. |
| `generate_leaderboard.py` | Builds the standalone, shareable `leaderboard.html` with tabs, search, clickable column sorting, and CricHeroes profile links. |

### Generated Outputs
- **Raw scraped data (append-only):** `matches.csv`, `batting.csv`, `bowling.csv` (plus `excluded_teams.txt` and `failed_urls.txt` if any)
- **Rankings:** `rankings_batting.csv`, `rankings_bowling.csv`, `rankings_allrounder.csv`
- **Final dashboard:** `leaderboard.html`

---

## Initial Setup (One-Time)

Make sure Python 3.9+ and Playwright are installed:

```bash
pip install playwright
playwright install chromium