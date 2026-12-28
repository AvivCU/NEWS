# Repository comparison lab (NEWS only)

This directory is an experimental reference, NOT Rosario production. Never deploy
NEWS or treat its architecture as authoritative. Claude Code must evaluate the
actual current rosario-feeds code, current licenses, source permissions and existing
tests before proposing any production diff. No CRM writes, no inferred IDs approved,
no browser masking, no bypass, no private input or output checked into NEWS.

## Run
Install requirements-repo-trials.txt in an isolated Python 3.12 environment.
Inputs are private: dated snapshot data, catalog JSON metadata (six organizations
and five version histories), local lawfully acquired filing PDF cache, and
four_in CSV files from the earlier pilot (see FOUR.md). The optional catalog
collector only accesses public metadata and AGS plan geometry, stops on errors,
does not download resources, and must be manually opted into after source review.

    python -m unittest discover
    python repo_sources.py /private/catalog --catalog
    python repo_sources.py /private/catalog --plans 123-1234567
    python repo_trials.py /private/snapshot/data /private/catalog /private/results --cut YYYY-MM-DD
    python repo_extensions.py /private/snapshot/data /private/cache /private/four_in /private/catalog /private/results

For external barcode test only, after review, add --online-products.
Do not treat missing barcode lookup as evidence of no product or no manufacturer.
The dates filter archived events but the external catalog and PDFs have their
own observation dates. Do not conflate with a historical point-in-time replay.

## Reading the results
* identity: known alternate names of the same checksum-valid HP are held out.
  Absent-company controls with no reference name are included. Prefix baseline is
  a simplified comparator, not the actual production resolver. Splink likelihoods
  are not trained. Both fuzzy engines suggest candidates, never approve matches.
  Calibration and holdout are split by company ID; human review is mandatory.
* graph: only source-evidence edges, not actual supplier/ownership links. Compare
  DuckDB with plain Python; timer does not benchmark file loading or deployment.
* news: near-title pairs for human adjudication, not events. No automatic dedup.
* catalog: public metadata, not actual download availability. Preserve warning
  fields from source; resource metadata is not proof of file access.
* docs: manually known supplier names on known pages. Compares text presence and
  exact source alignment, not automated extraction or LLM role identification.
* geo: sample of exact plan numbers only. No cadastral overlay means no developer
  identity inferred. An overlap, if found, is not proof of ownership.
* annotations: export existing rule signals, not human outcome labels.
* tests: synthetic checks and actual schema validation. No production integration.

## Suggested production evaluation
1. Preserve exact legal-ID matches and put high-confidence fuzzy alternatives into
   a bounded human review queue. Re-benchmark with the live resolver and more
   independently verified positive and absent cases.
2. Build evidence queries on current storage first; introduce DuckDB/Parquet for
   growing analytical snapshots, not as a replacement CRM.
3. Evaluate Docling-parse as a fall-through on permitted PDFs, with explicit page
   citations and no model-generated names. Expand the comparison sample.
4. Poll dated catalog metadata sparingly and decide whether permitted resources
   actually add new evidence. Never fetch blocked resources via alternate host.
5. Review near headlines before dedup, test schemas and replay source fixtures.
6. Do not install unreviewed dependencies or commercial-use-restricted grocery
   repo code. FTM/Nomenklatura, GLiNER, Surya, Argilla/Snorkel and EdgarTools are
   not validated for this application by these trials.
