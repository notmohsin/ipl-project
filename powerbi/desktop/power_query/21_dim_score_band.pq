let
    Source = Excel.Workbook(File.Contents(DataFolder & "model_extras.xlsx"), null, true),
    Sheet = Source{[Item="dim_score_band",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"Score Band", type text}, {"Band Order", Int64.Type}, {"Band Min", Int64.Type}, {"Band Max", Int64.Type}})
in
    #"Set types"
