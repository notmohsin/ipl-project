let
    Source = Excel.Workbook(File.Contents(DataFolder & "dim_wicket_kind.xlsx"), null, true),
    Sheet = Source{[Item="dim_wicket_kind",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"wicket_kind", type text}, {"kind_group", type text}, {"credited_to_bowler", type logical}, {"is_dismissal", type logical}, {"needs_fielder", type logical}})
in
    #"Set types"
