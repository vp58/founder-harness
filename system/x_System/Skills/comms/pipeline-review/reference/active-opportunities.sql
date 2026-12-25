-- Historical reporting only. Use the active CRM for current pipeline data.
-- Active Opportunities using native SQL in Metabase.
-- Native SQL can avoid failures caused by stale schema metadata.
-- Select only the columns needed from each joined table
-- to avoid references to dropped fields. Run via Metabase POST /api/dataset with type native.
-- Verify completion and check the result count against the source.
SELECT o.SALESFORCE_OWNER_NAME, o.NAME, o.AMOUNT, o.STAGE, o.TYPE, o.SEAT_COUNT, o.FIRST_CALL_ATTENDED, o.CREATED_AT, o.OPPORTUNITY_AGE, org.NUM_EMPLOYEES, a.PRIMARY_USE_CASE, a.NAME AS ACCOUNT_NAME
FROM ANALYTICS.DIM_OPPORTUNITIES o
LEFT JOIN ANALYTICS.DIM_ORGANIZATIONS org ON o.ORGANIZATION_ID = org.ORGANIZATION_ID
LEFT JOIN ANALYTICS.STG_SALESFORCE__ACCOUNTS a ON o.SALESFORCE_ACCOUNT_ID = a.SALESFORCE_ACCOUNT_ID
WHERE o.STAGE NOT IN ('Closed Lost','Closed Won','No Show - passed to SDR','Unqualified - Pass to CS')
  AND o.AMOUNT IS NOT NULL
  AND o.TYPE IN ('New Business','Expansion','Sales Contract','Independent','Re-Up')
ORDER BY o.AMOUNT DESC
