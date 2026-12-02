let
    Source = Excel.Workbook(File.Contents(DataFolder & "model_extras.xlsx"), null, true),
    Sheet = Source{[Item="dim_opponent",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"Opponent", type text}, {"Opponent Short", type text}, {"Opponent Rating", type number}})
in
    #"Set types"
