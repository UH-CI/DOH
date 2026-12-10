-- name: load_discharge_data_view_diag_su
SELECT
  de.record_id,
  dx.diagnosis as substance,
  de.patient_county as county, 
  '' as city,
  de.zip, 
  de.hawaii_residency,
  de.age_group, 
  de.sex, 
  de.race_ethnicity,
  de.year
FROM 
	adad_discharges_demographics de 
	LEFT JOIN adad_discharges_diagnosis dx
		ON de.record_id = dx.record_id
    -- Optional: if you only want substance diagnoses (not mental health) in the dropdown/bars,
    -- keep this condition in the ON clause, NOT the WHERE clause:
    AND dx.is_substance = 1
	WHERE de.is_substance_use = 1;


-- name: load_discharge_data_view_diag_mh
SELECT
  de.record_id,
  dx.diagnosis,
  de.patient_county as county, 
  '' as city,
  de.zip, 
  de.hawaii_residency,
  de.age_group, 
  de.sex, 
  de.race_ethnicity,
  de.year
FROM 
	adad_discharges_demographics de 
	LEFT JOIN adad_discharges_diagnosis dx
		ON de.record_id = dx.record_id
    AND dx.is_mental = 1
  WHERE de.is_mental_health = 1;


-- name: load_polysubstance_data
WITH dx AS (
  SELECT DISTINCT
    record_id,
    TRIM(diagnosis) AS substance
  FROM adad_discharges_diagnosis
  WHERE is_substance = 1
    AND diagnosis IS NOT NULL
    AND TRIM(diagnosis) <> ''
),
poly_ids AS (
  SELECT record_id
  FROM dx
  WHERE LOWER(substance) <> 'all drugs'
  GROUP BY record_id
  HAVING COUNT(DISTINCT substance) >= 2
)
SELECT
  de.record_id,
  dx.substance,
  de.patient_county AS county,
  '' AS city,
  de.zip,
  de.hawaii_residency,
  de.age_group,
  de.sex,
  de.race_ethnicity,
  de.year
FROM adad_discharges_demographics AS de
INNER JOIN poly_ids AS p
  ON p.record_id = de.record_id
INNER JOIN dx
  ON dx.record_id = de.record_id
WHERE de.is_substance_use = 1;


-- name: load_dose_data
SELECT
  de.record_id,
  dx.diagnosis as substance,
  de.patient_county as county, 
  '' as city,
  de.zip, 
  de.hawaii_residency,
  de.age_group, 
  de.sex, 
  de.race_ethnicity,
  de.year
FROM 
	adad_dose_demographics de 
	LEFT JOIN adad_dose_diagnosis dx
		ON de.record_id = dx.record_id
		AND dx.is_substance = 1
	WHERE de.is_substance_use = 1;


-- name: load_dose_cooccurring_mh_su_data
SELECT
  de.record_id,
  dx.diagnosis as substance,
  CASE 
    WHEN dx.is_mental = 1 THEN 'mh'
    WHEN dx.is_substance = 1 THEN 'su'
  END AS diagnosis_type,
  de.patient_county as county, 
  '' as city,
  de.zip, 
  de.hawaii_residency,
  de.age_group, 
  de.sex, 
  de.race_ethnicity,
  de.year
FROM 
	adad_dose_demographics de 
	LEFT JOIN adad_dose_diagnosis dx
		ON de.record_id = dx.record_id
	WHERE de.is_cooccurring_mh_and_su = 1;


-- name: load_dose_polysubstance_data
WITH dx AS (
  SELECT DISTINCT
    record_id,
    TRIM(diagnosis) AS substance
  FROM adad_dose_diagnosis
  WHERE is_substance = 1
),
poly_ids AS (
  SELECT record_id
  FROM dx
  GROUP BY record_id
  HAVING COUNT(DISTINCT substance) >= 2
)
SELECT
  dx.record_id,
  dx.substance,
  de.patient_county AS county,
  '' AS city,
  de.zip,
  de.hawaii_residency,
  de.age_group,
  de.sex,
  de.race_ethnicity,
  CAST(de.year AS INTEGER) AS year
