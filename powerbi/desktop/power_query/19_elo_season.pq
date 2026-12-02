let
    Source = Excel.Workbook(File.Contents(DataFolder & "model_extras.xlsx"), null, true),
    Sheet = Source{[Item="elo_season",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"Franchise", type text}, {"season_year", Int64.Type}, {"Elo", type number}, {"Elo Rank", Int64.Type}, {"Active 2027", type logical}})
in
    #"Set types"
