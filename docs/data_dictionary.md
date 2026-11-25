# Data Dictionary

All tables are in `data/export/*.xlsx` (one sheet per file, named after the table). They're rebuilt with `make data`.

**Naming:** `dim_` tables describe things ("by what?"). `fact_` tables record events (what happened, with numbers). `map_` tables are hand-written lookups used in Power Query merges.

## Dimensions

| Table | Grain (one row =) | Rows | Key | Notes |
|---|---|---:|---|---|
| `dim_match` | a match | 1,243 | match_id | Date, season label, venue, toss, result, flags (no result, tie, DLS, reduced, super over) |
| `dim_player` | a person who played | 816 | player_id | Cricsheet registry ID, display name, first and last match date |
| `dim_team` | a raw team name | 19 | team_id | Joined to `map_franchise` in Power Query to get 15 franchises |
| `dim_venue` | a raw venue name | 41 | venue_id | Joined to `map_venue` in Power Query to get canonical venue, city and country |
| `dim_wicket_kind` | a type of dismissal | 10 | wicket_kind | `credited_to_bowler`, `is_dismissal`, `kind_group` (hand-written) |
| `dim_batting_position` | positions 1–11 | 11 | batting_position | Openers / Top / Middle / Lower order (hand-written) |
| *`dim_season`* | a season | 19 | season_label | **Built in Power Query** from `dim_match` (Group By + year of first match) |
| *`dim_phase`* | an over 0–19 | 20 | over_no | **Built in Power Query** (Powerplay 0–5, Middle 6–14, Death 15–19) |
| *`dim_date`* | a calendar day | — | Date | **Built in DAX** (`CALENDAR`), marked as the date table |

## Facts

| Table | Grain (one row =) | Rows | Links to | What it lets you show |
|---|---|---:|---|---|
| `fact_deliveries` | one ball bowled | 295,732 | match, team (batting/bowling), player (batter/bowler/non-striker/player out), phase, batting position, wicket kind | Run rate, strike rate, economy, boundary %, dot %, everything by phase |
| `fact_wickets` | one wicket | 14,705 | match, team, player (bowler/out), wicket kind | How players get out, fall-of-wicket score, wicket number |
| `fact_fielding` | one fielder involved in a dismissal | 11,676 | match, team (fielding), player (fielder), wicket kind | Catches, run outs, stumpings; substitute fielders |
| `fact_batting_innings` | one batter in one innings | 19,196 | match, team, player, batting position | Scorecards, 50s and 100s, ducks, highest scores, consistency |
| `fact_bowling_innings` | one bowler in one innings | 14,734 | match, team, player | Bowling figures (e.g. 4/23), maidens, best figures |
| `fact_team_innings` | one team innings | 2,514 | match, team (batting/bowling) | Totals, powerplay score, 200+ totals, chasing results, extras |
| `fact_overs` | one over | 47,790 | match, team, player (bowler), phase | Over-by-over "worm" and "Manhattan" charts, maidens, cumulative score |
| `fact_partnerships` | one partnership | 16,693 | match, team, player (batter1/batter2) | Best partnerships, partnership by wicket number |
| `fact_appearances` | one player in one match squad | 27,909 | match, team, player | Matches played, win % with player, Impact Player in/out, player of the match |
| `fact_replacements` | one substitution | 624 | match, team, player (in/out) | Impact Player usage (557), concussion and injury substitutes |
| `fact_reviews` | one DRS review | 990 | match, team (reviewing), player (batter) | DRS success rate by team, batting vs bowling reviews |
| `fact_match_officials` | one official in one match | 6,187 | match | Umpires and referees (optional) |

## Lookup files

| Table | Purpose |
|---|---|
| `map_franchise` | Raw team name → franchise, short code, active/defunct, rename note |
| `map_venue` | Raw venue name → canonical venue, city, country |

## Key columns in `fact_deliveries`

| Column | Meaning |
|---|---|
| `innings_no` / `is_super_over` | 1 and 2 are normal innings; 3+ are super overs |
| `over_no`, `ball_seq` | Over 0–19; delivery number within the over (includes wides and no-balls) |
| `runs_batter`, `runs_extras`, `runs_total` | Runs off the bat, extras, total |
| `bowler_runs` | Runs charged to the bowler (total − byes − leg-byes − penalty) |
| `extras_wides`, `extras_noballs`, `extras_byes`, `extras_legbyes`, `extras_penalty` | Extras breakdown |
| `is_legal` | Not a wide or no-ball (denominator for run rate and economy) |
| `is_ball_faced` | Not a wide (denominator for strike rate) |
| `is_four`, `is_six`, `is_dot` | Boundary and dot flags |
| `is_wicket`, `wicket_kind`, `player_out_id` | Wicket on this ball |
| `is_dismissal` | Wicket that counts as a dismissal (not retired hurt) |
| `is_bowler_wicket` | Wicket credited to the bowler |
| `batting_position` | Batting order position of the striker in this innings |
| `has_review` | A DRS review was taken on this ball |

## Suggested relationships (all many-to-one, single direction)

Each fact links to the dimensions through its ID columns. Each table has only **one active** link to `dim_team` and one to `dim_player`. The other roles are **inactive** and switched on in DAX with `USERELATIONSHIP`.

| Fact | Active team link | Active player link | Inactive roles |
|---|---|---|---|
| `fact_deliveries` | batting_team_id | batter_id | bowling_team_id, bowler_id, non_striker_id, player_out_id |
| `fact_wickets` | batting_team_id | player_out_id | bowling_team_id, bowler_id |
| `fact_fielding` | bowling_team_id | fielder_id | — |
| `fact_batting_innings` | batting_team_id | batter_id | bowling_team_id, dismissed_by_bowler_id |
| `fact_bowling_innings` | bowling_team_id | bowler_id | batting_team_id |
| `fact_team_innings` | batting_team_id | — | bowling_team_id |
| `fact_overs` | batting_team_id | bowler_id | bowling_team_id |
| `fact_partnerships` | batting_team_id | batter1_id | batter2_id |
| `fact_appearances` | team_id | player_id | — |
| `fact_replacements` | team_id | player_in_id | player_out_id |
| `fact_reviews` | reviewing_team_id | batter_id | — |

`dim_match` → `dim_team` links (team1, team2, toss winner, winner, bat first, chase) are all **inactive**, because `dim_team` already reaches the facts directly.

**What the Franchise slicer means:** for the batting-side tables (deliveries, wickets, batting innings, team innings, overs, partnerships) it selects the **batting** team. For `fact_bowling_innings` and `fact_fielding` it selects the **bowling/fielding** team. Title visuals accordingly.

**Never relate two fact tables to each other.** `delivery_id`, `wicket_id` and the other `*_id` row keys exist for tracing and drill-down only. Turn off Power BI's relationship autodetect (File → Options → Current File → Data Load) before loading, or it will link `fact_wickets[delivery_id]` to `fact_deliveries` on its own.

You don't have to load every table. Pick the ones your report pages need. The core is `fact_deliveries` + the dimensions. The rest add specific pages (scorecards, partnerships, DRS, Impact Player).
