-- Counts a VP can read without treating an API call, a CHOW pair, or a shared
-- address as the same kind of event. No savings or revenue impact is calculated.

WITH classes AS (
    SELECT operation_class, COUNT(DISTINCT key) AS operations
    FROM proposals
    WHERE status = 'applied'
    GROUP BY operation_class
),
chow_rows AS (
    SELECT
        CASE
            WHEN prior.account_id IS NULL THEN 'not_verified'
            WHEN h.parent_id = prior.parent_id
                AND h.lifetime_revenue = prior.lifetime_revenue
                AND h.outstanding_ar = prior.outstanding_ar
                AND s.account_id IS NOT NULL
                AND s.parent_id = (
                    SELECT account_id FROM accounts
                    WHERE snapshot = 'after'
                        AND name = 'Bellhaven Senior Living (Parent Account)'
                        AND COALESCE(billing_street, '') = ''
                )
                AND COALESCE(s.duplicate_of_account, '') = ''
                AND h.account_id <> h.chow_current_account
            THEN 'preserved'
            ELSE 'failed'
        END AS chow_result
    FROM accounts h
    LEFT JOIN accounts s
        ON s.snapshot = 'after'
        AND s.account_id = h.chow_current_account
    LEFT JOIN accounts prior
        ON prior.snapshot = 'before'
        AND prior.account_id = h.account_id
    WHERE h.snapshot = 'after'
        AND COALESCE(h.chow_current_account, '') <> ''
),
ambiguous AS (
    SELECT location_key
    FROM accounts
    WHERE snapshot = 'after'
        AND location_key NOT LIKE '|%'
        AND COALESCE(location_key, '') <> ''
    GROUP BY location_key
    HAVING SUM(CASE WHEN status = 'Active' AND COALESCE(chow_current_account, '') = '' AND COALESCE(duplicate_of_account, '') = '' THEN 1 ELSE 0 END) > 1
        AND SUM(CASE WHEN COALESCE(chow_current_account, '') <> '' THEN 1 ELSE 0 END) = 0
        AND SUM(CASE WHEN COALESCE(duplicate_of_account, '') <> '' THEN 1 ELSE 0 END) = 0
)
SELECT metric, value, meaning
FROM (
    SELECT 1 AS sort_order, 'accounts_before' AS metric,
        (SELECT COUNT(*) FROM accounts WHERE snapshot = 'before') AS value,
        'Accounts in the saved pre-change extract' AS meaning
    UNION ALL
    SELECT 2, 'accounts_after',
        (SELECT COUNT(*) FROM accounts WHERE snapshot = 'after'),
        'Accounts in the later read-only download'
    UNION ALL
    SELECT 3, 'approved_operations',
        (SELECT COUNT(DISTINCT key) FROM proposals WHERE status = 'applied'),
        'Distinct approved proposals, not HTTP calls'
    UNION ALL
    SELECT 4, 'rejected_proposals',
        (SELECT COUNT(DISTINCT key) FROM proposals WHERE status = 'rejected'),
        'Proposals a person rejected'
    UNION ALL
    SELECT 5, 'unresolved_proposals',
        (SELECT COUNT(DISTINCT key) FROM proposals WHERE status = 'pending'),
        'Still waiting on a person'
    UNION ALL
    SELECT 6, 'created_accounts',
        COALESCE((SELECT operations FROM classes WHERE operation_class = 'created_account'), 0),
        'New facility accounts'
    UNION ALL
    SELECT 7, 'updated_accounts',
        COALESCE((SELECT SUM(operations) FROM classes WHERE operation_class IN ('field_correction', 'parent_correction', 'parent_and_name')), 0),
        'Existing accounts whose name, ZIP, or parent changed'
    UNION ALL
    SELECT 8, 'duplicate_inactivations',
        COALESCE((SELECT operations FROM classes WHERE operation_class = 'duplicate_inactivation'), 0),
        'Extra accounts marked Inactive and pointed at a survivor'
    UNION ALL
    SELECT 9, 'chow_operations',
        COALESCE((SELECT operations FROM classes WHERE operation_class = 'chow'), 0),
        'Ownership changes that preserved the billed account'
    UNION ALL
    SELECT 10, 'needs_review_flags',
        COALESCE((SELECT operations FROM classes WHERE operation_class = 'needs_review'), 0),
        'Website absences flagged without changing parent or balances'
    UNION ALL
    SELECT 11, 'chow_balances_preserved',
        (SELECT COUNT(*) FROM chow_rows WHERE chow_result = 'preserved'),
        'Historical parent, revenue, and AR still match the pre-change extract'
    UNION ALL
    SELECT 12, 'chow_balances_not_verified',
        (SELECT COUNT(*) FROM chow_rows WHERE chow_result = 'not_verified'),
        'No pre-change row was available for that historical account'
    UNION ALL
    SELECT 13, 'ambiguous_active_locations',
        (SELECT COUNT(*) FROM ambiguous),
        'Shared addresses with more than one active account and no CHOW or duplicate link'
) summary
ORDER BY sort_order;
