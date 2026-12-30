# QlikView conversion and reconciliation

## QlikView
Inputs: the exported load script (.qvs) and a `name,expression` CSV of measures.
The .qvw file itself is not read.

Supported: CSV `LOAD` with renames and simple `WHERE`; Sum, Avg, Min, Max, Count,
If, Len, Upper, Lower, Abs, Year, Round; literal set analysis (marked partial).

Not supported: joins, resident loads, variables, Aggr, TOTAL, other functions.
These are listed in `var/powerbi/review.md`. Nothing has been checked in Power BI;
compare each measure with QlikView before approval.

## Reconciliation
Compares rows, nulls, distinct values and numeric sums per approved column.
It assumes both tables are in one database and that the target was empty before loading.
It does not compare individual rows, so equal statistics do not prove equal data.
