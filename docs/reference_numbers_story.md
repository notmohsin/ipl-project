# Reference numbers: story visuals and the 2027 forecast

Computed in pandas by `powerbi/fabric/make_story_checks.py`; the notebook cell compares each with the Power BI measure.

## Score bands by era: share and chase win %

```
EVALUATE SUMMARIZECOLUMNS(dim_score_band[Score Band], dim_season[era_group],
"a", ROUND([First Innings in Band %], 4), "b", ROUND([Chase Win % by Band], 4))
```

- <140 | 2008–17 | 0.223 | 0.8015
- <140 | 2018–22 | 0.1613 | 0.9
- <140 | 2023–26 Impact Player | 0.0641 | 0.7778
- 140–159 | 2008–17 | 0.2393 | 0.6781
- 140–159 | 2018–22 | 0.2032 | 0.6825
- 140–159 | 2023–26 Impact Player | 0.1281 | 0.8889
- 160–179 | 2008–17 | 0.2738 | 0.4491
- 160–179 | 2018–22 | 0.3129 | 0.5876
- 160–179 | 2023–26 Impact Player | 0.1922 | 0.7037
- 180–199 | 2008–17 | 0.1852 | 0.3805
- 180–199 | 2018–22 | 0.171 | 0.3585
- 180–199 | 2023–26 Impact Player | 0.1957 | 0.4909
- 200–219 | 2008–17 | 0.0525 | 0.2188
- 200–219 | 2018–22 | 0.1194 | 0.1622
- 200–219 | 2023–26 Impact Player | 0.2242 | 0.3968
- 220+ | 2008–17 | 0.0262 | 0.0
- 220+ | 2018–22 | 0.0323 | 0.1
- 220+ | 2023–26 Impact Player | 0.1957 | 0.2182

## Waterfall: first-innings runs per match by era and phase

```
EVALUATE SUMMARIZECOLUMNS(dim_season[era_group], dim_phase[Phase],
"r", ROUND([First Innings Runs per Match], 1))
```

- 2008–17 | Powerplay | 44.1
- 2008–17 | Middle | 67.7
- 2008–17 | Death | 49.0
- 2018–22 | Powerplay | 46.7
- 2018–22 | Middle | 70.6
- 2018–22 | Death | 51.0
- 2023–26 Impact Player | Powerplay | 56.2
- 2023–26 Impact Player | Middle | 79.4
- 2023–26 Impact Player | Death | 54.6

## Six share of runs by season

```
EVALUATE SUMMARIZECOLUMNS(dim_season[season_year], "s", ROUND([Six Run Share], 4))
```

- 2008 | 0.2081
- 2009 | 0.186
- 2010 | 0.1861
- 2011 | 0.1812
- 2012 | 0.1953
- 2013 | 0.1794
- 2014 | 0.2266
- 2015 | 0.2265
- 2016 | 0.2029
- 2017 | 0.2254
- 2018 | 0.2629
- 2019 | 0.2425
- 2020 | 0.2276
- 2021 | 0.2214
- 2022 | 0.2612
- 2023 | 0.2625
- 2024 | 0.2911
- 2025 | 0.2943
- 2026 | 0.3117

## Heatmap: over 1 run rate by season

```
EVALUATE CALCULATETABLE(SUMMARIZECOLUMNS(dim_season[season_year], "r", ROUND([Runs per Over], 3)),
dim_phase[Over] = 1)
```

- 2008 | 6.06
- 2009 | 5.561
- 2010 | 6.383
- 2011 | 6.359
- 2012 | 5.466
- 2013 | 5.164
- 2014 | 6.45
- 2015 | 5.906
- 2016 | 5.875
- 2017 | 6.534
- 2018 | 6.425
- 2019 | 6.35
- 2020 | 5.925
- 2021 | 6.05
- 2022 | 5.878
- 2023 | 6.095
- 2024 | 7.528
- 2025 | 7.521
- 2026 | 8.98

## Head to head (all 8+ meeting pairs)

