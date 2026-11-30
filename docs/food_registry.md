# Ministry of Health food registry monitor

Independent public-source shadow monitor. No private Rosario watchlist, Monday writes, or claim that a regulatory record proves business activity.

## Sources
- Manufacturers: official portal POST /api/FoodManufacturers/GetManufactors, first obtain count, then fetch all rows, verify count/sequence and reread count; resolve cities and product groups through portal endpoints.
- Importers: official data.gov.il CKAN, full paginated download and count validation.
- Daily 04:47 UTC (06:47 winter / 07:47 summer Israel), plus manual dispatch. Set repository variable FOOD_REGISTRY=off to disable.
- First successful snapshot is baseline only. Each source is independent; errors preserve previous state and mark the workflow failed.
- Only explicit corporate names are retained; importers additionally require valid corporate IDs. No natural-person identifiers or plaintext street addresses in output. Site fingerprint is derived from address and city.
- New site candidate: unchanged surviving licence in another city, no previous licence in candidate city, meaningful activity present. Conservative rule intentionally misses some real same-city expansions. Regulatory observation is not date of issuance or proof of opening.
- Scope changes: additions to normalized licensed activities or product groups. Ignore renewal-only changes. New registrations and GMP/other changes are review candidates. Unknown/reissued registrations and disappearances are low priority.
- Two successful observations at least 18 hours apart; keep 90 days of confirmed evidence. Collapse multiple licences at the same company/site and event family in outgoing candidate report.
- Candidate report is public-source only; all candidates are review-only, eligible_for_monday=false. TASE advisory runs only when newly confirmed events exist, using the existing secret; per-company licensed evidence stays ephemeral. Public status contains aggregate counts only. No listing match does not establish private ownership.
- Historical audit: 9 Nov manufacturer archive vs live portal, licence presence only across schemas; importer archive from 21 Sep vs current. No backfill into production state. Date of event unknown.
- Artifacts: health, new confirmed candidates, aggregate TASE status, PR-only historical audit.
- Private production integration remains a separate step: consume corporate candidate report, match company identifiers, verify materiality, ownership/revenue, deduplicate against existing news, then route approved leads. Never copy private board data into NEWS.

## Coordination contract (Rosario private workflow snapshot 2026-11-29)
- Saturday morning collection precedes Saturday 15:15 UTC private RSS/candidates run and Saturday 20:52 Israel lead task; Sunday 05:52 Israel backup reads the same durable state. Sunday new publications after backup belong to the next cycle; never backdate them or assume same-week inclusion.
- Scheduled importers metadata was observed at 04:12 UTC on 30 Nov only; actual publication timing and GitHub queue delays may vary. A 35-minute nominal buffer is not a guarantee. On delay, keep prior successful state, never mark fresh without actual success.
- Private TASE audit Sun/Thu 05:37 UTC remains unchanged; NEWS procurement 06:37 UTC remains unchanged. NEWS food state push uses rebase/retry (no force) and writes only its own state directory.
- Stable consumer URL: https://raw.githubusercontent.com/AvivCU/NEWS/main/state/food_registry/outbox.json . Contains 30 days of confirmed review candidates plus source status and last_success_at. It is independent of 14-day Actions artifacts. Consume by event_id with existing board/state dedupe, not by download timestamp. Do not treat a failed source as zero results; use its previous confirmed events only and log stale status. Never ingest historical audit files.
- Private integration (NOT deployed here): before ingest/candidates.py in the existing RSS run, fetch/validate outbox into a private state cache, retaining last valid copy on failure. Add food adapter in candidates.py read_files/build, use key food:<event_id>, observed_at as detection date (not issuance), source URL, hp if verified, amount unknown. Match known companies via existing watchlist/hp identity resolver; do not create duplicate candidate for them. Unknown or uncertain manufacturer identity goes to research, not automatic lead. Existing weekly cap and TASE gate stay in effect; preserve regulatory event schema and do not route food through contractor_candidates. If integrating food events into known-company reports, use same event_id and explicitly label detection date, not event date. Do not publish private watchlists or TASE results to NEWS.
