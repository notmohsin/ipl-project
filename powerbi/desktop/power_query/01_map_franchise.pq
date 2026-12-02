let
    Source = Excel.Workbook(File.Contents(DataFolder & "map_franchise.xlsx"), null, true),
    Sheet = Source{[Item="map_franchise",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"team_name", type text}, {"franchise", type text}, {"short_code", type text}, {"status", type text}, {"rename_note", type text}})
in
    #"Set types"
