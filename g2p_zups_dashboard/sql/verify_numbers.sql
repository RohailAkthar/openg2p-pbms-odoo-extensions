-- ZUPS dashboard: queries to check the numbers in a database.
-- READ ONLY. Run them in psql, ideally on a read replica or staging copy:
--     BEGIN READ ONLY;  SET statement_timeout = '30s';  ...queries...  ROLLBACK;
-- Compare each result with what the dashboard (and the old dashboards) show.

-- =====================================================================
-- PART A. Run in the SOCIAL REGISTRY database
-- =====================================================================

-- A1. The population the dashboard counts (individual registrants, not groups, not archived).
--     "All statuses" total on the dashboard must equal this. The old registry dashboard
--     total should match too (33,565 on the screenshots).
SELECT COUNT(*) AS all_statuses_total
FROM res_partner p
WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE;

-- A2. Status tiles. The four numbers must add up to A1. A NULL or empty status counts as active.
SELECT COALESCE(NULLIF(p.status, ''), 'active') AS status, COUNT(*) AS n
FROM res_partner p
WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE
GROUP BY 1 ORDER BY 1;
--  Any status other than active / Suspended / Deceased / Inactive (spelling or case) is a problem:
--  the dashboard lowercases the value, but an unknown value shows up in no tile.

-- A3. Region chart and map labels, for ACTIVE pensioners (the dashboard default).
SELECT COALESCE(r.name, 'Unknown') AS region, COUNT(*) AS n
FROM res_partner p
LEFT JOIN g2p_region r ON p.region = r.id
WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE
  AND LOWER(COALESCE(NULLIF(p.status, ''), 'active')) = 'active'
GROUP BY 1 ORDER BY 1;

-- A4. Region + district (district labels on the map; the "District" filter).
SELECT COALESCE(r.name, 'Unknown') AS region, COALESCE(d.name, 'Unknown') AS district, COUNT(*) AS n
FROM res_partner p
LEFT JOIN g2p_region r ON p.region = r.id
LEFT JOIN g2p_district d ON p.district = d.id
WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE
  AND LOWER(COALESCE(NULLIF(p.status, ''), 'active')) = 'active'
GROUP BY 1, 2 ORDER BY 1, 2;

-- A5. Gender split (active).
SELECT CASE WHEN LOWER(COALESCE(p.gender, '')) IN ('male', 'female') THEN LOWER(p.gender) ELSE 'unknown' END AS gender,
       COUNT(*) AS n
FROM res_partner p
WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE
  AND LOWER(COALESCE(NULLIF(p.status, ''), 'active')) = 'active'
GROUP BY 1 ORDER BY 1;

-- A6. Age groups (active). Age in whole years today.
WITH a AS (
  SELECT CASE WHEN p.birthdate IS NULL THEN NULL
              ELSE EXTRACT(YEAR FROM age(current_date, p.birthdate))::int END AS age_val
  FROM res_partner p
  WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE
    AND LOWER(COALESCE(NULLIF(p.status, ''), 'active')) = 'active')
SELECT CASE WHEN age_val IS NULL THEN 'unknown' WHEN age_val < 70 THEN 'under 70'
            WHEN age_val <= 75 THEN '70-75' WHEN age_val <= 80 THEN '76-80' WHEN age_val <= 85 THEN '81-85'
            WHEN age_val <= 90 THEN '86-90' WHEN age_val <= 95 THEN '91-95' WHEN age_val <= 100 THEN '96-100'
            ELSE '101+' END AS age_group, COUNT(*) AS n
FROM a GROUP BY 1 ORDER BY 1;

-- A7. A combined filter, to test against the dashboard: region + gender + age group + status.
--     Change the values and compare with the dashboard total when you select the same filters.
SELECT COUNT(*) AS filtered_total
FROM res_partner p
JOIN g2p_region r ON p.region = r.id
WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE
  AND LOWER(COALESCE(NULLIF(p.status, ''), 'active')) = 'active'
  AND r.name = 'Kaskazini Pemba'
  AND LOWER(p.gender) = 'female'
  AND EXTRACT(YEAR FROM age(current_date, p.birthdate))::int BETWEEN 76 AND 80;

-- A8. Data quality checks (these explain gaps between the region numbers and the district numbers).
SELECT COUNT(*) FILTER (WHERE p.region IS NULL)    AS no_region,
       COUNT(*) FILTER (WHERE p.district IS NULL)  AS no_district,
       COUNT(*) FILTER (WHERE p.birthdate IS NULL) AS no_birthdate,
       COUNT(*) FILTER (WHERE p.gender IS NULL OR p.gender = '') AS no_gender,
       COUNT(*) FILTER (WHERE p.pensioner_id IS NULL) AS no_pensioner_id
FROM res_partner p
WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE;

