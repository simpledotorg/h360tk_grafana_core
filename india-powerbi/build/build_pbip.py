#!/usr/bin/env python3
"""Generate the Power BI Project (PBIP) for the NP-NCD Rajasthan dashboard.

    python build/build_pbip.py          # writes NPNCD-Rajasthan.pbip, .SemanticModel/ and .Report/

The model (TMDL: Power Query M + DAX) and the report (legacy report.json) are written as text so they can be
reviewed in git. Formulas follow the Grafana package's db/03_views.sql and dashboard panel SQL; see
validate/reference.py for the same logic in pandas and validate/RESULTS.md for the comparison with Grafana.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import uuid

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NAME = "NPNCD-Rajasthan"
SM = os.path.join(ROOT, f"{NAME}.SemanticModel")
RP = os.path.join(ROOT, f"{NAME}.Report")

T1, T2, T3 = "\t", "\t\t", "\t\t\t"

# --------------------------------------------------------------------------------------------- KPI columns
KPI_HEADERS = ("Enrolled,Enrolled Over 30,CBAC,Screened HTN,Rescreened HTN,Referred By Screening HTN,Examined HTN,"
               "Diagnosed HTN,Under Treatment HTN,Followup Adherence HTN,Control HTN,Screened DM,Rescreened DM,"
               "Referred By Screening DM,Examined DM,Diagnosed DM,Under Treatment DM,Followup Adherence DM,Control DM,"
               "Comorbidity HTN n DM,Screened Oral,Rescreened Oral,Referred By Screening Oral,Examined Oral,"
               "Diagnosed Oral,Under Treatment Oral,Screened Breast,Rescreened Breast,Referred By Screening Breast,"
               "Examined Breast,Diagnosed Breast,Under Treatment Breast,Screened Cervical,Rescreened Cervical,"
               "Referred By Screening Cervical,Referred for Cervical Screening,Examined Cervical,VIA Examination,"
               "Diagnosed Cervical,Under Treatment Cervical").split(",")


def metric_name(h: str) -> str:  # same as the Grafana loader
    n = re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")
    n = n.replace("referred_by_screening_", "referred_").replace("followup_adherence_", "followup_")
    return n.replace("comorbidity_htn_n_dm", "comorbidity_htn_dm")


KPI_METRICS = [(h, metric_name(h)) for h in KPI_HEADERS]
TREND_METRICS = ["diagnosed_htn", "under_treatment_htn", "followup_htn", "control_htn",
                 "diagnosed_dm", "under_treatment_dm", "followup_dm", "control_dm"]


def mlist(items):
    return "{" + ", ".join(items) + "}"


def q(s):
    return '"' + s.replace('"', '""') + '"'


# --------------------------------------------------------------------------------------------- Power Query
M_CLEAN = '''(t as nullable text) as text =>
    let
        s = if t = null then "" else Text.From(t),
        parts = List.Select(Text.SplitAny(s, " #(tab)#(cr)#(lf)#(00A0)"), each _ <> ""),
        joined = Text.Combine(parts, " ")
    in
        joined'''

M_ASOF = '''(name as text, modified as nullable datetime) as nullable date =>
    let
        n = name,
        L = Text.Length(n),
        isDigit = (c as text) => c >= "0" and c <= "9",
        allDigits = (s as text) => Text.Length(s) > 0 and List.AllTrue(List.Transform(Text.ToList(s), isDigit)),
        // 2026-11-01T23-40-29 or 2026-10-31
        isoHits = List.Select(List.Numbers(0, List.Max({L - 9, 0})), (i) =>
            let s = Text.Middle(n, i, 10) in
                Text.Length(s) = 10 and allDigits(Text.Start(s, 4)) and Text.Middle(s, 4, 1) = "-"
                and allDigits(Text.Middle(s, 5, 2)) and Text.Middle(s, 7, 1) = "-" and allDigits(Text.Middle(s, 8, 2))),
        iso = if List.IsEmpty(isoHits) then null else
            let s = Text.Middle(n, isoHits{0}, 10) in
                #date(Number.From(Text.Start(s, 4)), Number.From(Text.Middle(s, 5, 2)), Number.From(Text.Middle(s, 8, 2))),
        // 31_OCT_2026, 31 Oct 2026, till 31 October 2026
        months = {"jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"},
        tok = List.Select(Text.SplitAny(n, "_- ."), each _ <> ""),
        dmyHits = List.Select(List.Numbers(0, List.Max({List.Count(tok) - 2, 0})), (i) =>
            Text.Length(tok{i}) <= 2 and allDigits(tok{i})
            and List.Contains(months, Text.Lower(Text.Start(tok{i + 1}, 3)))
            and Text.Length(tok{i + 2}) = 4 and allDigits(tok{i + 2})),
        dmy = if List.IsEmpty(dmyHits) then null else
            let i = dmyHits{0} in
                #date(Number.From(tok{i + 2}), List.PositionOf(months, Text.Lower(Text.Start(tok{i + 1}, 3))) + 1,
                      Number.From(tok{i})),
        // No date in the name: last day of the month before the file was saved
        fallback = if modified = null then null else Date.AddDays(Date.StartOfMonth(DateTime.Date(modified)), -1)
    in
        if iso <> null then iso else if dmy <> null then dmy else fallback'''

M_FILES = '''let
    Source = if SharePointSite = "" then Folder.Files(DataFolder)
             else Table.SelectRows(SharePoint.Files(SharePointSite, [ApiVersion = 15]),
                                   each Text.Contains([Folder Path], SharePointFolder, Comparer.OrdinalIgnoreCase)),
    Keep = Table.SelectColumns(Source, {"Content", "Name", "Extension", "Date modified", "Folder Path"}),
    NoTemp = Table.SelectRows(Keep, each not Text.StartsWith([Name], "~$") and not Text.StartsWith([Name], ".")),
    WithPath = Table.AddColumn(NoTemp, "p", each Text.Lower(Text.Replace([Folder Path], "\\", "/") & [Name]), type text),
    WithReport = Table.AddColumn(WithPath, "Report", each
        let p = [p], n = Text.Lower([Name]), e = Text.Lower([Extension]),
            xl = List.Contains({".xlsx", ".xls"}, e) in
        if (Text.Contains(p, "/1 kpi extract/") or Text.StartsWith(n, "all_disease_kpi")) and e = ".csv" then "KPI extract"
        else if (Text.Contains(p, "/2 htn fy report/") or Text.StartsWith(n, "htn_fy")) and xl then "HTN FY report"
        else if (Text.Contains(p, "/3 dm fy report/") or Text.StartsWith(n, "dm_fy")) and xl then "DM FY report"
        else if (Text.Contains(p, "/targets/") or Text.Contains(n, "target")) and (xl or e = ".csv") then "Targets"
        else null, type text),
    Known = Table.SelectRows(WithReport, each [Report] <> null),
    WithAsOf = Table.AddColumn(Known, "AsOf", each fnAsOf([Name], [Date modified]), type date),
    WithSource = Table.AddColumn(WithAsOf, "AsOfSource", each
        if fnAsOf([Name], null) <> null then "file name" else "file saved date (add the date to the file name)", type text)
in
    WithSource'''

kpi_select = mlist(q(h) for h, _ in KPI_METRICS)
kpi_rename = mlist("{" + q(h) + ", " + q(m) + "}" for h, m in KPI_METRICS)
kpi_types = mlist("{" + q(m) + ", Int64.Type}" for _, m in KPI_METRICS)
M_READ_KPI = f'''(content as binary) as table =>
    let
        Csv = Csv.Document(content, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
        Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true]),
        Trimmed = Table.TransformColumnNames(Promoted, Text.Trim),
        Geo = Table.RenameColumns(Trimmed, {{{{"Taluka", "Block"}}}}, MissingField.Ignore),
        Selected = Table.SelectColumns(Geo, List.Combine({{{{"District", "Block", "PHC", "Subcenter", "Village"}}, {kpi_select}}}),
                                       MissingField.UseNull),
        Renamed = Table.RenameColumns(Selected, {kpi_rename}),
        CleanText = Table.TransformColumns(Renamed,
            List.Transform({{"District", "Block", "PHC", "Subcenter", "Village"}},
                (c) => {{c, each let t = fnClean(_) in if t = "" then "(blank)" else t, type text}})),
        Numbers = Table.TransformColumns(CleanText,
            List.Transform({mlist(q(m) for _, m in KPI_METRICS)},
                (c) => {{c, each try Int64.From(_) otherwise 0, Int64.Type}})),
        NoNulls = Table.ReplaceValue(Numbers, null, 0, Replacer.ReplaceValue, {mlist(q(m) for _, m in KPI_METRICS)}),
        Keys = Table.AddColumn(Table.AddColumn(NoNulls, "DistrictKey", each Text.Upper([District]), type text),
                               "BlockKey", each Text.Upper([Block]), type text),
        WithId = Table.AddColumn(Keys, "BlockID", each [DistrictKey] & "|" & [BlockKey], type text)
    in
        WithId'''

M_KPI_LATEST = '''let
    Files = Table.SelectRows(FilesIndex, each [Report] = "KPI extract"),
    Latest = Table.Last(Table.Sort(Files, {{"AsOf", Order.Ascending}, {"Date modified", Order.Ascending}})),
    Data = fnReadKPI(Latest[Content]),
    WithDate = Table.AddColumn(Data, "AsOf", each Latest[AsOf], type date),
    WithFile = Table.AddColumn(WithDate, "SourceFile", each Latest[Name], type text)
in
    WithFile'''

M_KPI_VILLAGE = '''let
    Source = KPI_Latest
in
    Source'''

trend_aggs = ", ".join("{" + q(m) + ", each List.Sum([" + m + "]), Int64.Type}" for m in TREND_METRICS)
M_KPI_TREND = f'''let
    Files = Table.SelectRows(FilesIndex, each [Report] = "KPI extract"),
    WithMonth = Table.AddColumn(Files, "Month", each Date.StartOfMonth([AsOf]), type date),
    // One extract per month: the latest in that month
    PerMonth = Table.Group(WithMonth, {{"Month"}},
        {{{{"Pick", each Table.Last(Table.Sort(_, {{{{"AsOf", Order.Ascending}}}})), type record}}}}),
    WithData = Table.AddColumn(PerMonth, "Data", each
        Table.Group(fnReadKPI([Pick][Content]), {{"DistrictKey"}},
            {{{{"District", each List.Min([District]), type text}}, {trend_aggs}}})),
    Expanded = Table.ExpandTableColumn(Table.SelectColumns(WithData, {{"Month", "Data"}}), "Data",
        {mlist([q("DistrictKey"), q("District")] + [q(m) for m in TREND_METRICS])}),
    Typed = Table.TransformColumnTypes(Expanded, {{{{"Month", type date}}, {{"DistrictKey", type text}}, {{"District", type text}},
        {", ".join("{" + q(m) + ", Int64.Type}" for m in TREND_METRICS)}}})
in
    Typed'''

M_FY = '''let
    Files = Table.SelectRows(FilesIndex, each [Report] = "HTN FY report" or [Report] = "DM FY report"),
    LatestDate = if Table.IsEmpty(Files) then null else List.Max(Files[AsOf]),
    Latest = Table.SelectRows(Files, each [AsOf] = LatestDate),
    WithData = Table.AddColumn(Latest, "Data", each
        let
            Book = Excel.Workbook([Content], true, true),
            Sheet = Table.SelectRows(Book, each [Kind] = "Sheet" and Text.EndsWith(Text.Lower([Name]), "taluka")){0}[Data],
            Trimmed = Table.TransformColumnNames(Sheet, Text.Trim),
            Selected = Table.SelectColumns(Trimmed,
                {"District", "Taluka", "Screened", "Referred By Screening", "Examined", "Under Treatment"}, MissingField.UseNull)
        in
            Selected),
    Expanded = Table.ExpandTableColumn(Table.SelectColumns(WithData, {"Report", "AsOf", "Name", "Data"}), "Data",
        {"District", "Taluka", "Screened", "Referred By Screening", "Examined", "Under Treatment"}),
    Renamed = Table.RenameColumns(Expanded, {{"Taluka", "Block"}, {"Referred By Screening", "Referred"},
        {"Under Treatment", "UnderTreatment"}, {"Name", "SourceFile"}}),
    CleanText = Table.TransformColumns(Renamed, {{"District", fnClean, type text}, {"Block", fnClean, type text}}),
    NoTotals = Table.SelectRows(CleanText, each [District] <> "" and [Block] <> "" and Text.Lower([District]) <> "total"),
    Numbers = Table.TransformColumns(NoTotals,
        List.Transform({"Screened", "Referred", "Examined", "UnderTreatment"}, (c) => {c, each try Int64.From(_) otherwise null, Int64.Type})),
    Disease = Table.AddColumn(Numbers, "Disease", each if [Report] = "HTN FY report" then "HTN" else "DM", type text),
    Keys = Table.AddColumn(Table.AddColumn(Disease, "DistrictKey", each Text.Upper([District]), type text),
                           "BlockKey", each Text.Upper([Block]), type text),
    WithId = Table.AddColumn(Keys, "BlockID", each [DistrictKey] & "|" & [BlockKey], type text),
    Result = Table.SelectColumns(WithId, {"Disease", "AsOf", "SourceFile", "District", "Block", "DistrictKey", "BlockKey",
        "BlockID", "Screened", "Referred", "Examined", "UnderTreatment"}),
    Typed = Table.TransformColumnTypes(Result, {{"AsOf", type date}, {"SourceFile", type text}})
in
    Typed'''

M_TARGETS = '''let
    Files = Table.SelectRows(FilesIndex, each [Report] = "Targets"),
    WithData = Table.AddColumn(Files, "Data", each
        let
            Raw = if Text.Lower([Extension]) = ".csv"
                  then Table.PromoteHeaders(Csv.Document([Content], [Delimiter = ",", Encoding = 65001]), [PromoteAllScalars = true])
                  else Table.SelectRows(Excel.Workbook([Content], true, true), each [Kind] = "Sheet"){0}[Data],
            Cols = Table.TransformColumnNames(Raw, each Text.Lower(Text.Trim(_))),
            D = if Table.HasColumns(Cols, "district name") then "district name" else "district",
            B = if Table.HasColumns(Cols, "block name") then "block name" else "block",
            P = if Table.HasColumns(Cols, "screening target annual") then "screening target annual" else "population_30plus",
            Out = Table.FromColumns({Table.Column(Cols, D), Table.Column(Cols, B), Table.Column(Cols, P)},
                                    type table [District = any, Block = any, Pop30 = any])
        in
            Out),
    Combined = if Table.IsEmpty(WithData) then #table(type table [District = text, Block = text, Pop30 = number], {})
               else Table.Combine(WithData[Data]),
    Keys = Table.AddColumn(Combined, "BlockID", each Text.Upper(fnClean([District])) & "|" & Text.Upper(fnClean([Block])), type text),
    Numbers = Table.TransformColumns(Keys, {{"Pop30", each try Number.From(_) otherwise null, type number}}),
    Grouped = Table.Group(Numbers, {"BlockID"}, {{"Pop30", each List.Sum([Pop30]), type number}})
in
    Grouped'''

M_DISTRICT = '''let
    Grouped = Table.Group(KPI_Latest, {"DistrictKey"}, {{"District", each List.Min([District]), type text}}),
    Sorted = Table.Sort(Grouped, {{"District", Order.Ascending}})
in
    Sorted'''

M_BLOCK = '''let
    Grouped = Table.Group(KPI_Latest, {"BlockID", "DistrictKey", "BlockKey"}, {
        {"District", each List.Min([District]), type text},
        {"Block", each List.Min([Block]), type text},
        {"Enrolled30", each List.Sum([enrolled_over_30]), Int64.Type}}),
    HasTargets = not Table.IsEmpty(Targets),
    Joined = Table.NestedJoin(Grouped, {"BlockID"}, Targets, {"BlockID"}, "T", JoinKind.LeftOuter),
    WithTarget = Table.AddColumn(Joined, "Target", each if Table.IsEmpty([T]) then null else [T]{0}[Pop30], type number),
    // Approved 30+ target when a targets file is loaded; otherwise enrolled 30+ (provisional), as in Grafana
    WithPop = Table.AddColumn(WithTarget, "Pop30", each if HasTargets then [Target] else [Enrolled30], type number),
    WithBasis = Table.AddColumn(WithPop, "PopulationBasis", each
        if HasTargets then (if [Target] = null then "not in the approved population list (no target)" else "approved 30+ population")
        else "proxy: enrolled 30+ (approved population not loaded)", type text),
    WithLabel = Table.AddColumn(WithBasis, "BlockLabel", each [District] & " – " & [Block], type text),
    Result = Table.RemoveColumns(WithLabel, {"T", "Target"})
in
    Result'''

M_FILES_TABLE = '''let
    Source = FilesIndex,
    KPILatest = List.Max(Table.SelectRows(Source, each [Report] = "KPI extract")[AsOf]),
    FYFiles = Table.SelectRows(Source, each [Report] = "HTN FY report" or [Report] = "DM FY report"),
    FYLatest = if Table.IsEmpty(FYFiles) then null else List.Max(FYFiles[AsOf]),
    Due = Date.AddDays(Date.StartOfMonth(DateTime.Date(DateTime.LocalNow())), -1),
    Used = Table.AddColumn(Source, "Used", each
        if [Report] = "KPI extract" then (if [AsOf] = KPILatest then "Yes (latest)" else "Trend only")
        else if [Report] = "Targets" then "Yes"
        else if [AsOf] = FYLatest then "Yes (latest)" else "No (older)", type text),
    Status = Table.AddColumn(Used, "Status", each if [AsOf] >= Due then "Up to date" else "Older than " & Date.ToText(Due, "dd MMM yyyy"), type text),
    Folder = Table.AddColumn(Status, "Folder", each [Folder Path], type text),
    Result = Table.SelectColumns(Folder, {"Report", "Name", "AsOf", "AsOfSource", "Used", "Status", "Date modified", "Folder"}),
    Typed = Table.TransformColumnTypes(Result, {{"Date modified", type datetime}})
in
    Typed'''

M_PARAMS = '''let
    Source = #table(type table [HtnCaseRate = number, DmCaseRate = number, TreatmentShare = number, CervicalShare = number],
        {{0.18, 0.08, 0.20, 0.49}})
in
    Source'''

M_BANDS = '''let
    Source = #table(type table [IndicatorNo = Int64.Type, Code = text, Indicator = text, Cut5 = number, Cut4 = number,
                                Cut3 = number, Cut2 = number, Cut1 = number, Basis = text],
        {{1, "htn_screened", "HTN screened in this FY against proportionate target", 90, 80, 70, 60, 50,
          "FY HTN report: screened + examined vs 30+ target x months elapsed / 12"},
         {2, "dm_screened", "DM screened in this FY against proportionate target", 90, 80, 70, 60, 50,
          "FY DM report: screened + examined vs 30+ target x months elapsed / 12"},
         {5, "cervical_screened", "Cervical cancer screening against target", 50, 40, 30, 20, 10,
          "Cumulative KPI extract: screened + examined + VIA vs 49% of 30+ target"},
         {16, "htn_dm_treatment", "HTN and DM under treatment against target", 70, 60, 50, 40, 30,
          "Cumulative KPI extract: HTN + DM under treatment - co-morbid vs 20% of 30+ target"}})
in
    Source'''

M_STAGE = '''let
    Source = #table(type table [Order = Int64.Type, HTN = text, DM = text],
        {{1, "Estimated", "Estimated"}, {2, "Registered", "Registered"}, {3, "Under care", "Under care"},
         {4, "BP controlled", "Blood sugar controlled"}})
in
    Source'''

M_PILLAR = '''let
    Source = #table(type table [Order = Int64.Type, Pillar = text],
        {{1, "Treatment status"}, {2, "Screening target"}, {3, "Screening performance"}, {4, "Screening outcomes"}})
in
    Source'''

M_MEASURES = '''let
    Source = #table(type table [Dummy = text], {})
in
    Source'''

# --------------------------------------------------------------------------------------------- DAX measures
# (folder, name, expression, format). Percent measures return 0-100 values, as Grafana shows them.
P, N = "0.0", "#,0"
MEASURES: list[tuple[str, str, str, str]] = []


def m(folder, name, expr, fmt=N):
    MEASURES.append((folder, name, expr.strip(), fmt))


# Base sums on the latest KPI extract
for _, col in KPI_METRICS:
    m("Base\\KPI", f"_{col}", f"SUM(KPI_Village[{col}])")
m("Base", "Pop 30+", "SUM(Block[Pop30])")
m("Base", "FY loaded", "NOT ISEMPTY(ALL(FY_Block))", "")
m("Base", "FY as of", "CALCULATE(MAX(FY_Block[AsOf]), ALL(FY_Block))", "dd mmm yyyy")
m("Base", "KPI as of", "CALCULATE(MAX(KPI_Village[AsOf]), ALL(KPI_Village))", "dd mmm yyyy")
m("Base", "Months elapsed", '''
VAR d = IF([FY loaded], [FY as of], [KPI as of])
RETURN MOD(MONTH(d) - 4 + 12, 12) + 1''')
m("Base", "Has targets", 'CALCULATE(COUNTROWS(Block), ALL(Block), Block[PopulationBasis] <> "proxy: enrolled 30+ (approved population not loaded)") > 0', "")

for dis in ("HTN", "DM"):
    d = dis.lower()
    m("Base", f"Screened {dis} (FY)", f'''
IF([FY loaded],
    SUMX(VALUES(Block[BlockID]), CALCULATE(SUM(FY_Block[Screened]), FY_Block[Disease] = "{dis}")),
    [_screened_{d}])''')
    m("Base", f"Examined {dis} (FY)", f'''
IF([FY loaded],
    SUMX(VALUES(Block[BlockID]), CALCULATE(SUM(FY_Block[Examined]), FY_Block[Disease] = "{dis}")),
    [_examined_{d}])''')

m("Targets", "Annual target 30+", "[Pop 30+]")
m("Targets", "Target to date", "[Pop 30+] * [Months elapsed] / 12")
m("Targets", "HTN est. burden", "[Pop 30+] * MAX(Params[HtnCaseRate])")
m("Targets", "DM est. burden", "[Pop 30+] * MAX(Params[DmCaseRate])")
m("Targets", "HTN+DM treatment target", "[Pop 30+] * MAX(Params[TreatmentShare])")
m("Targets", "Cervical target", "[Pop 30+] * MAX(Params[CervicalShare])")

# Ranking-sheet indicators (v_indicator pct_01 .. pct_16)
m("Indicators", "% HTN screened vs proportionate target", '''
IF(ISBLANK([Screened HTN (FY)]), BLANK(), 100 * DIVIDE([Screened HTN (FY)] + [Examined HTN (FY)], [Target to date]))''', P)
m("Indicators", "% DM screened vs proportionate target", '''
IF(ISBLANK([Screened DM (FY)]), BLANK(), 100 * DIVIDE([Screened DM (FY)] + [Examined DM (FY)], [Target to date]))''', P)
m("Indicators", "% Cervical screened vs target",
  "100 * DIVIDE([_screened_cervical] + [_examined_cervical] + [_via_examination], [Cervical target])", P)
m("Indicators", "% HTN+DM under treatment vs target",
  "100 * DIVIDE([_under_treatment_htn] + [_under_treatment_dm] - [_comorbidity_htn_dm], [HTN+DM treatment target])", P)
m("Indicators", "% HTN treatment", "100 * DIVIDE([_under_treatment_htn], [HTN est. burden])", P)
m("Indicators", "% HTN follow-up", "100 * DIVIDE([_followup_htn], [_under_treatment_htn])", P)
m("Indicators", "% BP control", "100 * DIVIDE([_control_htn], [_under_treatment_htn])", P)
m("Indicators", "% DM treatment", "100 * DIVIDE([_under_treatment_dm], [DM est. burden])", P)
m("Indicators", "% DM follow-up", "100 * DIVIDE([_followup_dm], [_under_treatment_dm])", P)
m("Indicators", "% Glycaemic control", "100 * DIVIDE([_control_dm], [_under_treatment_dm])", P)

# Raj-Drishti screening (Overview): screened + examined (+VIA) / (30+ population - diagnosed), not prorated
for label, num, diag in [
        ("HTN", "[Screened HTN (FY)] + [Examined HTN (FY)]", "[_diagnosed_htn]"),
        ("DM", "[Screened DM (FY)] + [Examined DM (FY)]", "[_diagnosed_dm]"),
        ("Oral cancer", "[_screened_oral] + [_examined_oral]", "[_diagnosed_oral]"),
        ("Breast cancer", "[_screened_breast] + [_examined_breast]", "[_diagnosed_breast]"),
        ("Cervical cancer", "[_screened_cervical] + [_examined_cervical] + [_via_examination]", "[_diagnosed_cervical]")]:
    guard = "ISBLANK([Screened HTN (FY)])" if label == "HTN" else "ISBLANK([Screened DM (FY)])" if label == "DM" else "FALSE()"
    m("Overview", f"% {label} screening", f'''
IF(ISBLANK([Pop 30+]) || {guard}, BLANK(), 100 * DIVIDE({num}, [Pop 30+] - {diag}))''', P)
for c in ("oral", "breast", "cervical"):
    C = c.capitalize()
    num = f"[_screened_{c}] + [_examined_{c}]" + (" + [_via_examination]" if c == "cervical" else "")
    m("Overview", f"% {C} cancer diagnosed", f"100 * DIVIDE([_diagnosed_{c}], {num})", "0.00")
    m("Overview", f"% {C} cancer treatment", f"100 * DIVIDE([_under_treatment_{c}], [_diagnosed_{c}])", P)
m("Overview", "Composite score %", '''
(  [% HTN screening] + [% DM screening]
 + [% HTN treatment] + [% DM treatment] + [% HTN follow-up] + [% DM follow-up]
 + [% BP control] + [% Glycaemic control]
 + [% Oral cancer screening] + [% Breast cancer screening] + [% Cervical cancer screening]) / 11 + 0''', P)
m("Overview", "Provisional note", '''
IF([Has targets], "Population: approved 30+ targets. KPI extract to " & FORMAT([KPI as of], "dd mmm yyyy") & ", FY reports to " & FORMAT([FY as of], "dd mmm yyyy") & ".",
   "Provisional: population is enrolled 30+ (block targets file not loaded). KPI extract to " & FORMAT([KPI as of], "dd mmm yyyy") & ", FY reports to " & FORMAT([FY as of], "dd mmm yyyy") & ".")''', "")

# Block ranking points (scoring_band), out of 20
for no, meas in [(1, "% HTN screened vs proportionate target"), (2, "% DM screened vs proportionate target"),
                 (5, "% Cervical screened vs target"), (16, "% HTN+DM under treatment vs target")]:
    m("Ranking", f"Points {no:02d}", f'''
VAR v = [{meas}]
VAR c5 = LOOKUPVALUE(Bands[Cut5], Bands[IndicatorNo], {no})
VAR c4 = LOOKUPVALUE(Bands[Cut4], Bands[IndicatorNo], {no})
VAR c3 = LOOKUPVALUE(Bands[Cut3], Bands[IndicatorNo], {no})
VAR c2 = LOOKUPVALUE(Bands[Cut2], Bands[IndicatorNo], {no})
VAR c1 = LOOKUPVALUE(Bands[Cut1], Bands[IndicatorNo], {no})
RETURN IF(ISBLANK(v), 0, SWITCH(TRUE(), v > c5, 5, v >= c4, 4, v >= c3, 3, v >= c2, 2, v >= c1, 1, 0))''', "0")
m("Ranking", "Total score", "[Points 01] + [Points 02] + [Points 05] + [Points 16]", "0")
m("Ranking", "Max score", "5 * COUNTROWS(ALL(Bands))", "0")
m("Ranking", "Score %", "100 * DIVIDE([Total score], [Max score])", "0")
m("Ranking", "Points", '[Total score] & " / " & [Max score]', "")
m("Ranking", "Block rank in district", '''
VAR d = SELECTEDVALUE(Block[DistrictKey])
RETURN IF(HASONEVALUE(Block[BlockID]) && NOT ISBLANK([Pop 30+]),
    RANKX(FILTER(ALL(Block), Block[DistrictKey] = d && NOT ISBLANK(Block[Pop30])),
          CALCULATE([Total score], REMOVEFILTERS(District)), [Total score], DESC, SKIP))''', "0")
m("Ranking", "Block rank in state", '''
IF(HASONEVALUE(Block[BlockID]) && NOT ISBLANK([Pop 30+]),
    RANKX(FILTER(ALL(Block), NOT ISBLANK(Block[Pop30])),
          CALCULATE([Total score], REMOVEFILTERS(District)), [Total score], DESC, SKIP))''', "0")
m("Ranking", "District rank in state", '''
IF(HASONEVALUE(District[DistrictKey]),
    RANKX(ALL(District), CALCULATE([Total score], REMOVEFILTERS(Block)), [Total score], DESC, SKIP))''', "0")
m("Ranking", "District rank from bottom", '''
IF(HASONEVALUE(District[DistrictKey]),
    RANKX(ALL(District), CALCULATE([Total score], REMOVEFILTERS(Block)), [Total score], ASC, SKIP))''', "0")
m("Ranking", "Block rank from bottom", '''
IF(HASONEVALUE(Block[BlockID]) && NOT ISBLANK([Pop 30+]),
    RANKX(FILTER(ALL(Block), NOT ISBLANK(Block[Pop30])),
          CALCULATE([Total score], REMOVEFILTERS(District)), [Total score], ASC, SKIP))''', "0")
m("Ranking", "Score % top 10 districts", "IF([District rank in state] <= 10, [Score %])", "0")
m("Ranking", "Score % bottom 10 districts", "IF([District rank from bottom] <= 10, [Score %])", "0")
m("Ranking", "Score % top 10 blocks", "IF([Block rank in state] <= 10, [Score %])", "0")
m("Ranking", "Score % bottom 10 blocks", "IF([Block rank from bottom] <= 10, [Score %])", "0")
m("Ranking", "Indicator %", '''
SWITCH(SELECTEDVALUE(Bands[IndicatorNo]),
    1, [% HTN screened vs proportionate target], 2, [% DM screened vs proportionate target],
    5, [% Cervical screened vs target], 16, [% HTN+DM under treatment vs target])''', P)
m("Ranking", "Indicator points", '''
SWITCH(SELECTEDVALUE(Bands[IndicatorNo]), 1, [Points 01], 2, [Points 02], 5, [Points 05], 16, [Points 16])''', "0")

# HTN / DM pages (npncd-htn / npncd-dm)
for dis in ("HTN", "DM"):
    d = dis.lower()
    m(f"Disease\\{dis}", f"% {dis} screened of enrolled 30+", f"100 * DIVIDE([_screened_{d}], [_enrolled_over_30])", P)

# HEARTS360 (latest extract) - same SQL as the npncd-hearts360-* panels
for dis, ctl in (("HTN", "BP controlled"), ("DM", "Blood sugar controlled")):
    d = dis.lower()
    f = f"HEARTS360\\{dis}"
    m(f, f"{dis} # {ctl}", f"[_control_{d}]")
    m(f, f"{dis} % {ctl}", f"100 * DIVIDE([_control_{d}], [_under_treatment_{d}])", P)
    m(f, f"{dis} # Not controlled", f"[_followup_{d}] - [_control_{d}]")
    m(f, f"{dis} % Not controlled", f"100 * DIVIDE([_followup_{d}] - [_control_{d}], [_under_treatment_{d}])", P)
    m(f, f"{dis} # No visit", f"[_under_treatment_{d}] - [_followup_{d}]")
    m(f, f"{dis} % No visit", f"100 * DIVIDE([_under_treatment_{d}] - [_followup_{d}], [_under_treatment_{d}])", P)
    m(f, f"{dis} # Registered", f"[_diagnosed_{d}]")
    m(f, f"{dis} # Under care", f"[_under_treatment_{d}]")
    m(f, f"{dis} Registered not under treatment", f"[_diagnosed_{d}] - [_under_treatment_{d}]")
    m(f, f"{dis} Treatment cascade", f'''
SWITCH(SELECTEDVALUE(Stage[Order]), 1, [{dis} est. burden], 2, [_diagnosed_{d}], 3, [_under_treatment_{d}], 4, [_control_{d}])''')
    # Trend (one extract per month)
    m(f, f"{dis} {ctl} (trend)", f"SUM(KPI_Trend[control_{d}])")
    m(f, f"{dis} % {ctl} (trend)", f"100 * DIVIDE(SUM(KPI_Trend[control_{d}]), SUM(KPI_Trend[under_treatment_{d}]))", P)
    m(f, f"{dis} % Not controlled (trend)",
      f"100 * DIVIDE(SUM(KPI_Trend[followup_{d}]) - SUM(KPI_Trend[control_{d}]), SUM(KPI_Trend[under_treatment_{d}]))", P)
    m(f, f"{dis} % No visit (trend)",
      f"100 * DIVIDE(SUM(KPI_Trend[under_treatment_{d}]) - SUM(KPI_Trend[followup_{d}]), SUM(KPI_Trend[under_treatment_{d}]))", P)
    m(f, f"{dis} % follow-up (trend)", f"100 * DIVIDE(SUM(KPI_Trend[followup_{d}]), SUM(KPI_Trend[under_treatment_{d}]))", P)
    m(f, f"{dis} - Cumulative registrations", f"SUM(KPI_Trend[diagnosed_{d}])")
    m(f, f"{dis} - Patients under care", f"SUM(KPI_Trend[under_treatment_{d}])")
    m(f, f"{dis} - Monthly registrations", f'''
VAR mo = MAX(KPI_Trend[Month])
VAR prev = CALCULATE(MAX(KPI_Trend[Month]), REMOVEFILTERS(KPI_Trend[Month]), KPI_Trend[Month] < mo)
RETURN IF(ISBLANK(prev), BLANK(),
    SUM(KPI_Trend[diagnosed_{d}]) - CALCULATE(SUM(KPI_Trend[diagnosed_{d}]), REMOVEFILTERS(KPI_Trend[Month]), KPI_Trend[Month] = prev))''')
    # Annual screening cascade (v_screening_cascade): FY rows of the selected districts
    fyc = f'REMOVEFILTERS(Block), REMOVEFILTERS(District), FY_Block[Disease] = "{dis}", TREATAS(VALUES(Block[DistrictKey]), FY_Block[DistrictKey])'
    m(f, f"{dis} cascade population", "[Pop 30+]")
    m(f, f"{dis} cascade treated", f"[_under_treatment_{d}]")
    m(f, f"{dis} Population not yet under treatment", f"[Pop 30+] - [_under_treatment_{d}]")
    m(f, f"{dis} Cumulative screening target due", f"([Pop 30+] - [_under_treatment_{d}]) * [Months elapsed] / 12")
    m(f, f"{dis} Adults screened (FYTD)",
      f"CALCULATE(SUM(FY_Block[Screened]) + SUM(FY_Block[Examined]) - SUM(FY_Block[Referred]), {fyc})")
    m(f, f"{dis} Screening gap", f"MAX([{dis} Cumulative screening target due] - [{dis} Adults screened (FYTD)], 0)")
    m(f, f"{dis} Diagnosed and treatment initiated (FYTD)", f"CALCULATE(SUM(FY_Block[UnderTreatment]), {fyc})")
    for order, series, expr in [
            (1, "Not yet receiving treatment", f"[{dis} Population not yet under treatment]"),
            (1, "Already receiving treatment", f"[_under_treatment_{d}]"),
            (2, "Cumulative target due by month-end", f"[{dis} Cumulative screening target due]"),
            (2, "Target remaining after this month",
             f"[{dis} Population not yet under treatment] - [{dis} Cumulative screening target due]"),
            (3, "Adults screened (FYTD)", f"[{dis} Adults screened (FYTD)]"),
            (3, "Screening gap against cumulative target", f"[{dis} Screening gap]"),
            (4, "Diagnosed and treatment initiated (FYTD)", f"[{dis} Diagnosed and treatment initiated (FYTD)]"),
            (4, "Remaining screened adults",
             f"[{dis} Adults screened (FYTD)] - [{dis} Diagnosed and treatment initiated (FYTD)]")]:
        m(f + "\\Cascade", f"{dis} c{order} {series}", f"IF(SELECTEDVALUE(Pillar[Order]) = {order}, {expr})")
m("HEARTS360\\DM", "Patients with both hypertension and diabetes", "[_comorbidity_htn_dm]")
m("HEARTS360\\DM", "% of registered DM patients who also have HTN", "100 * DIVIDE([_comorbidity_htn_dm], [_diagnosed_dm])", P)
m("HEARTS360\\HTN", "% Screened (enrolled 30+) HTN", "100 * DIVIDE([_screened_htn], [_enrolled_over_30])", P)

# Data quality (v_data_checks: checks that do not need ABHA / activity files)
m("Data quality", "Check 1 Diagnosed = under treatment", '''
IF([_diagnosed_htn] = [_under_treatment_htn] && [_diagnosed_dm] = [_under_treatment_dm] && [_diagnosed_htn] > 0, "Yes")''', "")
m("Data quality", "Check 2 Under treatment > diagnosed", '''
IF([_under_treatment_htn] > [_diagnosed_htn] || [_under_treatment_dm] > [_diagnosed_dm], "Yes")''', "")
m("Data quality", "Check 7 Achievement > 150%", '''
IF(MAX(MAX([% HTN screened vs proportionate target], [% DM screened vs proportionate target]), [% Cervical screened vs target]) > 150, "Yes")''', "")
m("Data quality", "# Flags", '''
VAR n = SUMX(VALUES(Block[BlockID]),
    INT(NOT ISBLANK([Check 1 Diagnosed = under treatment])) + INT(NOT ISBLANK([Check 2 Under treatment > diagnosed]))
    + INT(NOT ISBLANK([Check 7 Achievement > 150%])))
RETURN IF(n > 0, n)''', "0")
for c in ("Check 1 Diagnosed = under treatment", "Check 2 Under treatment > diagnosed", "Check 7 Achievement > 150%"):
    m("Data quality", f"# Blocks {c[8:]}", f"COUNTROWS(FILTER(VALUES(Block[BlockID]), NOT ISBLANK([{c}]))) + 0", "0")
m("Data quality", "# Blocks with any flag", "COUNTROWS(FILTER(VALUES(Block[BlockID]), NOT ISBLANK([# Flags]))) + 0", "0")
m("Data quality", "# Blocks", "COUNTROWS(Block)", "0")
m("Data quality", "# Blocks with a value", "COUNTROWS(FILTER(VALUES(Block[BlockID]), NOT ISBLANK([Indicator %]))) + 0", "0")


# --------------------------------------------------------------------------------------------- tables (TMDL)
def col(name, dtype, src=None, hidden=False, fmt=None, sort_by=None, summarize="none"):
    return {"name": name, "dataType": dtype, "src": src or name, "hidden": hidden, "fmt": fmt,
            "sort_by": sort_by, "summarize": summarize}


kpi_cols = ([col(c, "string") for c in ["District", "Block", "PHC", "Subcenter", "Village"]]
            + [col(mm, "int64", summarize="sum", fmt="#,0") for _, mm in KPI_METRICS]
            + [col("DistrictKey", "string", hidden=True), col("BlockKey", "string", hidden=True),
               col("BlockID", "string", hidden=True), col("AsOf", "dateTime", fmt="dd mmm yyyy"),
               col("SourceFile", "string")])

TABLES = {
    "Measures": ([col("Dummy", "string", hidden=True)], M_MEASURES),
    "District": ([col("District", "string"), col("DistrictKey", "string", hidden=True)], M_DISTRICT),
    "Block": ([col("Block", "string"), col("District", "string"), col("BlockLabel", "string"),
               col("Pop30", "double", fmt="#,0", summarize="sum"), col("Enrolled30", "int64", fmt="#,0", summarize="sum"),
               col("PopulationBasis", "string"), col("BlockID", "string", hidden=True),
               col("DistrictKey", "string", hidden=True), col("BlockKey", "string", hidden=True)], M_BLOCK),
    "KPI_Village": (kpi_cols, M_KPI_VILLAGE),
    "KPI_Trend": ([col("Month", "dateTime", fmt="mmm yyyy"), col("District", "string"),
                   col("DistrictKey", "string", hidden=True)]
                  + [col(t, "int64", summarize="sum", fmt="#,0") for t in TREND_METRICS], M_KPI_TREND),
    "FY_Block": ([col("Disease", "string"), col("AsOf", "dateTime", fmt="dd mmm yyyy"), col("SourceFile", "string"),
                  col("District", "string"), col("Block", "string"), col("DistrictKey", "string", hidden=True),
                  col("BlockKey", "string", hidden=True), col("BlockID", "string", hidden=True)]
                 + [col(c, "int64", summarize="sum", fmt="#,0") for c in ["Screened", "Referred", "Examined", "UnderTreatment"]],
                 M_FY),
    "Targets": ([col("BlockID", "string"), col("Pop30", "double", fmt="#,0", summarize="sum")], M_TARGETS),
    "Files": ([col("Report", "string"), col("Name", "string"), col("AsOf", "dateTime", fmt="dd mmm yyyy"),
               col("AsOfSource", "string"), col("Used", "string"), col("Status", "string"),
               col("Date modified", "dateTime", fmt="dd mmm yyyy hh:nn"), col("Folder", "string")], M_FILES_TABLE),
    "Params": ([col(c, "double") for c in ["HtnCaseRate", "DmCaseRate", "TreatmentShare", "CervicalShare"]], M_PARAMS),
    "Bands": ([col("IndicatorNo", "int64"), col("Code", "string"),
               col("Indicator", "string", sort_by="IndicatorNo"), col("Cut5", "double"), col("Cut4", "double"),
               col("Cut3", "double"), col("Cut2", "double"), col("Cut1", "double"), col("Basis", "string")], M_BANDS),
    "Stage": ([col("Order", "int64"), col("HTN", "string", sort_by="Order"), col("DM", "string", sort_by="Order")], M_STAGE),
    "Pillar": ([col("Order", "int64"), col("Pillar", "string", sort_by="Order")], M_PILLAR),
}

RELATIONSHIPS = [("Block", "DistrictKey", "District", "DistrictKey"),
                 ("KPI_Village", "BlockID", "Block", "BlockID"),
                 ("KPI_Trend", "DistrictKey", "District", "DistrictKey"),
                 ("FY_Block", "BlockID", "Block", "BlockID")]

EXPRESSIONS = [
    ("DataFolder", '"C:\\NPNCD\\data" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]',
     "Parameters", "Folder that holds the portal reports (local, or a OneDrive folder synced to this PC)."),
    ("SharePointSite", '"" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = false]',
     "Parameters", "Optional. SharePoint site URL (https://<tenant>.sharepoint.com/sites/<site>). When set, files are read from SharePoint instead of DataFolder."),
    ("SharePointFolder", '"NPNCD" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = false]',
     "Parameters", "Optional. Text that the SharePoint folder path contains, e.g. the library folder name."),
    ("fnClean", M_CLEAN, "Functions", None),
    ("fnAsOf", M_ASOF, "Functions", None),
    ("fnReadKPI", M_READ_KPI, "Functions", None),
    ("FilesIndex", M_FILES, "Staging", None),
    ("KPI_Latest", M_KPI_LATEST, "Staging", None),
]


def tq(name):
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else "'" + name.replace("'", "''") + "'"


def indent(text, prefix):
    return "\n".join(prefix + line if line.strip() else "" for line in text.split("\n"))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def tag():
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "npncd/" + str(len(TAGS))) if TAGS.append(1) is None else "")


TAGS: list[int] = []


def build_model():
    if os.path.isdir(SM):
        shutil.rmtree(SM)
    defn = os.path.join(SM, "definition")
    write(os.path.join(SM, "definition.pbism"), json.dumps({"version": "4.0", "settings": {}}, indent=2) + "\n")
    write(os.path.join(defn, "database.tmdl"), "database\n\tcompatibilityLevel: 1567\n\n")
    model = ["model Model", "\tculture: en-IN", "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
             "\tsourceQueryCulture: en-IN", "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", ""]
    model.append('annotation PBI_QueryOrder = ' + json.dumps([e[0] for e in EXPRESSIONS] + list(TABLES)))
    model.append("")
    for t in TABLES:
        model.append(f"ref table {tq(t)}")
    write(os.path.join(defn, "model.tmdl"), "\n".join(model) + "\n")

    exp = []
    for name, body, group, desc in EXPRESSIONS:
        if desc:
            exp.append(f"/// {desc}")
        if "\n" in body:
            exp.append(f"expression {name} =")
            exp.append(indent(body, T2))
        else:
            exp.append(f"expression {name} = {body}")
        exp.append(f"\tlineageTag: {tag()}")
        exp.append(f"\tqueryGroup: {group}")
        exp.append("")
        exp.append('\tannotation PBI_ResultType = ' + ("Text" if group == "Parameters" else "Function" if group == "Functions" else "Table"))
        exp.append("")
    groups = ["Parameters", "Functions", "Staging"]
    write(os.path.join(defn, "expressions.tmdl"), "\n".join(exp) + "\n")
    write(os.path.join(defn, "model.tmdl"),
          open(os.path.join(defn, "model.tmdl")).read() + "\n" +
          "\n".join(f"queryGroup {g}\n\n\tannotation PBI_QueryGroupOrder = {i}\n" for i, g in enumerate(groups)))

    for tname, (cols, mexpr) in TABLES.items():
        out = [f"table {tq(tname)}", f"\tlineageTag: {tag()}", ""]
        if tname == "Measures":
            for folder, name, expr, fmt in MEASURES:
                if "\n" in expr:
                    out.append(f"\tmeasure {tq(name)} =")
                    out.append(indent(expr, T3))
                else:
                    out.append(f"\tmeasure {tq(name)} = {expr}")
                if fmt:
                    out.append(f"\t\tformatString: {fmt}")
                if name.startswith("_"):
                    out.append("\t\tisHidden")
                out.append(f"\t\tdisplayFolder: {folder}")
                out.append(f"\t\tlineageTag: {tag()}")
                out.append("")
        for c in cols:
            out.append(f"\tcolumn {tq(c['name'])}")
            out.append(f"\t\tdataType: {c['dataType']}")
            if c["fmt"]:
                out.append(f"\t\tformatString: {c['fmt']}")
            if c["hidden"]:
                out.append("\t\tisHidden")
            out.append(f"\t\tlineageTag: {tag()}")
            out.append(f"\t\tsummarizeBy: {c['summarize']}")
            out.append(f"\t\tsourceColumn: {c['src']}")
            if c["sort_by"]:
                out.append(f"\t\tsortByColumn: {tq(c['sort_by'])}")
            out.append("")
            out.append("\t\tannotation SummarizationSetBy = Automatic")
            out.append("")
        out.append(f"\tpartition {tq(tname)} = m")
        out.append("\t\tmode: import")
        out.append("\t\tsource =")
        out.append(indent(mexpr, T3 + "\t" if False else "\t\t\t\t"))
        out.append("")
        if tname in ("Measures", "Params", "Stage", "Pillar", "Targets"):
            pass
        out.append("\tannotation PBI_ResultType = Table")
        out.append("")
        write(os.path.join(defn, "tables", f"{tname}.tmdl"), "\n".join(out) + "\n")

    rel = []
    for i, (ft, fc, tt, tc) in enumerate(RELATIONSHIPS):
        rel += [f"relationship {uuid.uuid5(uuid.NAMESPACE_URL, f'rel/{ft}/{fc}')}",
                f"\tfromColumn: {tq(ft)}.{tq(fc)}", f"\ttoColumn: {tq(tt)}.{tq(tc)}", ""]
    write(os.path.join(defn, "relationships.tmdl"), "\n".join(rel) + "\n")


# --------------------------------------------------------------------------------------------- report (legacy report.json)
GX, GY = 1280 / 24, 26  # Grafana grid -> pixels
COLORS = {"burden": "#1F2A7A", "screen": "#C2187F", "treat": "#1E6FD9", "follow": "#7A4A12", "control": "#2E7D32",
          "diag": "#B7841B", "neutral": "#2B2F36", "target": "#37474F"}
ENT = {"Measures": "m", "District": "d", "Block": "b", "KPI_Village": "k", "KPI_Trend": "t", "FY_Block": "f",
       "Files": "fl", "Bands": "bd", "Stage": "s", "Pillar": "p"}


def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def color(hexv):
    return {"solid": {"color": lit(f"'{hexv}'")}}


def field(ref):
    """'Measures.X' or 'Block.Block' -> (entity, prop, is_measure)."""
    ent, prop = ref.split(".", 1)
    return ent, prop, ent == "Measures"


def select_item(ref):
    ent, prop, is_m = field(ref)
    key = "Measure" if is_m else "Column"
    return {key: {"Expression": {"SourceRef": {"Source": ENT[ent]}}, "Property": prop}, "Name": ref}


def query(refs, order_by=None, desc=True):
    ents = sorted({field(r)[0] for r in refs}, key=list(ENT).index)
    q_ = {"Version": 2, "From": [{"Name": ENT[e], "Entity": e, "Type": 0} for e in ents],
          "Select": [select_item(r) for r in refs]}
    if order_by:
        it = select_item(order_by)
        k = "Measure" if "Measure" in it else "Column"
        q_["OrderBy"] = [{"Direction": 2 if desc else 1, "Expression": {k: it[k]}}]
    return q_


class Page:
    def __init__(self, name, display, height=720):
        self.name, self.display, self.height, self.visuals = name, display, height, []
        self.names, self.no_filter = [], []

    def add(self, vtype, grid, projections=None, title=None, objects=None, vc=None, order_by=None, desc=True,
            extra=None, px=None):
        if px:
            x, y, w, h = px
        else:
            gx, gy, gw, gh = grid
            x, y, w, h = gx * GX, 70 + gy * GY, gw * GX, gh * GY
        self.height = max(self.height, int(y + h + 20))
        refs = [r["queryRef"] for role in (projections or {}).values() for r in role]
        sv = {"visualType": vtype, "drillFilterOtherVisuals": True}
        if projections:
            sv["projections"] = projections
            sv["prototypeQuery"] = query(refs, order_by, desc)
        if objects:
            sv["objects"] = objects
        vco = dict(vc or {})
        if title is not None:
            vco["title"] = [{"properties": {"show": lit("true"), "text": lit("'" + title.replace("'", "''") + "'")}}]
        if vco:
            sv["vcObjects"] = vco
        if extra:
            sv.update(extra)
        name = uuid.uuid5(uuid.NAMESPACE_URL, f"{self.name}/{len(self.visuals)}").hex[:20]
        self.names.append(name)
        cfg = {"name": name, "layouts": [{"id": 0, "position": {"x": x, "y": y, "z": len(self.visuals),
                                                                "width": w, "height": h, "tabOrder": len(self.visuals)}}],
               "singleVisual": sv}
        self.visuals.append({"config": json.dumps(cfg), "filters": "[]", "height": h, "width": w, "x": x, "y": y,
                             "z": len(self.visuals)})

    # helpers ---------------------------------------------------------------
    def text(self, grid, text, size="12pt", bold=False, px=None, color_=None):
        style = {"fontSize": size}
        if bold:
            style["fontWeight"] = "bold"
        if color_:
            style["color"] = color_
        paras = [{"textRuns": [{"value": line, "textStyle": style}]} for line in text.split("\n")]
        self.add("textbox", grid, objects={"general": [{"properties": {"paragraphs": paras}}]}, px=px)

    def card(self, grid, measure, label, bg=None, px=None):
        vc = {"background": [{"properties": {"show": lit("true"), "color": color(bg), "transparency": lit("0D")}}]} if bg else {}
        objs = {"categoryLabels": [{"properties": {"show": lit("false")}}]}
        if bg:
            objs["labels"] = [{"properties": {"color": color("#FFFFFF")}}]
        self.add("card", grid, {"Values": [{"queryRef": f"Measures.{measure}"}]}, title=None,
                 objects=objs, vc={**vc, "title": [{"properties": {"show": lit("true"), "text": lit("'" + label + "'"),
                                                                   **({"fontColor": color("#FFFFFF")} if bg else {})}}]},
                 px=px)

    def bar(self, grid, category, measures, title, vtype="clusteredBarChart", order_by=None, desc=True, px=None):
        self.add(vtype, grid, {"Category": [{"queryRef": category, "active": True}],
                               "Y": [{"queryRef": f"Measures.{mm}"} for mm in measures]},
                 title=title, order_by=order_by or f"Measures.{measures[0]}", desc=desc, px=px,
                 objects={"labels": [{"properties": {"show": lit("true")}}]})

    def table(self, grid, refs, title, vtype="tableEx", order_by=None, desc=True, px=None):
        self.add(vtype, grid, {"Values": [{"queryRef": r} for r in refs]}, title=title, order_by=order_by,
                 desc=desc, px=px)

    def matrix(self, grid, rows, cols, values, title, px=None):
        proj = {"Rows": [{"queryRef": r, "active": True} for r in rows], "Values": [{"queryRef": v} for v in values]}
        if cols:
            proj["Columns"] = [{"queryRef": c, "active": True} for c in cols]
        self.add("pivotTable", grid, proj, title=title, px=px)

    def line(self, grid, category, measures, title, px=None):
        self.add("lineChart", grid, {"Category": [{"queryRef": category, "active": True}],
                                     "Y": [{"queryRef": f"Measures.{mm}"} for mm in measures]}, title=title,
                 order_by=category, desc=False, px=px,
                 objects={"labels": [{"properties": {"show": lit("true")}}]})

    def slicer(self, px, ref, title, group="District", single=False):
        objs = {"data": [{"properties": {"mode": lit("'Dropdown'")}}],
                "selection": [{"properties": {"singleSelect": lit("true" if single else "false"),
                                              "selectAllCheckboxEnabled": lit("false" if single else "true")}}]}
        self.add("slicer", None, {"Values": [{"queryRef": ref, "active": True}]}, title=title, objects=objs, px=px,
                 extra={"syncGroup": {"groupName": group, "fieldChanges": True, "filterChanges": True}})

    def header(self, title, district=True, single=False):
        self.text(None, f"Raj-Drishti  |  NP-NCD Dashboard - Rajasthan  |  {title}", "16pt", True, px=(0, 0, 820, 40))
        if district:
            self.slicer((830, 0, 220, 60), "District.District", "District",
                        group="DistrictSingle" if single else "District", single=single)
        self.add("card", None, {"Values": [{"queryRef": "Measures.Provisional note"}]}, px=(0, 40, 820, 30),
                 objects={"labels": [{"properties": {"fontSize": lit("9D"), "color": color("#8A4B00")}}],
                          "categoryLabels": [{"properties": {"show": lit("false")}}]})

    def section(self):
        rel = [{"source": self.names[a], "target": self.names[b], "type": 3} for a, b in self.no_filter]
        return {"config": json.dumps({"objects": {}, "relationships": rel}), "displayName": self.display, "displayOption": 2,
                "filters": "[]", "height": self.height, "name": self.name,
                "visualContainers": self.visuals, "width": 1280}


def pages():
    out = []
    # 1 Overview ---------------------------------------------------------------------------------
    p = Page("ReportSectionOverview", "Overview")
    p.header("Overview")
    p.card((0, 0, 4, 5), "Annual target 30+", "Annual target 30+", COLORS["target"])
    p.text((4, 0, 10, 1), "Hypertension", "11pt", True)
    for i, (mm, lab, c) in enumerate([("HTN est. burden", "Est. burden", "burden"), ("% HTN screening", "% Screening", "screen"),
                                      ("% HTN treatment", "% Treatment", "treat"), ("% HTN follow-up", "% Follow up", "follow"),
                                      ("% BP control", "% Control", "control")]):
        p.card((4 + 2 * i, 1, 2, 4), mm, lab, COLORS[c])
    p.text((14, 0, 10, 1), "Diabetes", "11pt", True)
    for i, (mm, lab, c) in enumerate([("DM est. burden", "Est. burden", "burden"), ("% DM screening", "% Screening", "screen"),
                                      ("% DM treatment", "% Treatment", "treat"), ("% DM follow-up", "% Follow up", "follow"),
                                      ("% Glycaemic control", "% Control", "control")]):
        p.card((14 + 2 * i, 1, 2, 4), mm, lab, COLORS[c])
    for j, cancer in enumerate(["Oral", "Breast", "Cervical"]):
        x0 = 8 * j
        p.text((x0, 5, 8, 1), f"{cancer} cancer", "11pt", True)
        p.card((x0, 6, 3, 4), f"% {cancer} cancer screening", "% Screening", COLORS["screen"])
        p.card((x0 + 3, 6, 3, 4), f"% {cancer} cancer diagnosed", "% Diagnosed", COLORS["diag"])
        p.card((x0 + 6, 6, 2, 4), f"% {cancer} cancer treatment", "% Treatment", COLORS["control"])
    p.bar((0, 10, 16, 12), "District.District", ["Composite score %"], "Ranking - composite score", vtype="clusteredColumnChart")
    p.table((16, 10, 8, 12), ["District.District", "Measures.Composite score %"], "Composite score by district",
            order_by="District.District", desc=False)
    p.table((0, 22, 24, 14), ["District.District", "Measures.% HTN screening", "Measures.% HTN treatment",
                              "Measures.% HTN follow-up", "Measures.% BP control", "Measures.% DM screening",
                              "Measures.% DM treatment", "Measures.% DM follow-up", "Measures.% Glycaemic control",
                              "Measures.% Oral cancer screening", "Measures.% Breast cancer screening",
                              "Measures.% Cervical cancer screening", "Measures.Composite score %"],
            "District scorecard", order_by="Measures.Composite score %")
    p.line((0, 36, 24, 8), "KPI_Trend.Month", ["HTN % follow-up (trend)", "HTN % BP controlled (trend)",
           "DM % follow-up (trend)", "DM % Blood sugar controlled (trend)"],
           "Follow-up and control over time (needs two or more KPI snapshots)")
    out.append(p)

    # 2 Block ranking ------------------------------------------------------------------------------
    p = Page("ReportSectionRanking", "Block Ranking")
    p.header("Block Ranking", single=True)
    p.text((0, 0, 24, 1), "State: top and bottom 10  (bars = points as % of 20; district slicer does not apply here)", "11pt", True)
    p.add("clusteredBarChart", (0, 1, 6, 12), {"Category": [{"queryRef": "District.District", "active": True}],
          "Y": [{"queryRef": "Measures.Score % top 10 districts"}]}, title="Top 10 districts",
          order_by="Measures.Score % top 10 districts", objects={"labels": [{"properties": {"show": lit("true")}}]})
    p.add("clusteredBarChart", (6, 1, 6, 12), {"Category": [{"queryRef": "District.District", "active": True}],
          "Y": [{"queryRef": "Measures.Score % bottom 10 districts"}]}, title="Bottom 10 districts",
          order_by="Measures.Score % bottom 10 districts", objects={"labels": [{"properties": {"show": lit("true")}}]})
    p.add("clusteredBarChart", (12, 1, 6, 12), {"Category": [{"queryRef": "Block.BlockLabel", "active": True}],
          "Y": [{"queryRef": "Measures.Score % top 10 blocks"}]}, title="Top 10 blocks",
          order_by="Measures.Score % top 10 blocks", objects={"labels": [{"properties": {"show": lit("true")}}]})
    p.add("clusteredBarChart", (18, 1, 6, 12), {"Category": [{"queryRef": "Block.BlockLabel", "active": True}],
          "Y": [{"queryRef": "Measures.Score % bottom 10 blocks"}]}, title="Bottom 10 blocks",
          order_by="Measures.Score % bottom 10 blocks", objects={"labels": [{"properties": {"show": lit("true")}}]})
    slicer_idx = 1  # header: textbox 0, district slicer 1, note card 2
    p.no_filter += [(slicer_idx, i) for i in range(len(p.visuals) - 4, len(p.visuals))]
    p.text((0, 13, 24, 1), "Blocks in the selected district (pick one district at the top)", "11pt", True)
    p.table((0, 14, 9, 18), ["Measures.Block rank in district", "Measures.Block rank in state", "Block.Block",
                             "Measures.Points"], "Block ranking", order_by="Measures.Total score")
    p.bar((9, 14, 15, 18), "Block.Block", ["Score %"], "Total score by block")
    p.matrix((0, 32, 24, 14), ["Block.Block"], ["Bands.Indicator"], ["Measures.Indicator %"], "Indicator values by block (%)")
    p.matrix((0, 46, 24, 14), ["Block.Block"], ["Bands.Indicator"], ["Measures.Indicator points"], "Points by indicator (0 to 5)")
    p.table((0, 60, 24, 10), ["Block.Block", "Measures.# Flags", "Measures.Check 1 Diagnosed = under treatment",
                              "Measures.Check 2 Under treatment > diagnosed", "Measures.Check 7 Achievement > 150%"],
            "Source checks for this district's blocks", order_by="Measures.# Flags")
    out.append(p)

    # 3/4 Hypertension, Diabetes -------------------------------------------------------------------
    for dis, name in (("HTN", "Hypertension"), ("DM", "Diabetes")):
        d = dis.lower()
        tr, fu, ct = (("% HTN treatment", "% HTN follow-up", "% BP control") if dis == "HTN"
                      else ("% DM treatment", "% DM follow-up", "% Glycaemic control"))
        p = Page(f"ReportSection{name}", name)
        p.header(name)
        p.bar((0, 0, 12, 26), "District.District", [f"% {dis} screened of enrolled 30+"], f"{dis} screened, % of enrolled 30+ (cumulative)")
        p.bar((12, 0, 12, 26), "District.District", [tr], f"{dis} under treatment, % of estimated cases")
        p.bar((0, 26, 12, 26), "District.District", [fu], f"{dis} follow-up in last 3 months, % of under treatment")
        p.bar((12, 26, 12, 26), "District.District", [ct], f"{dis} control, % of under treatment")
        p.table((0, 52, 24, 14), ["Block.District", "Block.Block", "Measures.Pop 30+", f"Measures.Screened {dis} (FY)",
                                  f"Measures._diagnosed_{d}", f"Measures._under_treatment_{d}", f"Measures._followup_{d}",
                                  f"Measures._control_{d}", f"Measures.{tr}", f"Measures.{fu}", f"Measures.{ct}"],
                f"{dis} by block", order_by="Block.District", desc=False)
        out.append(p)

    # 5/6 HEARTS360 --------------------------------------------------------------------------------
    for dis, ctl in (("HTN", "BP controlled"), ("DM", "Blood sugar controlled")):
        p = Page(f"ReportSectionH360{dis}", f"HEARTS360 {'Hypertension' if dis == 'HTN' else 'Diabetes'}")
        p.header(f"HEARTS360 {'Hypertension' if dis == 'HTN' else 'Diabetes'}")
        p.text((0, 0, 24, 1), "Overview indicators", "11pt", True)
        p.line((0, 1, 12, 10), "KPI_Trend.Month", [f"{dis} {ctl} (trend)"],
               "Patients protected from heart attacks and strokes with world-class treatment" if dis == "HTN"
               else "Patients with blood sugar controlled")
        p.add("clusteredColumnChart", (12, 1, 12, 10), {"Category": [{"queryRef": f"Stage.{dis}", "active": True}],
              "Y": [{"queryRef": f"Measures.{dis} Treatment cascade"}]},
              title=f"{'Hypertension' if dis == 'HTN' else 'Diabetes'} treatment cascade",
              order_by=f"Stage.{dis}", desc=False, objects={"labels": [{"properties": {"show": lit("true")}}]})
        p.text((0, 11, 24, 1), "Program management indicators", "11pt", True)
        p.line((0, 12, 8, 10), "KPI_Trend.Month", [f"{dis} % {ctl} (trend)"], f"% {ctl} at latest visit in past 3 months")
        p.line((8, 12, 8, 10), "KPI_Trend.Month", [f"{dis} % Not controlled (trend)"], "% Not controlled at latest visit in past 3 months")
        p.line((16, 12, 8, 10), "KPI_Trend.Month", [f"{dis} % No visit (trend)"], "% No visit in past 3 months")
        for i, (mm, lab, c) in enumerate([(f"{dis} % {ctl}", f"% {ctl}", "control"), (f"{dis} # {ctl}", f"# {ctl}", "control"),
                                          (f"{dis} % Not controlled", "% Not controlled", "follow"),
                                          (f"{dis} # Not controlled", "# Not controlled", "follow"),
                                          (f"{dis} % No visit", "% No visit", "neutral"), (f"{dis} # No visit", "# No visit", "neutral")]):
            p.card((4 * i, 22, 4, 3), mm, lab, COLORS[c])
        p.line((0, 25, 16, 8), "KPI_Trend.Month", [f"{dis} - Cumulative registrations", f"{dis} - Patients under care",
                                                   f"{dis} - Monthly registrations"], f"Patients under care & registrations ({dis})")
        p.text((16, 25, 8, 8), "% 12 month lost to follow-up\nNot available from the NCD portal extract. It counts patients "
               "with no visit in the past 12 months, which needs each patient's last visit date; the portal extract is "
               "aggregated by village.", "10pt")
        p.text((0, 33, 24, 1), "Sub-region comparison", "11pt", True)
        d = dis.lower()
        p.table((0, 34, 24, 12), ["Block.District", "Block.Block", f"Measures.{dis} # Registered", f"Measures.{dis} # Under care",
                                  f"Measures.{dis} % {ctl}", f"Measures.{dis} % Not controlled", f"Measures.{dis} % No visit",
                                  f"Measures.% {dis} screened of enrolled 30+"], "Compare sub-regions",
                order_by="Block.District", desc=False)
        p.bar((0, 46, 24, 24), "District.District", [f"{dis} % {ctl}", f"{dis} % Not controlled", f"{dis} % No visit"],
              "Treatment outcomes by district", vtype="hundredPercentStackedBarChart")
        p.text((0, 70, 24, 1), "Screening and registration", "11pt", True)
        p.card((0, 71, 8, 4), f"_screened_{d}", "Screened in the community (CBAC)", COLORS["screen"])
        p.card((8, 71, 8, 4), f"% {dis} screened of enrolled 30+", "% of enrolled 30+ screened", COLORS["screen"])
        p.card((16, 71, 8, 4), f"{dis} Registered not under treatment", "Registered, not under treatment", COLORS["diag"])
        for i, (mm, lab) in enumerate([(f"{dis} Population not yet under treatment", "Population not yet under treatment"),
                                       (f"{dis} Cumulative screening target due", "Cumulative screening target due"),
                                       (f"{dis} Adults screened (FYTD)", "Adults screened (FYTD)"),
                                       (f"{dis} Screening gap", "Screening gap"),
                                       (f"{dis} Diagnosed and treatment initiated (FYTD)", "Diagnosed and treatment initiated (FYTD)")]):
            p.card((5 * i if i < 4 else 20, 75, 5 if i < 4 else 4, 4), mm, lab, COLORS["target"])
        series = [mm for f_, mm, _, _ in MEASURES if f_ == f"HEARTS360\\{dis}\\Cascade"]
        p.add("stackedBarChart", (0, 79, 24, 14), {"Category": [{"queryRef": "Pillar.Pillar", "active": True}],
              "Y": [{"queryRef": f"Measures.{s}"} for s in series]}, title="Annual screening cascade",
              order_by="Pillar.Pillar", desc=False)
        y = 93
        if dis == "DM":
            p.card((0, 93, 12, 4), "Patients with both hypertension and diabetes", "Patients with both hypertension and diabetes",
                   COLORS["diag"])
            p.card((12, 93, 12, 4), "% of registered DM patients who also have HTN",
                   "% of registered diabetes patients who also have hypertension", COLORS["diag"])
            y = 97
        gaps = HTN_GAPS if dis == "HTN" else DM_GAPS
        p.text((0, y, 24, 1), "Not available from the NCD portal extract", "11pt", True)
        p.text((0, y + 1, 24, 7), gaps, "10pt")
        out.append(p)

    # 7 Drill-down ---------------------------------------------------------------------------------
    p = Page("ReportSectionDrill", "Drill-down")
    p.header("Drill-down")
    p.slicer((0, 75, 300, 60), "Block.Block", "Block", group="Block")
    p.slicer((310, 75, 300, 60), "KPI_Village.PHC", "PHC", group="PHC")
    p.slicer((620, 75, 300, 60), "KPI_Village.Subcenter", "Subcenter", group="Subcenter")
    p.table((0, 3, 24, 14), ["KPI_Village.District", "KPI_Village.Block", "KPI_Village.PHC", "KPI_Village.Subcenter",
                             "Measures._enrolled", "Measures._enrolled_over_30", "Measures._screened_htn",
                             "Measures._under_treatment_htn", "Measures.% HTN follow-up", "Measures.% BP control",
                             "Measures._screened_dm", "Measures._under_treatment_dm", "Measures.% DM follow-up",
                             "Measures.% Glycaemic control"], "Subcenter summary", order_by="KPI_Village.District", desc=False)
    p.table((0, 17, 24, 16), ["KPI_Village.District", "KPI_Village.Block", "KPI_Village.PHC", "KPI_Village.Subcenter",
                              "KPI_Village.Village", "KPI_Village.enrolled", "KPI_Village.enrolled_over_30", "KPI_Village.cbac",
                              "KPI_Village.screened_htn", "KPI_Village.diagnosed_htn", "KPI_Village.under_treatment_htn",
                              "KPI_Village.followup_htn", "KPI_Village.control_htn", "KPI_Village.screened_dm",
                              "KPI_Village.diagnosed_dm", "KPI_Village.under_treatment_dm", "KPI_Village.followup_dm",
                              "KPI_Village.control_dm"], "Village detail (sorted by enrolment)",
            order_by="KPI_Village.enrolled")
    out.append(p)

    # 8 Data quality --------------------------------------------------------------------------------
    p = Page("ReportSectionQuality", "Data Quality")
    p.header("Data Quality", district=False)
    p.table((0, 0, 24, 8), ["Bands.IndicatorNo", "Bands.Indicator", "Measures.# Blocks with a value", "Measures.# Blocks",
                            "Bands.Basis"], "Indicator completeness and basis", order_by="Bands.IndicatorNo", desc=False)
    p.table((0, 8, 24, 4), ["Measures.# Blocks Diagnosed = under treatment", "Measures.# Blocks Under treatment > diagnosed",
                            "Measures.# Blocks Achievement > 150%", "Measures.# Blocks with any flag", "Measures.# Blocks"],
            "Blocks flagged by each source check")
    p.table((0, 12, 24, 12), ["Block.District", "Block.Block", "Measures.# Flags", "Measures.Check 1 Diagnosed = under treatment",
                              "Measures.Check 2 Under treatment > diagnosed", "Measures.Check 7 Achievement > 150%"],
            "Flagged blocks", order_by="Measures.# Flags")
    p.text((0, 24, 24, 3), "Checks 3 to 6 (MO / CHO activity, ABHA) need the SHC / PHC activity and ABHA files, which this "
           "Power BI version does not load yet. The Grafana package shows them when those files are loaded.", "10pt")
    out.append(p)

    # 9 Data loaded ---------------------------------------------------------------------------------
    p = Page("ReportSectionLoaded", "Data Loaded")
    p.header("Data Loaded", district=False)
    p.table((0, 0, 24, 14), ["Files.Report", "Files.Name", "Files.AsOf", "Files.AsOfSource", "Files.Used", "Files.Status",
                             "Files.Date modified"], "Files found in the data folder", order_by="Files.Report", desc=False)
    p.text((0, 14, 24, 6), "How to add a month: download the KPI extract, HTN_FY and DM_FY reports from the NCD portal, keep the "
           "date in the file name (e.g. 'HTN_FY till 30 Nov 2026.xlsx'), drop them into the matching folder "
           "(1 KPI extract, 2 HTN FY report, 3 DM FY report) and press Refresh. Old files can stay: the latest date is used, and "
           "one KPI extract per month feeds the trend charts.", "10pt")
    out.append(p)
    return out


HTN_GAPS = ("The portal extract is aggregated by village, with no visit dates or patient records, so these toolkit indicators "
            "need another source:\n- 12-month lost to follow-up: needs each patient's last visit date.\n- Monthly new "
            "registrations: shown above as registrations since the previous extract, once two or more extracts are loaded.\n"
            "- Opportunistic (OPD) screening: the portal counts community CBAC screening, shown above instead.\n- Quarterly "
            "cohort reports: needs each patient's registration date.\n- Overdue patients, calls and return to care: needs "
            "appointment and call records.\n- Anti-hypertensive drug stock and BP device availability: needs facility stock reports.")
DM_GAPS = ("The portal extract is aggregated by village and records only whether blood sugar is controlled, so these toolkit "
           "indicators need another source:\n- BP control (<140/90 and <130/80) in patients with diabetes: needs BP readings "
           "for diabetes patients.\n- Statins prescribed to patients with diabetes aged 40+: needs prescriptions.\n- Blood sugar "
           "bands (FBS 126-199 / >=200 mg/dL, HbA1c 7-8.9% / >=9%): the portal gives controlled yes/no only, so not controlled "
           "is one bar instead of two.\n- 12-month lost to follow-up and quarterly cohorts: needs patient-level visit and "
           "registration dates.\n- Diabetes drug stock, glucometer and HbA1c test availability: needs facility stock reports.")


def build_report():
    if os.path.isdir(RP):
        shutil.rmtree(RP)
    write(os.path.join(RP, "definition.pbir"), json.dumps(
        {"version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}}, indent=2) + "\n")
    cfg = {"version": "5.43", "themeCollection": {}, "activeSectionIndex": 0, "linguisticSchemaSyncVersion": 0,
           "objects": {"outspacePane": [{"properties": {"expanded": lit("false")}}]}}
    report = {"config": json.dumps(cfg), "layoutOptimization": 0, "resourcePackages": [],
              "sections": [pg.section() for pg in pages()]}
    write(os.path.join(RP, "report.json"), json.dumps(report, indent=2) + "\n")


def platform(folder, kind):
    """.platform file so a Fabric workspace connected to this Git repo recognises the item (browser-only route)."""
    write(os.path.join(folder, ".platform"), json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": kind, "displayName": NAME},
        "config": {"version": "2.0", "logicalId": str(uuid.uuid5(uuid.NAMESPACE_URL, f"npncd/{kind}"))}}, indent=2) + "\n")


def build_pbip():
    platform(SM, "SemanticModel")
    platform(RP, "Report")
    write(os.path.join(ROOT, f"{NAME}.pbip"), json.dumps(
        {"version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
         "settings": {"enableAutoRecovery": True}}, indent=2) + "\n")
    write(os.path.join(ROOT, ".gitignore"), "**/.pbi/localSettings.json\n**/.pbi/cache.abf\n__pycache__/\n")


if __name__ == "__main__":
    build_model()
    build_report()
    build_pbip()
    print(f"wrote {NAME}.pbip: {len(TABLES)} tables, {len(MEASURES)} measures, {len(pages())} pages")
