# Assisted query conversion

knowledge folder + ERP query -> `prepare` -> questions and drafting request -> draft ->
`check` -> engineer verifies -> final query.

Confidence describes the table mapping only. `check` confirms table names and
`alias.column` names; it does not check unqualified columns, joins, filters or results.
Drafting is manual for now: give `var/assist/prompt.md` to an approved AI assistant.
