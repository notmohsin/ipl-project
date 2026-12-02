let
    Source = Excel.Workbook(File.Contents(DataFolder & "dim_batting_position.xlsx"), null, true),
    Sheet = Source{[Item="dim_batting_position",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"batting_position", Int64.Type}, {"position_group", type text}, {"group_order", Int64.Type}, {"is_opener", type logical}})
in
    #"Set types"
