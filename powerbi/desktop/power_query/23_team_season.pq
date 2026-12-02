let
    Source = Excel.Workbook(File.Contents(DataFolder & "model_extras.xlsx"), null, true),
    Sheet = Source{[Item="team_season",Kind="Sheet"]}[Data],
    #"Promoted headers" = Table.PromoteHeaders(Sheet, [PromoteAllScalars=true]),
    #"Set types" = Table.TransformColumnTypes(#"Promoted headers", {{"Franchise", type text}, {"season_year", Int64.Type}, {"Run Rate For", type number}, {"Run Rate Against", type number}, {"Run Rate Gap", type number}, {"Matches", Int64.Type}, {"Wins", Int64.Type}, {"Season Win %", type number}, {"Champion", type logical}, {"Team Season", type text}, {"Gap Rank", Int64.Type}})
in
    #"Set types"
