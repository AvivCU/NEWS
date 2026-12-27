# Cross-source research, offline branch

Python 3.10+. Keep all input and result directories outside git. No network, scheduled tasks, credentials, CRM updates or automatic decisions. From this directory run

    python test_signals.py
    python signals.py /private/snapshot/data /private/empty 2026-12-27 /private/base
    python signals.py /private/snapshot/data /private/supplement 2026-12-27 /private/augmented

Use a snapshot taken at the cutoff. Dates cannot restore missing historical versions. Inputs used under data are latest/registrar_changes_90d_all.csv, registrar_public_companies.csv, obudget_contracts_large.csv, rmi_winners_agg.csv, state/mr_exemptions_all.csv, regulatory_events.jsonl, xplan_events.jsonl, mavat_developers.json, regulatory/*.json.gz for environment and contractors, food_watch/importers.json and manufacturers.json, bdi/bdi_rows.csv and seen/*.jsonl.gz.

Supplement events.csv is optional UTF-8 CSV. Columns are source,hp,name,date,observed,ref,detail,amount. Use ISO dates and source-level references. Provide the earliest documented observation date, never retroactively assign a discovery. Use a verified corporate identifier. Only case-indexed maya_deal records can use a full legal name instead. A manually transcribed ID is a join key, not independent verification. The script does not download missing datasets. Use licensed exports. Keep monetized, personal or CRM information out of this repository.

## Rules and expected supplementary sources

1. charge (creation), or registry with a new charge, within 90 days of land, order, exemption, plan or contractor_change. No financing need inferred.
2. ownership (record owner and vintage in detail) with business events or merger. The snapshot uses BDI descriptions, not certified control.
3. maya_deal with detail equal to the exact merger reference including merger: prefix. Never match two deals by one common participant.
4. allocation or a land-specific exemption plus plant, permit or manufacturers. No inference from adjacent parcels.
5. product and price. Detail is the same check-digit validated GTIN, references must differ. Online listing only.
6. exemption with positive order execution. For orders detail is executed value and amount is ceiling. Counterparty-level history only, never treat this as a contract match or backlog.
7. contractor with site, land or plan. Only site records support a construction-site claim.
8. permit or plant with plan, land or manufacturers. Entity-level, not a site-level match. No production estimate.
9. grant with manufacturing, permit or business evidence. Press mentions require review.
10. maya_supplier with business, ownership, merger or food evidence, excluding known public companies. Verify the relationship and reporting date.
11. trademark with importers or product. Brand headlines substitute only for screening. Not proof of rights.
12. management or management headlines within 90 days of share changes or mergers. Not proof of intent.

## Output and validation

ledger is the private evidence index. Names are conservative normalized keys, not verified identities. Ambiguous name-only joins are skipped. No personal-ID lookup. Public means present in the supplied public-company file. False does not establish private status. Summary counts entity keys per rule, only_signal counts entities not in another rule. Evidence links every match to inputs. recent screens 90 days and two event families, excluding known listed companies, restricted to corporate prefixes 51/52. Manually check legal form and exclude nonprofits. Baseline is the file-only run, not the operational queue. Do not sum duplicate obligations.

Optional outcomes.csv contains hp,anchor,meeting (0 or 1). Include controls with comparable cutoff dates and identical selection rules. prior.csv shows 30/90/180-day indicators. metrics.csv gives exposed and control counts and difference in meeting proportions among entities with dated ID evidence. Only dated ID events with known observation before the anchor are eligible. Undated snapshots cannot enter the replay. Supply dated history for each source, including register and company-status history, before interpreting metrics. Missing cohorts produce empty tables, not zero conversion. History is incomplete if observation dates are missing. Use original snapshots to avoid survivorship bias.
