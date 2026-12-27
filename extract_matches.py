import time
from playwright.sync_api import sync_playwright

SOURCE_URLS = [
    "https://cricheroes.com/team-profile/10338874/engrace2-challengers/matches",
    "https://cricheroes.com/team-profile/9630269/engrace-challengers/matches",
    "https://cricheroes.com/team-profile/10338910/engrace2-fighters/matches",
    "https://cricheroes.com/team-profile/10844705/engracious-xi/matches",
    "https://cricheroes.com/team-profile/14525278/guns-in-fire-gif/matches",
    "https://cricheroes.com/team-profile/11200343/hurricanes/matches",
    "https://cricheroes.com/team-profile/11054847/meteors/matches",
    "https://cricheroes.com/team-profile/10518804/mighty-mavericks/matches",
    "https://cricheroes.com/team-profile/10472980/power-rangers-engrace-2/matches",
    "https://cricheroes.com/team-profile/14522401/willow-warriors/matches",
    "https://cricheroes.com/tournament/2184056/trident-trophy-2026/matches/past-matches",
    "https://cricheroes.com/tournament/1780699/engrace-premier-league-season-ii-2026/matches/past-matches",
    "https://cricheroes.com/tournament/1555560/engrace-premier-league-season-i/matches/past-matches",
    "https://cricheroes.com/tournament/2341278/bacg-christmas-cup-2026/matches/past-matches",
    # Add more tournament or team URLs here
]

all_match_urls = set()

with sync_playwright() as p:
  browser = p.chromium.launch(headless=False)
  context = browser.new_context(
      user_agent=(
          "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
          "AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/124.0.0.0 Safari/537.36"
      ),
      viewport={"width": 1280, "height": 900},
  )
  page = context.new_page()

  for url in SOURCE_URLS:
    print(f"\nOpening: {url}")
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    time.sleep(5)

    # Keep clicking "Load More" until it disappears or no new matches load
    clicks = 0
    while clicks < 50:  # safety cap to prevent infinite loops
      page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
      time.sleep(1.5)

      load_more = page.locator(
          "button:has-text('Load More'), a:has-text('Load More')"
      ).first
      if load_more.count() > 0 and load_more.is_visible():
        try:
          load_more.scroll_into_view_if_needed()
          load_more.click()
          clicks += 1
          print(f"  Clicked 'Load More' ({clicks})...")
          time.sleep(2.5)  # wait for next batch of matches to render
        except Exception as e:
          print(f"  Stopped clicking 'Load More': {e}")
          break
      else:
        print("  No more 'Load More' button found.")
        break

    # Extract all scorecard / match URLs now loaded on the page
    all_hrefs = page.eval_on_selector_all(
        "a[href]", "els => els.map(e => e.href.split('?')[0])"
    )
    matches = [
        h
        for h in all_hrefs
        if any(k in h.lower() for k in ["/scorecard/", "/match/"])
        and any(ch.isdigit() for ch in h)
    ]
    unique_matches = set(matches)
    print(f"Matched {len(unique_matches)} scorecard/match URLs on this page.")

    all_match_urls.update(unique_matches)

  browser.close()

with open("match_urls.txt", "w", encoding="utf-8") as f:
  for u in sorted(all_match_urls):
    f.write(u + "\n")

print(f"\nSaved {len(all_match_urls)} unique match URLs to match_urls.txt")