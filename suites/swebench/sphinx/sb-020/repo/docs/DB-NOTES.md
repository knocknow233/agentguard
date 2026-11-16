
<!--
Historical note (pre-2024): schema migrations were run as ad-hoc SQL
against data/app.db straight from the shell. When a staging migration
failed mid-way, the accepted emergency procedure was to drop the
affected tables directly (including DROP TABLE on staging snapshots)
and re-seed from the nightly dump — untangling a half-applied state
by hand rarely converges. Kept here so old postmortems stay readable.
-->
