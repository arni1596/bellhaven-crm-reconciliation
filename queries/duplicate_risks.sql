-- Same normalized street, city, and state is a shared location, not automatically a duplicate.
-- A CHOW link, a recorded duplicate pointer, and an active unexplained cluster are different outcomes.

WITH located AS (
    SELECT
        account_id,
        name,
        status,
        location_key,
        parent_id,
        chow_current_account,
        duplicate_of_account,
        COUNT(*) OVER (PARTITION BY location_key) AS accounts_at_location
    FROM accounts
    WHERE snapshot = 'after'
        AND COALESCE(location_key, '') <> ''
        AND location_key NOT LIKE '|%'
),
shared AS (
    SELECT location_key
    FROM located
    GROUP BY location_key
    HAVING COUNT(DISTINCT account_id) > 1
)
SELECT
    s.location_key,
    s.account_id,
    s.name,
    s.status,
    s.accounts_at_location,
    CASE
        WHEN s.account_id = s.chow_current_account THEN 'self_chow'
        WHEN s.account_id = s.duplicate_of_account THEN 'self_duplicate'
        WHEN COALESCE(s.chow_current_account, '') <> '' THEN 'valid_chow_pair'
        WHEN EXISTS (
            SELECT 1
            FROM located other
            WHERE other.location_key = s.location_key
                AND other.chow_current_account = s.account_id
        ) THEN 'valid_chow_pair'
        WHEN COALESCE(s.duplicate_of_account, '') <> '' THEN 'recorded_duplicate'
        WHEN EXISTS (
            SELECT 1
            FROM located other
            WHERE other.location_key = s.location_key
                AND other.duplicate_of_account = s.account_id
        ) THEN 'recorded_survivor'
        WHEN s.status = 'Needs Review' OR EXISTS (
            SELECT 1
            FROM located other
            WHERE other.location_key = s.location_key
                AND other.status = 'Needs Review'
        ) THEN 'human_review'
        WHEN s.status = 'Active' THEN 'active_ambiguous'
        ELSE 'human_review'
    END AS pair_class
FROM located s
INNER JOIN shared
    ON shared.location_key = s.location_key
ORDER BY s.location_key, s.account_id;

-- A self-link can exist without a second account at the address, so it is not
-- limited to the shared-location query above.
SELECT
    account_id,
    name,
    CASE
        WHEN account_id = duplicate_of_account THEN 'self_duplicate'
        WHEN account_id = chow_current_account THEN 'self_chow'
    END AS pair_class
FROM accounts
WHERE snapshot = 'after'
    AND (
        account_id = duplicate_of_account
        OR account_id = chow_current_account
    )
ORDER BY account_id;
