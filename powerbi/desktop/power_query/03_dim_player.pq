let
    Source = Excel.Workbook(File.Contents(DataFolder & "dim_player.xlsx"), null, true),
    Sheet = Source{[Item="dim_player",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"player_id", type text}, {"player_name", type text}, {"matches_in_squad", Int64.Type}, {"first_match_date", type date}, {"last_match_date", type date}})
in
    #"Set types"
