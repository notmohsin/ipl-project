let
    Source = Excel.Workbook(File.Contents(DataFolder & "fact_team_innings.xlsx"), null, true),
    Sheet = Source{[Item="fact_team_innings",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"team_innings_id", Int64.Type}, {"match_id", Int64.Type}, {"innings_no", Int64.Type}, {"is_super_over", type logical}, {"batting_team_id", Int64.Type}, {"bowling_team_id", Int64.Type}, {"runs", Int64.Type}, {"wickets", Int64.Type}, {"legal_balls", Int64.Type}, {"extras", Int64.Type}, {"wides", Int64.Type}, {"noballs", Int64.Type}, {"byes", Int64.Type}, {"legbyes", Int64.Type}, {"penalty", Int64.Type}, {"fours", Int64.Type}, {"sixes", Int64.Type}, {"dots", Int64.Type}, {"powerplay_runs", Int64.Type}, {"powerplay_wickets", Int64.Type}, {"target_runs", type number}, {"target_overs", type number}, {"overs", type text}, {"is_all_out", type logical}, {"is_chasing", type logical}, {"won_match", type logical}, {"team_result", type text}})
in
    #"Set types"
