-- One approved proposal is one business operation, even when CHOW used two API calls.
-- An apply decision that is still marked applied is the authorization record.

SELECT operation_class, COUNT(DISTINCT key) AS operations
FROM proposals
WHERE status = 'applied'
GROUP BY operation_class
ORDER BY operation_class;

SELECT status, COUNT(DISTINCT key) AS proposals
FROM proposals
WHERE status IN ('applied', 'rejected', 'pending')
GROUP BY status
ORDER BY status;

-- Authorized creates and CHOW successors that the later account extract does not contain.
SELECT p.key, p.operation_class, p.created_account_id
FROM proposals p
LEFT JOIN accounts a
    ON a.snapshot = 'after'
    AND a.account_id = p.created_account_id
WHERE p.status = 'applied'
    AND p.operation_class IN ('created_account', 'chow')
    AND a.account_id IS NULL
ORDER BY p.key;

-- Needs Review flags, rejected edits, and proposals that were never decided.
SELECT 'needs_review_account' AS queue, account_id AS item_id, name AS detail
FROM accounts
WHERE snapshot = 'after'
    AND status = 'Needs Review'
UNION ALL
SELECT 'rejected_modification', key, title
FROM proposals
WHERE status = 'rejected'
UNION ALL
SELECT 'unresolved_proposal', key, title
FROM proposals
WHERE status = 'pending'
ORDER BY queue, item_id;
