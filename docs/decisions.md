# Decisions

One line per data decision. Each one is a viva answer.

## Source and scope
- **Source:** Cricsheet IPL ball-by-ball JSON (cricsheet.org), ODC-By licence (attribution required). Downloaded 25 Nov 2026 (data files dated 3 Nov 2026).
- **Scope:** all 1,243 IPL matches, 2008 to 2026 (19 seasons), including the full 2026 season (final on 31 May 2026).
- **Unit of the source:** one JSON file per match; `match_id` = the Cricsheet file name.

## Python vs Power Query split 
- **Python does:**
  - structure: unnests the JSON, assigns IDs, computes per-ball flags
  - convenience summary tables (innings, overs, partnerships), each reconciled with the deliveries in the tests
- **Power Query does:**
  - all naming and semantic cleaning: franchise renames, venue renames, season years, phases, the League stage label
  - rebuilds one summary table (`fact_team_innings`) from deliveries with Group By, and checks it equals the Python version

  That way the cleaning is visible as Applied Steps.
- **Raw strings are kept as they are:** team, venue, season and player names are exported exactly as written in Cricsheet.

## Identity
- **Players** are identified by their Cricsheet registry ID (8-character hex), not by name. This prevents name collisions (e.g. "Arshad Khan" and "Arshad Khan (2)" are different people).
- **One player, two spellings:** 3 players appear under two spellings across files (e.g. "NA Saini" / "Navdeep Saini"). `dim_player` keeps the most recent spelling.
- **Two people, same name:** two different players share a display name (Harmeet Singh). The later debutant becomes "Harmeet Singh (2)" (Cricsheet's own convention), so name-based visuals never merge two people.
- **Teams and venues** get integer IDs based on their raw names in alphabetical order. A renamed franchise therefore has two `team_id`s. Power Query joins them to one franchise through `map_franchise`.

## Per-ball rules (`fact_deliveries`)
- **Overs** are zero-indexed, as in the source (over 0 = the first over). `ball_seq` counts every delivery in the over, including wides and no-balls.
- **Legal ball** = not a wide and not a no-ball. Run rate and economy use legal balls.
- **Ball faced** = every delivery except a wide (no-balls count as faced). Strike rate uses balls faced.
- **Boundaries:** a four or six = `runs_batter` of 4 or 6 where the source does not mark the runs as `non_boundary` (i.e. all-run).
- **Dot ball** = a legal ball with `runs_total` = 0.
- **Runs charged to the bowler** (`bowler_runs`) = total runs − byes − leg-byes − penalty runs. Wides and no-balls are charged to the bowler.
- **Bowler wickets** exclude run out, retired hurt, retired out and obstructing the field.
- **Dismissal** = any wicket except retired hurt. Retired out counts as a dismissal.
- **Batting position** = the order in which a batter first appears at the crease (as striker or non-striker) in that innings.

## Matches (`dim_match`)
- **Tied matches:** `winner_id` = the super-over winner (Cricsheet's `eliminator`). `result_type` = "tie".
- **No-result matches (9):** `winner_id` is blank, and they're flagged `is_no_result`. They're excluded from win and toss analysis with DAX filters, not deleted.
- **DLS matches (23):** flagged `is_dls` and excluded from total-based and chase analysis.
- **Reduced-overs matches:** flagged `is_reduced` when the chase target was set over fewer than the scheduled 20 overs.
- **Super overs:** stored as innings 3 and later (innings 5–6 when there was a second super over) and flagged `is_super_over`. They're excluded from rates and totals but kept for results.
- **Stage:** blank for league matches, kept as in the source. Power Query replaces blanks with "League".
- **Season label** is kept raw (e.g. `2007/08`). The season year comes from the season's first match date in Power Query, because the labels are inconsistent (IPL 2008 = `2007/08`; IPL 2020 = `2020/21`).

## Summary tables
- **Batting innings** include every batter who came to the crease, including those who faced 0 balls. `is_fifty` = 50–99, `is_hundred` = 100+, `is_duck` = out for 0.
- **Bowling `maidens`:** overs bowled entirely by one bowler with at least 6 legal balls and 0 runs charged to the bowler.
- **Partnerships** are consecutive balls with the same two batters. `end_reason` = wicket, retired, unbroken, or "pair changed" (11 cases where the source shows a change with no recorded wicket). `for_wicket` counts only wicket-ended partnerships.
- **Powerplay runs** in `fact_team_innings` use the powerplay overs recorded in each source file, which can be shorter in rain-reduced matches.
- **Fielding:** "caught and bowled" has no fielder in the source, so the bowler is recorded as the fielder (`is_bowler_as_fielder`). Substitute fielders are flagged.
- **Impact Player:** the `impact_sub_in` and `impact_sub_out` flags come from the source's match-level replacements (2023 onward).

## Mapping files (hand-written, `data/mappings/`)
- **Franchises:**
  - Delhi Daredevils → Delhi Capitals; Kings XI Punjab → Punjab Kings; Royal Challengers Bangalore → Bengaluru.
  - Rising Pune Supergiant/Supergiants → one franchise.
  - Deccan Chargers is **not** merged with Sunrisers Hyderabad (different owners, new franchise in 2013).
- **Venues:**
  - Feroz Shah Kotla → Arun Jaitley Stadium; Sardar Patel Stadium (Motera) → Narendra Modi Stadium; Subrata Roy Sahara Stadium → MCA Stadium, Pune. Each is the same ground under a new name.
  - The two PCA Mohali spellings are merged, and so are the two Chinnaswamy spellings.
  - Mullanpur (New Chandigarh) is a separate, new ground.
- **Missing cities:** Dubai and Sharjah are missing their city in some files. The mapping file supplies city and country.
- **Batting position groups:** openers 1–2, top order 3–4, middle order 5–7, lower order 8–11.
