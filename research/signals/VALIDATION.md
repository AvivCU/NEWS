# Evidence review

Run from research/signals with Python 3.10+ and a dated private snapshot. Keep all outputs outside git.

    python -m unittest discover
    python review_run.py /private/snapshot/data /private/supplement 2026-12-27 /private/new-run

Use an empty directory instead of the supplement to disable all manual imports. See README and USAGE for fields. This command performs no network activity and never changes the snapshot. Keep a separate output directory per run.

The checks directory includes the following evidence.

* event_trace and review_check link recorded corporate dates to first_seen, and compare only eligible exemption and contractor event IDs against candidates_state.json. Unmeasured means no comparable keys. An absent key cannot establish newness at the company level. Older, expired and manually entered items may be missing.
* land_check compares both legacy plot keys and winner-level keys with the local queue log. land_portfolio compares distinct tenders for single named winners using the captured cost. Separate entities are not rolled up by owner. Excludes some joint awards and ambiguous names.
* order_funnel and orders_checked require an unambiguous order, a publication key with an explicit type and supplier ID in the corresponding award archive. An order is not proof of receipt. Execution is an archived field.
* classification distinguishes entity overlap from contemporaneous events. Project flags reflect company-level overlap only.
* contexts checks up to 160 characters on either side of a trigger for long normalized names. The seen date is the archive date. published is a separate feed date if known. Mentions do not establish roles, recency, a transaction or independent corroboration. No article bodies exported. two_party requires two distinct names from one merger in the same context.
* No automatic promotions. Require direct evidence of the role and timing, review ownership and search the CRM before accepting any candidate.
