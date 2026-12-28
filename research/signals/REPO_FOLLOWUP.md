# Follow-up evaluation: NEWS research only

Do not deploy this repository or copy its data. Production changes must be
evaluated independently in the current rosario-feeds repository. All inputs
and result CSVs are private. No CRM or source repository writes. Reuse the
isolated environment specified in requirements-repo-trials.txt; Poppler
(pdftotext) is also needed for the independent PDF comparison.

From research/signals, after the prior repo_trials.py run:
    python repo_followup.py /private/rosario-feeds /private/rosario-feeds/data /private/prior /private/followup --cut YYYY-MM-DD
    python repo_pdf_followup.py /private/public_pdf_cache /private/followup
    python repo_quality_followup.py /private/rosario-feeds/data /private/followup
    python repo_extra_followup.py /private/catalog /private/four_in /private/prior /private/followup

Only after source-policy review, opt into --products for the remaining barcode
sample. A source error stops that category. No proxies or bypass.
Do not use the generated benchmark DB as an official corporate register;
it is built only from known evidence and has unknown status/city data.
V3 is imported from the supplied snapshot's robust_resolver.py (no production
runner or writer imported). Real aliases reuse the previous cohort; evaluate
calibration/holdout separately. The synthetic typo cohort is disjoint by ID.
Fuzzy candidates and thresholds are review suggestions only. Full registry
and production CRM integration remain untested.

PDF reference is independent Poppler text extraction, not human truth.
Compare sample pages across filings; no claim of role extraction, quality of
OCR on scanned documents, or successful company IDs without positive examples.
The graph screen uses dated evidence families; source count does not imply
ownership, current private status, or lead novelty. Scale data is synthetic.
The quality screen is an eligibility report: failed checks can be legitimate
multiple allocation lines or noncorporate entities. Never delete raw records
or treat an unusual amount as fraud solely because of a numeric coincidence.
