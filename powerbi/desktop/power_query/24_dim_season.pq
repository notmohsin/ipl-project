let
    Source = dim_match,
    #"Group by season" = Table.Group(Source, {"season_label"}, {{"first_match_date", each List.Min([match_date]), type date}}),
    #"Season year from first match" = Table.AddColumn(#"Group by season", "season_year", each Date.Year([first_match_date]), Int64.Type),
    #"Sort by year" = Table.Sort(#"Season year from first match", {{"season_year", Order.Ascending}}),
    #"Edition number" = Table.AddIndexColumn(#"Sort by year", "edition", 1, 1, Int64.Type),
    #"Impact Player era flag" = Table.AddColumn(#"Edition number", "era", each if [season_year] >= 2023 then "Impact Player era" else "Pre-Impact Player", type text),
    #"Three-era grouping" = Table.AddColumn(#"Impact Player era flag", "era_group", each if [season_year] >= 2023 then "2023–26 Impact Player" else if [season_year] >= 2018 then "2018–22" else "2008–17", type text),
    #"Era order" = Table.AddColumn(#"Three-era grouping", "era_order", each if [season_year] >= 2023 then 3 else if [season_year] >= 2018 then 2 else 1, Int64.Type)
in
    #"Era order"
