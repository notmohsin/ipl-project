let
    Source = Excel.Workbook(File.Contents(DataFolder & "fact_batting_innings.xlsx"), null, true),
    Sheet = Source{[Item="fact_batting_innings",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"batting_innings_id", Int64.Type}, {"match_id", Int64.Type}, {"innings_no", Int64.Type}, {"is_super_over", type logical}, {"batting_team_id", Int64.Type}, {"bowling_team_id", Int64.Type}, {"batter_id", type text}, {"batting_position", Int64.Type}, {"runs", Int64.Type}, {"balls_faced", Int64.Type}, {"fours", Int64.Type}, {"sixes", Int64.Type}, {"dots_faced", Int64.Type}, {"is_out", type logical}, {"dismissal_kind", type text}, {"dismissed_by_bowler_id", type text}, {"retired_hurt", type logical}, {"is_fifty", type logical}, {"is_hundred", type logical}, {"is_duck", type logical}, {"won_match", type logical}})
in
    #"Set types"
