-- Read-only questions against the local decision database, data/state.db.
-- This is not the CRM and it does not change accounts.
-- sqlite3 data/state.db < queries/ledger.sql

SELECT status, COUNT(*) AS proposals
FROM proposals
GROUP BY status
ORDER BY status;

SELECT action, COUNT(*) AS decisions
FROM decisions
GROUP BY action
ORDER BY action;

SELECT proposal_key, action, note, created_at
FROM decisions
ORDER BY id;
