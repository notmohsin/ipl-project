let
    Source = Excel.Workbook(File.Contents(DataFolder & "model_extras.xlsx"), null, true),
    Sheet = Source{[Item="match_factors",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"Factor", type text}, {"Factor Order", Int64.Type}, {"Factor Group", type text}, {"Era", type text}, {"Win % With Edge", type number}, {"Matches", Int64.Type}})
in
    #"Set types"
