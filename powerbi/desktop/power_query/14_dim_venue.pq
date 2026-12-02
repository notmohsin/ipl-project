let
    Source = Excel.Workbook(File.Contents(DataFolder & "dim_venue.xlsx"), null, true),
    Sheet = Source{[Item="dim_venue",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"venue_id", Int64.Type}, {"venue_name", type text}, {"city_name", type text}}),
    #"Merge venue mapping" = Table.NestedJoin(#"Set types", {"venue_name"}, map_venue, {"venue_name"}, "map", JoinKind.LeftOuter),
    #"Expand venue" = Table.ExpandTableColumn(#"Merge venue mapping", "map", {"venue", "city", "country"}, {"Venue", "City", "Country"}),
    #"Remove raw city" = Table.RemoveColumns(#"Expand venue", {"city_name"})
in
    #"Remove raw city"
