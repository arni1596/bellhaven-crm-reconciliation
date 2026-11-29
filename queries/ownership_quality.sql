-- A blank parent is missing. A parent id with no account row is invalid.
-- A Bellhaven-named facility under another company is reported only when it is
-- still active and is not the historical side of a CHOW link.

WITH bellhaven AS (
    SELECT account_id
    FROM accounts
    WHERE snapshot = 'after'
        AND name = 'Bellhaven Senior Living (Parent Account)'
        AND COALESCE(billing_street, '') = ''
),
facilities AS (
    SELECT *
    FROM accounts
    WHERE snapshot = 'after'
        AND COALESCE(billing_street, '') <> ''
)
SELECT
    f.account_id,
    f.name,
    COALESCE(NULLIF(f.parent_id, ''), '(none)') AS parent_id,
    COALESCE(p.name, '') AS parent_name,
    CASE
        WHEN COALESCE(f.parent_id, '') = '' THEN 'missing_parent'
        WHEN p.account_id IS NULL THEN 'invalid_parent_reference'
        ELSE 'linked'
    END AS parent_check
FROM facilities f
LEFT JOIN accounts p
    ON p.snapshot = 'after'
    AND p.account_id = f.parent_id
WHERE COALESCE(f.parent_id, '') = ''
    OR p.account_id IS NULL
ORDER BY parent_check, f.account_id;

WITH bellhaven AS (
    SELECT account_id
    FROM accounts
    WHERE snapshot = 'after'
        AND name = 'Bellhaven Senior Living (Parent Account)'
        AND COALESCE(billing_street, '') = ''
)
SELECT
    f.account_id,
    f.name,
    f.status,
    COALESCE(p.name, '(none)') AS parent_name
FROM accounts f
LEFT JOIN accounts p
    ON p.snapshot = 'after'
    AND p.account_id = f.parent_id
LEFT JOIN bellhaven b
    ON b.account_id = f.parent_id
WHERE f.snapshot = 'after'
    AND f.name LIKE 'Bellhaven %'
    AND f.name <> 'Bellhaven Senior Living (Parent Account)'
    AND f.status = 'Active'
    AND COALESCE(f.chow_current_account, '') = ''
    AND b.account_id IS NULL
ORDER BY f.account_id;
