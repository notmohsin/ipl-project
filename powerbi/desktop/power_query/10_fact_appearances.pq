let
    Source = Excel.Workbook(File.Contents(DataFolder & "fact_appearances.xlsx"), null, true),
    Sheet = Source{[Item="fact_appearances",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"appearance_id", Int64.Type}, {"match_id", Int64.Type}, {"team_id", Int64.Type}, {"player_id", type text}, {"is_player_of_match", type logical}, {"batted", type logical}, {"bowled", type logical}, {"impact_sub_in", type logical}, {"impact_sub_out", type logical}, {"concussion_sub_in", type logical}, {"won_match", type logical}})
in
    #"Set types"
