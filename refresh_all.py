import argparse
import csv
import shutil
import subprocess
import sys
import time
from pathlib import Path

MATCHES_CSV = "matches.csv"
RANKING_FILES = [
    "rankings_batting.csv",
    "rankings_bowling.csv",
    "rankings_allrounder.csv",
]

STEPS = [
    ("1/3 Scraping new matches", "scrape_cricheroes.py"),
    ("2/3 Calculating ratings", "calculate_ratings.py"),
    ("3/3 Generating HTML leaderboard", "generate_leaderboard.py"),
]


def count_matches(path: str = MATCHES_CSV) -> int:
    """Counts scored match rows in matches.csv (excludes walkovers with 0 batting/bowling rows)."""
    p = Path(path)
    if not p.exists():
        return 0
    with open(p, newline="", encoding="utf-8") as f:
        return sum(
            1
            for r in csv.DictReader(f)
            if int(r.get("Batting_Rows") or 0) > 0
            or int(r.get("Bowling_Rows") or 0) > 0
        )


def snapshot_previous_rankings():
    """Copies current rankings_*.csv to prev_rankings_*.csv."""
    saved = 0
    for filename in RANKING_FILES:
        src = Path(filename)
        if src.exists():
            shutil.copy2(src, Path(f"prev_{filename}"))
            saved += 1
    if saved:
        print(f"\n[SNAPSHOT] Saved {saved} prev_rankings_*.csv file(s).")
    else:
        print("\n[SNAPSHOT] No existing rankings_*.csv files found yet (first run).")


def run_step(label: str, script: str, extra_args: list[str] | None = None) -> bool:
    script_path = Path(script)
    if not script_path.exists():
        print(f"\n[ERROR] Missing script: {script}")
        return False

    cmd = [sys.executable, str(script_path)] + (extra_args or [])
    print(f"\n{'=' * 55}")
    print(f"{label} -> {' '.join(cmd)}")
    print(f"{'=' * 55}\n")

    start = time.time()
    try:
        result = subprocess.run(cmd, check=False)
    except KeyboardInterrupt:
        print(f"\n[ABORTED] Interrupted during {script}.")
        return False

    elapsed = time.time() - start
    if result.returncode != 0:
        print(f"\n[FAILED] {script} exited with code {result.returncode} after {elapsed:.1f}s.")
        return False

    print(f"\n[OK] {script} finished in {elapsed:.1f}s.")
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Run the full Engrace Cricket Club leaderboard refresh pipeline."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run scrape_cricheroes.py --dry-run only (no browser launched, no downstream steps run).",
    )
    parser.add_argument(
        "--skip-scrape",
        action="store_true",
        help="Skip scraping and only run calculate_ratings.py + generate_leaderboard.py.",
    )
    parser.add_argument(
        "--force-snapshot",
        action="store_true",
        help="Force updating prev_rankings_*.csv even when no new matches are scraped or --skip-scrape is used.",
    )
    args = parser.parse_args()

    total_start = time.time()

    if args.dry_run:
        ok = run_step("DRY RUN — Previewing new matches", "scrape_cricheroes.py", ["--dry-run"])
        sys.exit(0 if ok else 1)

    before_matches = 0 if args.skip_scrape else count_matches(MATCHES_CSV)

    for label, script in STEPS:
        if args.skip_scrape and script == "scrape_cricheroes.py":
            print(f"\n[SKIPPED] {script} (--skip-scrape enabled)")
            continue

        # Right after scraping finishes (before calculating new ratings), check if we should snapshot
        if script == "calculate_ratings.py":
            if args.force_snapshot:
                print("\n[SNAPSHOT] Forced via --force-snapshot — updating ranking snapshot.")
                snapshot_previous_rankings()
            elif args.skip_scrape:
                print("\n[SNAPSHOT] Skipped (--skip-scrape enabled; keeping existing prev_rankings_*.csv).")
            else:
                after_matches = count_matches(MATCHES_CSV)
                new_matches = after_matches - before_matches
                if new_matches > 0:
                    print(f"\nFound {new_matches} new scored match(es) — updating ranking snapshot.")
                    snapshot_previous_rankings()
                else:
                    print("\nNo new scored matches found — keeping existing prev_rankings_*.csv.")

        if not run_step(label, script):
            print("\nPipeline stopped cleanly due to an error. Downstream steps were not run.")
            sys.exit(1)

    total_elapsed = time.time() - total_start
    print(f"\n{'=' * 55}")
    print(f"All done! Leaderboard refreshed in {total_elapsed:.1f}s.")
    print("Open leaderboard.html to verify before sharing.")
    print(f"{'=' * 55}")


if __name__ == "__main__":
    main()