-- A9. Districts that sit under the wrong region (a district whose parent region differs).
SELECT r.name AS recorded_region, d.name AS district, pr.name AS district_belongs_to, COUNT(*) AS n
FROM res_partner p
JOIN g2p_district d ON p.district = d.id
JOIN g2p_region pr ON d.province_id = pr.id
LEFT JOIN g2p_region r ON p.region = r.id
WHERE p.is_registrant = TRUE AND COALESCE(p.is_group, FALSE) = FALSE AND p.active = TRUE
  AND p.region IS DISTINCT FROM d.province_id
GROUP BY 1, 2, 3 ORDER BY n DESC;

-- A10. Duplicate pensioner_id (the beneficiary side counts one row per pensioner_id).
SELECT pensioner_id, COUNT(*) FROM res_partner
WHERE pensioner_id IS NOT NULL GROUP BY 1 HAVING COUNT(*) > 1 LIMIT 20;

-- A11. Map shapes: which regions and districts have a shape (a region with none cannot be zoomed on the map).
SELECT 'region' AS kind, r.name, r.geojson_feature IS NOT NULL AS has_shape FROM g2p_region r
UNION ALL
SELECT 'district', d.name, d.geojson_feature IS NOT NULL FROM g2p_district d
ORDER BY 1, 2;

-- =====================================================================
-- PART B. Run in the PBMS ODOO database (the one Odoo itself uses)
-- =====================================================================

-- B1. Lists used for "enrolled" (no month chosen): approved final enrolment lists.
SELECT l.program_id, COUNT(*) AS lists
FROM g2p_beneficiary_list l
WHERE l.list_stage = 'enrollment' AND l.list_workflow_status = 'approved_final_enrolment'
GROUP BY 1;

-- B2. The list ids for step C1 (copy the result into C1).
SELECT l.beneficiary_list_id
FROM g2p_beneficiary_list l
WHERE l.list_stage = 'enrollment' AND l.list_workflow_status = 'approved_final_enrolment';
--   Add:  AND l.program_id = <id>   to test a program filter.

-- B3. The months (disbursement cycles) offered in the Month filter.
SELECT c.id, c.cycle_mnemonic, c.disbursement_schedule_date, c.program_id
FROM g2p_disbursement_cycle c
ORDER BY c.disbursement_schedule_date DESC NULLS LAST, c.id DESC LIMIT 60;

-- B4. Lists of one month: disbursement-stage lists of a cycle (use the cycle id from B3).
SELECT l.beneficiary_list_id
FROM g2p_beneficiary_list l
WHERE l.list_stage = 'disbursement' AND l.disbursement_cycle_id = 0;   -- <- put the cycle id here

-- =====================================================================
-- PART C. Run in the BG TASK database (bgtaskdb)
-- =====================================================================

-- C1. Enrolled count: distinct registrants in the lists from B2 (paste the ids inside the brackets).
SELECT COUNT(DISTINCT elem->>'registrant_id') AS enrolled
FROM beneficiary_list_details d,
     LATERAL jsonb_array_elements(d.registrant_details::jsonb) AS elem
WHERE d.beneficiary_list_id IN ('<paste ids from B2>');
--   This should equal "Enrolled beneficiaries" before the registry join drops people who are
--   not found in the registry (see C4).

-- C2. Total disbursed and budget allocated (no program or month filter).
SELECT SUM(total_disbursement_quantity) FILTER (WHERE disbursement_status = 'complete') AS total_disbursed,
       SUM(total_disbursement_quantity) AS budget_allocated
FROM disbursement_batch;
--   For one month or program, add:  WHERE beneficiary_list_id IN ('<ids from B4 or the program's disbursement lists>')

-- C3. Which key holds the amount in the entitlement (look at one row before trusting the amounts).
SELECT jsonb_pretty(elem) FROM beneficiary_list_details d,
     LATERAL jsonb_array_elements(d.registrant_details::jsonb) AS elem LIMIT 1;
--   The dashboard reads  elem->'entitlement'->><benefit code id>  when a program is chosen,
--   and  elem->>'amount'  when none is. If neither key exists, the amounts will be 0.

-- C4. Enrolled people missing from the registry: export the ids and look them up in the registry.
--     \copy (SELECT DISTINCT elem->>'registrant_id' FROM beneficiary_list_details d,
--            LATERAL jsonb_array_elements(d.registrant_details::jsonb) elem
--            WHERE d.beneficiary_list_id IN ('<ids>')) TO 'enrolled_ids.csv'
--   Then, in the registry database:
--     CREATE TEMP TABLE enrolled(pid text);  \copy enrolled FROM 'enrolled_ids.csv'
--     SELECT COUNT(*) AS in_registry FROM res_partner p WHERE p.pensioner_id IN (SELECT pid FROM enrolled);
--     SELECT COUNT(*) AS not_in_registry FROM enrolled e WHERE NOT EXISTS
--            (SELECT 1 FROM res_partner p WHERE p.pensioner_id = e.pid);
--   in_registry is the "Enrolled beneficiaries" number the dashboard shows.
