# Four follow-up trials

Python 3.10+, standard library. From research/signals run

    python -m unittest discover
    python four_trials.py /private/snapshot/data /private/four_in /private/trial_run --cut 2026-12-27
    python pilot_checks.py /private/four_in /private/trial_run

Keep inputs, results and source evidence private. The run consumes a dated snapshot plus manually sourced CSV observations. No credentials, network or CRM writes. Use the same date as the snapshot. The cutoff restricts the charge screen, not external evidence supplied separately.

* Charge screen joins code 68 to publications and contractor changes by exact corporate ID. Exclude public IDs known in the snapshot. Require the funding row and winner list to agree on the supplier for historical procurement. Distances are signed differences from the registration date and first observed date. A charge release from the same register is a control only. Distinct publication IDs may describe one economic event. Never sum them here. The 1m screen tests disclosed event value only, not loan size.
* deal_inputs.csv: case,status,event,stake,ils_m,url. Validate each manually reviewed document against parties and case before entry. event is the date of the selected milestone, not necessarily closing. Stakes are percent. Amounts are in ILS millions. Missing cases remain unresolved. Multiple documents should be reviewed together before picking a primary filing.
* codes.csv: barcode,cohort,source. offers.csv: barcode,status,price,url. Enter only observations with an exact barcode on the target page. Multiple pages for one product count once. States retailer, comparison, marketplace, out_of_stock, cross_border_multi_upc are distinct. Unknown observations remain unverified. No inference of local store sales, stock or safe consumption.
* suppliers.csv: reporter,customer,supplier,year,role,metric,url. For a distribution counterexample use the explicit role מפיץ ולא ספק. identities.csv: company,hp,case,url. Verify the corporate number against the official filing. A name match is a review suggestion only. Do not infer ultimate ownership, private status, or supplier revenue from a purchasing percentage.
* All supplement dates, reporting periods and prices refer to sampled publications, not a live data feed. Test coverage is descriptive. No conversion measurement without an independent outcomes cohort.
