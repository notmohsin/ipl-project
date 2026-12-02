let
    Source = Excel.Workbook(File.Contents(DataFolder & "fact_reviews.xlsx"), null, true),
    Sheet = Source{[Item="fact_reviews",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"review_id", Int64.Type}, {"delivery_id", Int64.Type}, {"match_id", Int64.Type}, {"innings_no", Int64.Type}, {"over_no", Int64.Type}, {"reviewing_team_id", Int64.Type}, {"is_batting_review", type logical}, {"batter_id", type text}, {"umpire_name", type text}, {"decision", type text}, {"is_upheld", type logical}, {"umpires_call", type logical}, {"review_type", type text}})
in
    #"Set types"
