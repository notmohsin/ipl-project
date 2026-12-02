let
    Source = Excel.Workbook(File.Contents(DataFolder & "model_extras.xlsx"), null, true),
    Sheet = Source{[Item="pred_2027_path",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"Franchise", type text}, {"Stage", type text}, {"Probability", type number}, {"Stage Order", Int64.Type}})
in
    #"Set types"
