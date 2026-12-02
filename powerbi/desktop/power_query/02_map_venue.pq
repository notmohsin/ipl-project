let
    Source = Excel.Workbook(File.Contents(DataFolder & "map_venue.xlsx"), null, true),
    Sheet = Source{[Item="map_venue",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"venue_name", type text}, {"venue", type text}, {"city", type text}, {"country", type text}})
in
    #"Set types"
