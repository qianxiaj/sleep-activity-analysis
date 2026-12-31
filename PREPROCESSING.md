# Preprocessing source map

This is a source map, not an unattended raw-data runner. Run source scripts from the Workbench project root, with their source dependencies available there and `vendor/` alongside them. Resolve dated input/output directories and staging-table identifiers before each stage. Python extraction also uses google-cloud-bigquery-storage; R reconstruction uses data.table, lubridate, and hms. The preserved vendor README identifies the original implementation and commit. Exact historical R/package versions were not recorded in this package; do not interpret this as a fully locked raw-data environment.

| Stage | Sources and order | Main products |
| --- | --- | --- |
| Cohort and sleep extraction | `01_schema_audit.py` supplies query helpers; `06b_linked_cohort_agebounds.py`; `16_full_cohort_cost_plan.py`; `18_extract_full_sleep.py` | Linked candidate cohort, source SQL, full sleep inputs |
| Sleep reconstruction | `19_reconstruct_full_cohort.py` reads `13_overlay_short_wakes.py` and `14_reconstruct_overlay_pilot.R`, which loads `vendor/typical.sleep/R/*.R` | Reconstructed sleep metrics and excluded dates |
| Activity extraction and eligibility | `20_prepare_full_activity.py`; `21_extract_full_activity.py`; `22_full_cohort_readiness.py` | Staged windows, generated steps/heart-rate SQL, coverage and eligible pairs |
| Baseline covariates | `26_covariate_concepts.py`; `27_extract_baseline_covariates.py`; `33_latest_valid_baseline.py`; `28_derive_baseline_covariates.py` | Demographics, valid baseline responses, scored covariates and answer labels |
| Quality flags and prepared cohort | `34_device_and_covariate_audit.py`; `46_flag_subsequent_sleep.py`; `35_enrich_quality_flags.py`; `49_prepare_model_populations.py` | Device/day records, subsequent-sleep flags, prepared complete-case population |
| Frozen model settings | `50_review_expanded_design.py` reads `30_check_model_design.py` | Spline knots and modifier scaling; bundled frozen copies reproduce the reported fits |
| Three-hour outcomes | `112_activity_timing_dryrun.py`; `114_extract_timing_blocks.py`; `115_prepare_timing.py` | Four three-hour step outcomes, reconciliation checks, prepared timing data |
| Revision inputs | `analysis/02_extract_context.py`; `analysis/21_extract_fixed_clock.py` | Prior-calendar-day steps and fixed recorded-clock steps |

The cohort script and extraction planners read the saved source of other scripts; keep original filenames. The timing dry run reads generated `full_activity_20260916T201908Z/steps.sql`. Other generated SQL files are produced by the corresponding preparation scripts, not missing static dependencies. Historical operational resume/patch scripts and abandoned analyses are deliberately omitted. Preserved final source incorporates those earlier edits.

Retain the supplied frozen configuration for reproduction of the reported model. Rebuilding with another cohort or data release may change derived settings and estimates. The new package has been checked for Python syntax and model-generator dependency closure; it has not been validated as a new raw-data pipeline in an empty Workbench.
