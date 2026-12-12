// Treat each named section as a separate blank Power Query query.
 
// CsvFromReport (disable load)
(name as text, types as list) as table =>
let
    Raw = Csv.Document(File.Contents(ReportsFolder & name & ".csv"),
        [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Raw, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, types, "en-US")
in
    Typed

// Component Allocation
let
    Source = CsvFromReport("component_allocation", {
        {"demand_key", type text}, {"work_order_id", type text}, {"line_id", type text},
        {"assembly_id", type text}, {"site_id", type text}, {"part_id", type text},
        {"need_date", type date}, {"priority", Int64.Type}, {"required_qty", Int64.Type},
        {"reserved_qty", Int64.Type}, {"on_time_qty", Int64.Type}, {"on_time_po_qty", Int64.Type},
        {"on_time_short_qty", Int64.Type}, {"late_qty", Int64.Type}, {"recovery_date", type text},
        {"unresolved_qty", Int64.Type}, {"po_sources", type text}, {"recommendation", type text}}),
    Recovery = Table.TransformColumns(Source, {{"recovery_date", each if _ = null or _ = "" then null else Date.FromText(_, [Format="yyyy-MM-dd"]), type nullable date}})
in
    Recovery

// Daily Balance
CsvFromReport("site_part_daily_balance", {
    {"date", type date}, {"site_id", type text}, {"part_id", type text},
    {"opening_free_qty", Int64.Type}, {"receipt_qty", Int64.Type},
    {"allocated_shared_qty", Int64.Type}, {"closing_free_qty", Int64.Type},
    {"overdue_qty", Int64.Type}, {"safety_stock_qty", Int64.Type}, {"below_safety_stock", Int64.Type}})

// Assemblies
CsvFromReport("assemblies", {{"assembly_id", type text}, {"name", type text}})

// Parts
CsvFromReport("parts", {{"part_id", type text}, {"name", type text}, {"unit", type text}})

// Sites
CsvFromReport("sites", {{"site_id", type text}, {"name", type text}})

// Supply Exceptions
CsvFromReport("exceptions", {{"source", type text}, {"record_id", type text}, {"reason", type text}})

// Date
let
    Observed = List.Combine({#"Component Allocation"[need_date], #"Daily Balance"[date]}),
    FromDate = if List.IsEmpty(Observed) then #date(2027, 1, 4) else List.Min(Observed),
    ToDate = if List.IsEmpty(Observed) then FromDate else List.Max(Observed),
    Days = List.Dates(FromDate, Duration.Days(ToDate - FromDate) + 1, #duration(1,0,0,0)),
    DateTable = Table.FromList(Days, Splitter.SplitByNothing(), {"Date"}),
    Typed = Table.TransformColumnTypes(DateTable, {{"Date", type date}})
in
    Typed
