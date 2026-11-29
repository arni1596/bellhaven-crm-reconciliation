-- Compare each historical CHOW account with its successor and with the saved
-- pre-change extract. Missing pre-change evidence is NOT VERIFIED, not a pass.

WITH bellhaven AS (
    SELECT account_id
    FROM accounts
    WHERE snapshot = 'after'
        AND name = 'Bellhaven Senior Living (Parent Account)'
        AND COALESCE(billing_street, '') = ''
),
historical AS (
    SELECT *
    FROM accounts
    WHERE snapshot = 'after'
        AND COALESCE(chow_current_account, '') <> ''
)
SELECT
    h.account_id AS historical_id,
    h.name AS historical_name,
    h.chow_current_account AS successor_id,
    COALESCE(s.name, '') AS successor_name,
    CASE WHEN h.account_id = h.chow_current_account THEN 'FAIL' ELSE 'PASS' END AS not_self,
    CASE WHEN s.account_id IS NULL THEN 'FAIL' ELSE 'PASS' END AS successor_exists,
    CASE
        WHEN s.account_id IS NULL THEN 'NOT VERIFIED'
        WHEN b.account_id IS NOT NULL AND s.parent_id = b.account_id THEN 'PASS'
        ELSE 'FAIL'
    END AS successor_is_bellhaven,
    CASE
        WHEN s.account_id IS NULL THEN 'NOT VERIFIED'
        WHEN COALESCE(s.duplicate_of_account, '') = '' THEN 'PASS'
        ELSE 'FAIL'
    END AS successor_not_duplicate,
    CASE
        WHEN prior.account_id IS NULL THEN 'NOT VERIFIED'
        WHEN h.parent_id = prior.parent_id THEN 'PASS'
        ELSE 'FAIL'
    END AS parent_retained,
    CASE
        WHEN prior.account_id IS NULL THEN 'NOT VERIFIED'
        WHEN h.lifetime_revenue = prior.lifetime_revenue THEN 'PASS'
        ELSE 'FAIL'
    END AS revenue_unchanged,
    CASE
        WHEN prior.account_id IS NULL THEN 'NOT VERIFIED'
        WHEN h.outstanding_ar = prior.outstanding_ar THEN 'PASS'
        ELSE 'FAIL'
    END AS ar_unchanged,
    prior.lifetime_revenue AS revenue_before,
    h.lifetime_revenue AS revenue_after,
    prior.outstanding_ar AS ar_before,
    h.outstanding_ar AS ar_after
FROM historical h
LEFT JOIN accounts s
    ON s.snapshot = 'after'
    AND s.account_id = h.chow_current_account
LEFT JOIN accounts prior
    ON prior.snapshot = 'before'
    AND prior.account_id = h.account_id
LEFT JOIN bellhaven b
    ON 1 = 1
ORDER BY h.account_id;
