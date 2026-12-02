let
    Source = Excel.Workbook(File.Contents(DataFolder & "fact_deliveries.xlsx"), null, true),
    Sheet = Source{[Item="fact_deliveries",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"delivery_id", Int64.Type}, {"match_id", Int64.Type}, {"innings_no", Int64.Type}, {"is_super_over", type logical}, {"over_no", Int64.Type}, {"ball_seq", Int64.Type}, {"batting_team_id", Int64.Type}, {"bowling_team_id", Int64.Type}, {"batter_id", type text}, {"non_striker_id", type text}, {"bowler_id", type text}, {"batting_position", Int64.Type}, {"runs_batter", Int64.Type}, {"runs_extras", Int64.Type}, {"runs_total", Int64.Type}, {"bowler_runs", Int64.Type}, {"extras_wides", Int64.Type}, {"extras_noballs", Int64.Type}, {"extras_byes", Int64.Type}, {"extras_legbyes", Int64.Type}, {"extras_penalty", Int64.Type}, {"is_legal", type logical}, {"is_ball_faced", type logical}, {"is_wide", type logical}, {"is_noball", type logical}, {"is_four", type logical}, {"is_six", type logical}, {"is_dot", type logical}, {"is_wicket", type logical}, {"wicket_kind", type text}, {"player_out_id", type text}, {"is_dismissal", type logical}, {"is_bowler_wicket", type logical}, {"has_review", type logical}})
in
    #"Set types"