```
EVALUATE FILTER(SUMMARIZECOLUMNS(dim_team[Franchise], dim_opponent[Opponent],
"n", [H2H Matches], "w", ROUND([H2H Win %], 4)), NOT ISBLANK([w]))
```

- Chennai Super Kings | Delhi Capitals | 33 | 0.6364
- Chennai Super Kings | Gujarat Titans | 10 | 0.4
- Chennai Super Kings | Kolkata Knight Riders | 32 | 0.6562
- Chennai Super Kings | Mumbai Indians | 41 | 0.4878
- Chennai Super Kings | Punjab Kings | 33 | 0.4848
- Chennai Super Kings | Rajasthan Royals | 32 | 0.5
- Chennai Super Kings | Royal Challengers Bengaluru | 35 | 0.6
- Chennai Super Kings | Sunrisers Hyderabad | 24 | 0.625
- Delhi Capitals | Chennai Super Kings | 33 | 0.3636
- Delhi Capitals | Gujarat Titans | 8 | 0.375
- Delhi Capitals | Kolkata Knight Riders | 36 | 0.4444
- Delhi Capitals | Lucknow Super Giants | 8 | 0.625
- Delhi Capitals | Mumbai Indians | 38 | 0.4474
- Delhi Capitals | Punjab Kings | 36 | 0.5
- Delhi Capitals | Rajasthan Royals | 32 | 0.5312
- Delhi Capitals | Royal Challengers Bengaluru | 34 | 0.3824
- Delhi Capitals | Sunrisers Hyderabad | 26 | 0.4615
- Gujarat Titans | Chennai Super Kings | 10 | 0.6
- Gujarat Titans | Delhi Capitals | 8 | 0.625
- Gujarat Titans | Lucknow Super Giants | 8 | 0.625
- Gujarat Titans | Mumbai Indians | 9 | 0.5556
- Gujarat Titans | Punjab Kings | 8 | 0.5
- Gujarat Titans | Rajasthan Royals | 11 | 0.7273
- Gujarat Titans | Royal Challengers Bengaluru | 10 | 0.4
- Kolkata Knight Riders | Chennai Super Kings | 32 | 0.3438
- Kolkata Knight Riders | Delhi Capitals | 36 | 0.5556
- Kolkata Knight Riders | Lucknow Super Giants | 8 | 0.375
- Kolkata Knight Riders | Mumbai Indians | 37 | 0.3243
- Kolkata Knight Riders | Punjab Kings | 34 | 0.6176
- Kolkata Knight Riders | Rajasthan Royals | 31 | 0.5484
- Kolkata Knight Riders | Royal Challengers Bengaluru | 36 | 0.5556
- Kolkata Knight Riders | Sunrisers Hyderabad | 32 | 0.6562
- Lucknow Super Giants | Delhi Capitals | 8 | 0.375
- Lucknow Super Giants | Gujarat Titans | 8 | 0.375
- Lucknow Super Giants | Kolkata Knight Riders | 8 | 0.625
- Lucknow Super Giants | Mumbai Indians | 9 | 0.6667
- Lucknow Super Giants | Punjab Kings | 8 | 0.375
- Lucknow Super Giants | Rajasthan Royals | 8 | 0.25
- Lucknow Super Giants | Royal Challengers Bengaluru | 8 | 0.375
- Mumbai Indians | Chennai Super Kings | 41 | 0.5122
- Mumbai Indians | Delhi Capitals | 38 | 0.5526
- Mumbai Indians | Gujarat Titans | 9 | 0.4444
- Mumbai Indians | Kolkata Knight Riders | 37 | 0.6757
- Mumbai Indians | Lucknow Super Giants | 9 | 0.3333
- Mumbai Indians | Punjab Kings | 36 | 0.5
- Mumbai Indians | Rajasthan Royals | 32 | 0.5
- Mumbai Indians | Royal Challengers Bengaluru | 36 | 0.5278
- Mumbai Indians | Sunrisers Hyderabad | 26 | 0.5769
- Punjab Kings | Chennai Super Kings | 33 | 0.5152
- Punjab Kings | Delhi Capitals | 36 | 0.5
- Punjab Kings | Gujarat Titans | 8 | 0.5
- Punjab Kings | Kolkata Knight Riders | 34 | 0.3824
- Punjab Kings | Lucknow Super Giants | 8 | 0.625
- Punjab Kings | Mumbai Indians | 36 | 0.5
- Punjab Kings | Rajasthan Royals | 31 | 0.4194
- Punjab Kings | Royal Challengers Bengaluru | 38 | 0.4737
- Punjab Kings | Sunrisers Hyderabad | 26 | 0.3077
- Rajasthan Royals | Chennai Super Kings | 32 | 0.5
- Rajasthan Royals | Delhi Capitals | 32 | 0.4688
- Rajasthan Royals | Gujarat Titans | 11 | 0.2727
- Rajasthan Royals | Kolkata Knight Riders | 31 | 0.4516
- Rajasthan Royals | Lucknow Super Giants | 8 | 0.75
- Rajasthan Royals | Mumbai Indians | 32 | 0.5
- Rajasthan Royals | Punjab Kings | 31 | 0.5806
- Rajasthan Royals | Royal Challengers Bengaluru | 32 | 0.4688
- Rajasthan Royals | Sunrisers Hyderabad | 24 | 0.4167
- Royal Challengers Bengaluru | Chennai Super Kings | 35 | 0.4
- Royal Challengers Bengaluru | Delhi Capitals | 34 | 0.6176
- Royal Challengers Bengaluru | Gujarat Titans | 10 | 0.6
- Royal Challengers Bengaluru | Kolkata Knight Riders | 36 | 0.4444
- Royal Challengers Bengaluru | Lucknow Super Giants | 8 | 0.625
- Royal Challengers Bengaluru | Mumbai Indians | 36 | 0.4722
- Royal Challengers Bengaluru | Punjab Kings | 38 | 0.5263
- Royal Challengers Bengaluru | Rajasthan Royals | 32 | 0.5312
- Royal Challengers Bengaluru | Sunrisers Hyderabad | 27 | 0.4444
- Sunrisers Hyderabad | Chennai Super Kings | 24 | 0.375
- Sunrisers Hyderabad | Delhi Capitals | 26 | 0.5385
- Sunrisers Hyderabad | Kolkata Knight Riders | 32 | 0.3438
- Sunrisers Hyderabad | Mumbai Indians | 26 | 0.4231
- Sunrisers Hyderabad | Punjab Kings | 26 | 0.6923
- Sunrisers Hyderabad | Rajasthan Royals | 24 | 0.5833
- Sunrisers Hyderabad | Royal Challengers Bengaluru | 27 | 0.5556

