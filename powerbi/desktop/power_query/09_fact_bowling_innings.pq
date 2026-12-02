let
    Source = Excel.Workbook(File.Contents(DataFolder & "fact_bowling_innings.xlsx"), null, true),
    Sheet = Source{[Item="fact_bowling_innings",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"bowling_innings_id", Int64.Type}, {"match_id", Int64.Type}, {"innings_no", Int64.Type}, {"is_super_over", type logical}, {"bowling_team_id", Int64.Type}, {"batting_team_id", Int64.Type}, {"bowler_id", type text}, {"bowling_order", Int64.Type}, {"overs", type text}, {"legal_balls", Int64.Type}, {"maidens", Int64.Type}, {"runs_conceded", Int64.Type}, {"wickets", Int64.Type}, {"figures", type text}, {"dots", Int64.Type}, {"fours_conceded", Int64.Type}, {"sixes_conceded", Int64.Type}, {"wides", Int64.Type}, {"noballs", Int64.Type}, {"won_match", type logical}})
in
    #"Set types"
