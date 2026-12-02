let
    Source = fact_deliveries,
    #"Flags to numbers" = Table.AddColumn(Table.AddColumn(Table.AddColumn(Table.AddColumn(Source, "legal_n", each Number.From([is_legal]), Int64.Type), "four_n", each Number.From([is_four]), Int64.Type), "six_n", each Number.From([is_six]), Int64.Type), "out_n", each Number.From([is_dismissal]), Int64.Type),
    #"Aggregate to team innings" = Table.Group(#"Flags to numbers", {"match_id", "innings_no", "batting_team_id", "is_super_over"}, {{"runs", each List.Sum([runs_total]), Int64.Type}, {"wickets", each List.Sum([out_n]), Int64.Type}, {"legal_balls", each List.Sum([legal_n]), Int64.Type}, {"fours", each List.Sum([four_n]), Int64.Type}, {"sixes", each List.Sum([six_n]), Int64.Type}, {"extras", each List.Sum([runs_extras]), Int64.Type}}),
    #"Overs notation" = Table.AddColumn(#"Aggregate to team innings", "overs", each Text.From(Number.IntegerDivide([legal_balls], 6)) & "." & Text.From(Number.Mod([legal_balls], 6)), type text)
in
    #"Overs notation"
