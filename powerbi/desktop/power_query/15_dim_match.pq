let
    Source = Excel.Workbook(File.Contents(DataFolder & "dim_match.xlsx"), null, true),
    Sheet = Source{[Item="dim_match",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"match_id", Int64.Type}, {"match_date", type date}, {"season_label", type text}, {"match_number", type number}, {"stage", type text}, {"venue_id", Int64.Type}, {"team1_id", Int64.Type}, {"team2_id", Int64.Type}, {"toss_winner_id", Int64.Type}, {"toss_decision", type text}, {"bat_first_team_id", Int64.Type}, {"chase_team_id", Int64.Type}, {"winner_id", Int64.Type}, {"result_type", type text}, {"win_by_runs", type number}, {"win_by_wickets", type number}, {"method", type text}, {"overs_scheduled", Int64.Type}, {"target_runs", type number}, {"target_overs", type number}, {"player_of_match_id", type text}, {"is_no_result", type logical}, {"is_tie", type logical}, {"is_dls", type logical}, {"is_reduced", type logical}, {"has_super_over", type logical}, {"has_miscounted_overs", type logical}}),
    #"Label league matches" = Table.ReplaceValue(#"Set types", null, "League", Replacer.ReplaceValue, {"stage"}),
    #"Chasing team won" = Table.AddColumn(#"Label league matches", "chasing_won", each [winner_id] <> null and [winner_id] = [chase_team_id], type logical),
    #"Playoff flag" = Table.AddColumn(#"Chasing team won", "is_playoff", each [stage] <> "League", type logical)
in
    #"Playoff flag"