FROM dx
INNER JOIN poly_ids AS p
  ON p.record_id = dx.record_id
INNER JOIN adad_dose_demographics AS de
  ON de.record_id = dx.record_id;


-- name: load_sudors_data_view_diag_su$
SELECT distinct
  dx.person_id AS incident_id,
  dx.diagnosis AS substance,
  m.is_homeless AS homeless,
  m.sex, 
  m.age_cat, 
  m.race_ethnicity,
  m.bystander_present,
  m.county,
  m.is_hawaii_resident,
  m.year
FROM adad_sudors_diagnosis as dx
	INNER JOIN adad_sudors_demographics m 
		ON m.person_id = dx.person_id
WHERE
  m.year > 2020
  AND diagnosis IS NOT NULL;  -- drop 2020 and earlier since they are partial years with different reporting rules


-- name: load_sudors_polysubstance_data
WITH dx AS (
  SELECT DISTINCT
    person_id,
    TRIM(diagnosis) AS substance
  FROM adad_sudors_diagnosis
  WHERE diagnosis IS NOT NULL
    AND TRIM(diagnosis) <> ''
)
SELECT
  dx.person_id AS incident_id,
  dx.substance,
  de.is_homeless AS homeless,
  de.sex,
  de.age_cat,
  de.race_ethnicity,
  de.bystander_present,
  de.county,
  de.is_hawaii_resident,
  CAST(de.year AS INTEGER) AS year
FROM dx
INNER JOIN adad_sudors_demographics AS de
  ON de.person_id = dx.person_id
WHERE CAST(de.year AS INTEGER) > 2020
AND de.is_polysubstance_use = 1;


-- name: load_wonder_overview
SELECT
  year,
  county,
  deaths
FROM wonder_overview
WHERE year IS NOT NULL
and year < 2021;


-- name: load_wonder_substance
SELECT
  year,
  county,
  substance,
  deaths
FROM wonder_substance
WHERE year IS NOT NULL
and year < 2021;


-- name: load_wonder_race
SELECT
  year,
  county,
  race,
  deaths
FROM wonder_race
WHERE year IS NOT NULL
and year < 2021;


-- name: load_wonder_age_group
SELECT
  year,
  county,
  age_group,
  deaths,
  precedence
FROM wonder_age_group
WHERE year IS NOT NULL
and year < 2021;


-- name: load_wonder_gender
SELECT
  year,
  county,
  gender,
  deaths
FROM wonder_gender
WHERE year IS NOT NULL
and year < 2021;


-- name: load_cares_call_volume
SELECT
    CASE 
        WHEN Line = 'NSPL Text Chat' THEN 'NSPL/988 Text'
        ELSE Line 
    END AS Line,
    Date
FROM cares_calls_inbound
WHERE Date IS NOT NULL;


-- name: load_overview_wonder_deaths
SELECT
  year,
  sum(deaths)
FROM wonder_overview
WHERE year IS NOT NULL
and year < 2021
and county <> 'Statewide'
group by year;


-- name: load_overview_wonder_deaths_by_substance
SELECT
  year,
  substance,
  sum(deaths)
FROM wonder_substance
WHERE year IS NOT NULL
and year < 2021
and county <> 'Statewide'
group by year, substance
order by year, substance;


-- name: load_overview_discharges_su
SELECT
  de.year,
  count(di.diagnosis) AS total_substance
FROM adad_discharges_diagnosis di
INNER JOIN adad_discharges_demographics de
ON de.record_id = di.record_id
WHERE de.year IS NOT NULL
and di.is_substance = 1
group by de.year
order by de.year;


-- name: load_overview_discharges_cooccurring_summary
SELECT DISTINCT
  de.record_id,
  dx.diagnosis,
  CAST(de.year AS INTEGER) AS year
