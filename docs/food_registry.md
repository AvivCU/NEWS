# Ministry of Health food registry monitor

Independent public-source shadow monitor. No private Rosario watchlist, Monday writes, or claim that a regulatory record proves business activity.

## Sources
- Manufacturers: official portal POST /api/FoodManufacturers/GetManufactors, first obtain count, then fetch all rows, verify count/sequence and reread count; resolve cities and product groups through portal endpoints.
- Importers: official data.gov.il CKAN, full paginated download and count validation.
- Daily 05:17 UTC (07:17 winter / 08:17 summer Israel), plus manual dispatch. Set repository variable FOOD_REGISTRY=off to disable.
- First successful snapshot is baseline only. Each source is independent; errors preserve previous state and mark the workflow failed.
- Only explicit corporate names are retained; importers additionally require valid corporate IDs. No natural-person identifiers or plaintext street addresses in output. Site fingerprint is derived from address and city.
- New site candidate: unchanged surviving licence in another city, no previous licence in candidate city, meaningful activity present. Conservative rule intentionally misses some real same-city expansions. Regulatory observation is not date of issuance or proof of opening.
- Scope changes: additions to normalized licensed activities or product groups. Ignore renewal-only changes. New registrations and GMP/other changes are review candidates. Unknown/reissued registrations and disappearances are low priority.
- Two successful observations at least 18 hours apart; keep 90 days of confirmed evidence. Collapse multiple licences at the same company/site and event family in outgoing candidate report.
- Candidate report is public-source only; all candidates are review-only, eligible_for_monday=false. TASE advisory runs only when newly confirmed events exist, using the existing secret; per-company licensed evidence stays ephemeral. Public status contains aggregate counts only. No listing match does not establish private ownership.
- Historical audit: 9 Nov manufacturer archive vs live portal, licence presence only across schemas; importer archive from 21 Sep vs current. No backfill into production state. Date of event unknown.
- Artifacts: health, new confirmed candidates, aggregate TASE status, PR-only historical audit.
- Private production integration remains a separate step: consume corporate candidate report, match company identifiers, verify materiality, ownership/revenue, deduplicate against existing news, then route approved leads. Never copy private board data into NEWS.
