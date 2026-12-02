let
    Source = Excel.Workbook(File.Contents(DataFolder & "model_extras.xlsx"), null, true),
    Sheet = Source{[Item="pred_2027",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"Forecast Rank", Int64.Type}, {"Franchise", type text}, {"Short", type text}, {"Elo 2026 End", type number}, {"Rating 2027", type number}, {"Expected Wins", type number}, {"Top Seed %", type number}, {"Playoffs %", type number}, {"Final %", type number}, {"Title %", type number}, {"Is Favourite", type logical}})
in
    #"Set types"