## 2027 title, final and playoff odds

```
EVALUATE SUMMARIZECOLUMNS(pred_2027[Franchise], "t", ROUND([Title Odds], 4),
"f", ROUND([Final Odds], 4), "p", ROUND([Playoff Odds], 4))
```

- Royal Challengers Bengaluru | 0.165 | 0.3043 | 0.5319
- Gujarat Titans | 0.1564 | 0.2892 | 0.5114
- Kolkata Knight Riders | 0.11 | 0.2172 | 0.4294
- Chennai Super Kings | 0.0922 | 0.1864 | 0.3929
- Delhi Capitals | 0.0856 | 0.1792 | 0.3721
- Rajasthan Royals | 0.0856 | 0.1761 | 0.3718
- Sunrisers Hyderabad | 0.0818 | 0.169 | 0.3558
- Punjab Kings | 0.0798 | 0.1704 | 0.3629
- Mumbai Indians | 0.0757 | 0.162 | 0.349
- Lucknow Super Giants | 0.068 | 0.1461 | 0.323

## Match predictor CSK v MI

```
EVALUATE CALCULATETABLE(ROW("p", ROUND([Team A Win Probability], 4), "c", [Predicted Champion]),
pred_2027[Short] = "CSK", dim_opponent[Opponent Short] = "MI")
```

- 0.5117 | Royal Challengers Bengaluru