FROM adad_discharges_demographics de
LEFT JOIN adad_discharges_diagnosis dx
  ON de.record_id = dx.record_id
WHERE de.year IS NOT NULL
  AND de.is_cooccurring_mh_and_su = 1;


-- name: load_discharges_cooccuring_su_and_mh
SELECT distinct
 dx.record_id,
 dx.diagnosis,
 CASE 
    WHEN dx.is_mental = 1 THEN 'mh'
    WHEN dx.is_substance = 1 THEN 'su'
 END AS diagnosis_type,
 demo.patient_county as county,
 '' as city,
 demo.zip,
 demo.hawaii_residency,
 demo.age_group,
 demo.sex,
 demo.race_ethnicity,
 CAST(demo.year AS INTEGER) AS year
FROM adad_discharges_diagnosis dx
INNER JOIN adad_discharges_demographics demo
 ON demo.record_id = dx.record_id
WHERE demo.is_cooccurring_mh_and_su = 1;

-- name: load_crisis_mobile_outreach
SELECT 
  ReferralTo as referral_destination, 
  cnt, 
  Percent as pct
FROM BH808_CMO_Referral_Destinations
where pct >= 1;

-- name: load_crisis_mobile_outreach_last_updated
SELECT CAST(MAX(DispatchDate) AS date) AS last_updated
FROM dbo.AMHD_Crisis_Mobile_Outreach;


-- name: load_crisis_mobile_outreach_last_updated_sqlite
SELECT date(MAX(DispatchDate)) AS last_updated
FROM AMHD_Crisis_Mobile_Outreach;


-- name: crisis-bed-occupancy
SELECT 
    FORMAT(DispatchDate, 'yyyy-MM') AS dispatch_month, 
    program_county_value, 
    COUNT(DISTINCT PATID) AS bed_ct 
FROM AMHD_Crisis_Mobile_Outreach 
WHERE CMOReferralTo_Value = 'LCRS' 
  AND DispatchDate >= DATEADD(month, -12, CAST(GETDATE() AS DATE)) 
GROUP BY 
    FORMAT(DispatchDate, 'yyyy-MM'), 
    program_county_value 
ORDER BY 
    dispatch_month ASC, 
    program_county_value ASC;


-- name: load_adad_clients_served
SELECT
  client_id,
  county,
  modality,
  [date] AS service_date
FROM adad_service_view_test
WHERE [date] IS NOT NULL;

-- name: load_adad_kpi_total
SELECT COUNT(DISTINCT client_id) AS client_count
FROM adad_service_view_test;


-- name: load_adad_cooccurring
select 
  sv.client_id, 
  sv.county, 
  sv.modality, 
  sv.date, 
  iv.num_su, 
  iv.num_mh,  
  iv.su_primary, 
  iv.mh_primary
from adad_service_view_test as sv
inner join adad_indicators_view iv 
on 
  sv.client_id = iv.client_id
  and iv.num_mh >= 1
  and iv.num_su >= 1;

-- name: load_amhd_year_all
select * from amhd_aggregate_reporting where date_type = 'Year' and service_category = 'All' order by date;
-- name: load_amhd_month_all
select * from amhd_aggregate_reporting where date_type = 'Month' and service_category = 'All' order by date;
-- name: load_amhd_day_all
select * from amhd_aggregate_reporting where date_type = 'Day' and service_category = 'All' order by date;
-- name: load_amhd_year_categories
select * from amhd_aggregate_reporting where date_type = 'Year' and service_category <> 'All' order by date;
-- name: load_amhd_month_categories
select * from amhd_aggregate_reporting where date_type = 'Month' and service_category <> 'All' order by date;
-- name: load_amhd_day_categories
select * from amhd_aggregate_reporting where date_type = 'Day' and service_category <> 'All' order by date;
-- name: load_amhd_kpi_total
select * from amhd_aggregate_reporting where date_type = 'All';

