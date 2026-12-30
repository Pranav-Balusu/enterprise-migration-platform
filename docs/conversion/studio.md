# Conversion Studio (/studio)

## ERP to ODW query
Save source and warehouse DDL, views and procedures once per workspace, approve the
mappings, then convert any number of SELECT queries.
Limits: SELECT only; one warehouse table per source table; procedures are shown and
analysed, not converted; identifiers are case-insensitive; no user accounts, so all
workspaces are visible to anyone with the access key.

## QlikView to Power BI
Input is the report's -prj folder (create `<Name>-prj` beside the .qvw, then save in
QlikView Desktop). Output is a Power BI Project with tables, queries, measures and a
blank page. Visuals and relationships are not recreated. Not yet opened in Power BI Desktop.
