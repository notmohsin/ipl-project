let
    Source = Excel.Workbook(File.Contents(DataFolder & "fact_fielding.xlsx"), null, true),
    Sheet = Source{[Item="fact_fielding",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"fielding_id", Int64.Type}, {"wicket_id", Int64.Type}, {"match_id", Int64.Type}, {"innings_no", Int64.Type}, {"is_super_over", type logical}, {"bowling_team_id", Int64.Type}, {"fielder_id", type text}, {"is_substitute", type logical}, {"is_bowler_as_fielder", type logical}, {"wicket_kind", type text}})
in
    #"Set types"