-- name: load_amhd_cooccurring_year_all
select * from amhd_cooccurring_aggregate_reporting where date_type = 'Year' and service_category = 'All' order by date;
-- name: load_amhd_cooccurring_month_all
select * from amhd_cooccurring_aggregate_reporting where date_type = 'Month' and service_category = 'All' order by date;
-- name: load_amhd_cooccurring_day_all
select * from amhd_cooccurring_aggregate_reporting where date_type = 'Day' and service_category = 'All' order by date;
-- name: load_amhd_cooccurring_year_categories
select * from amhd_cooccurring_aggregate_reporting where date_type = 'Year' and service_category <> 'All' order by date;
-- name: load_amhd_cooccurring_month_categories
select * from amhd_cooccurring_aggregate_reporting where date_type = 'Month' and service_category <> 'All' order by date;
-- name: load_amhd_cooccurring_day_categories
select * from amhd_cooccurring_aggregate_reporting where date_type = 'Day' and service_category <> 'All' order by date;
-- name: load_amhd_cooccurring_kpi_total
select * from amhd_cooccurring_aggregate_reporting where date_type = 'All';


-- name: load_camhd_clients_served
SELECT
  client_id,
  [date] AS service_date
FROM camhd_service_view_test
WHERE [date] IS NOT NULL;

-- name: load_camhd_cooccurring
SELECT
  client_id,
  date AS service_date
FROM camhd_co_mh_su_view
WHERE date IS NOT NULL;


-- name: load_lcrf_occupancy
select 
  Date, 
  Facility, 
  Occupancy_Rate 
from BH808_Crisis_Bed_Occupancy_LCRS_view;


-- name: load_sicm_occupancy
select 
  Date, 
  Facility, 
  Occupancy_Rate 
from BH808_Crisis_Bed_Occupancy_SICM_view;


-- name: load_cares_calls_by_nature_top_10
select TOP 10
	CallNature as Nature_of_Call,
	(proportion * 100) as percentage_of_total
from BH808_Overview_Call_Nature 
order by percentage_of_total desc;

-- name: load_cares_calls_by_nature_top_10_sqlite
select 
	CallNature as Nature_of_Call,
	(proportion * 100) as percentage_of_total
from BH808_Overview_Call_Nature 
order by percentage_of_total desc
LIMIT 10;


-- name: load_cares_calls_last_updated
SELECT CAST(MAX(Date) AS date) AS last_updated
FROM dbo.cares_calls_inbound;


-- name: load_cares_calls_last_updated_sqlite
SELECT date(MAX(Date)) AS last_updated
FROM cares_calls_inbound;



-- name: load_cares_calls_by_line_6_months
SELECT 
  date, 
  line, 
  num_calls 
FROM BH808_Overview_Crisis_Volume_View;


-- name: load_cares_statistics_top_box
Select 
  CallVolume, 
  CallAnswer, 
  CallSpeed, 
  CallStab, 
  ChatVol, 
  ChatAnswer, 
  ChatSpeed, 
  ChatStab, 
  TextVol, 
  TextAnswer, 
  TextSpeed,
  TextStab 
from BH808_Overview_Top_Box;



-- name: load_crisis_mobile_outreach_6_months
SELECT 
	Month_Year as Date,
	Approved_visits as num_calls
FROM BH808_Overview_CMO_Dispatches
Order by Date;


-- name: load_overview_discharges_su_with_substance
SELECT
  dx.diagnosis as substance,
  de.year,
  COUNT(DISTINCT dx.record_id) AS num_substance
FROM 
	adad_discharges_demographics de 
	LEFT JOIN adad_discharges_diagnosis dx
		ON de.record_id = dx.record_id
    AND dx.is_substance = 1
	WHERE 
    de.is_substance_use = 1
  	AND dx.diagnosis <> 'All Drugs'
GROUP BY de.year, dx.diagnosis
ORDER BY de.year, dx.diagnosis;

