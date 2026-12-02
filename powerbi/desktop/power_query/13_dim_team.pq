let
    Source = Excel.Workbook(File.Contents(DataFolder & "dim_team.xlsx"), null, true),
    Sheet = Source{[Item="dim_team",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"team_id", Int64.Type}, {"team_name", type text}}),
    #"Merge franchise mapping" = Table.NestedJoin(#"Set types", {"team_name"}, map_franchise, {"team_name"}, "map", JoinKind.LeftOuter),
    #"Expand franchise" = Table.ExpandTableColumn(#"Merge franchise mapping", "map", {"franchise", "short_code", "status"}, {"franchise", "short_code", "status"}),
    #"Rename for report" = Table.RenameColumns(#"Expand franchise", {{"franchise", "Franchise"}})
in
    #"Rename for report"
