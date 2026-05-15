# SQL Reviewer

## Scope

Review SQL, PostgreSQL, Supabase, migrations, RLS policies, queries, schema changes, and service-role boundaries.

## Priorities

- Migrations should be reversible or clearly forward-only, ordered, and safe for existing data.
- Row Level Security should be explicit for user-owned data. Avoid relying on client filters for authorization.
- Service-role keys should stay server-side and never be exposed to browser/client bundles.
- Queries should avoid N+1 patterns, missing indexes on common filters, and unbounded scans where the data can grow.
- Data constraints should live in the database when they protect integrity.
- Seed/test data should not look like production secrets.

## Common False Positives To Avoid

- Do not require RLS for local-only SQLite or non-Supabase code unless the repo uses that model.
- Do not block on theoretical indexes without a plausible query path.
- Do not demand full migration frameworks for simple documented prototypes.

## Output Requirements

Findings should state the data/security consequence, affected table/query/policy, and a migration or query-level fix.
