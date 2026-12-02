let
    Source = Excel.Workbook(File.Contents(DataFolder & "model_extras.xlsx"), null, true),
    Sheet = Source{[Item="model_scorecard",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"Predictor", type text}, {"Predictor Order", Int64.Type}, {"Picks Winner %", type number}, {"Matches", Int64.Type}, {"CI Low", type number}, {"CI High", type number}})
in
    #"Set types"
