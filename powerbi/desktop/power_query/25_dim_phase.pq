let
    Overs = Table.FromList({0..19}, Splitter.SplitByNothing(), {"over_no"}),
    Typed = Table.TransformColumnTypes(Overs, {{"over_no", Int64.Type}}),
    Phase = Table.AddColumn(Typed, "Phase", each if [over_no] <= 5 then "Powerplay" else if [over_no] <= 14 then "Middle" else "Death", type text),
    Order = Table.AddColumn(Phase, "phase_order", each if [over_no] <= 5 then 1 else if [over_no] <= 14 then 2 else 3, Int64.Type),
    Display = Table.AddColumn(Order, "Over", each [over_no] + 1, Int64.Type)
in
    Display
