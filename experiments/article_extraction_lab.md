# Public article extraction shadow lab

Research only in NEWS. No production code, customer watchlists, article text,
article URLs, credentials, or CRM writes. The public pilot uses the existing
robots-aware client, denies redirects, and stops on refusal, challenge or paywall.
One request per sample feeds both extractors. First pilot: up to 20 Calcalist
public news sitemap URLs; Globes is supported but is deferred until the first
pilot is reviewed. No repeated live runs until the first results are assessed.

The comparator is NEWS's existing coverage pilot, **not** Rosario production.
The candidate uses explicitly scoped visible article blocks, removes navigation,
related content, comments and hidden elements, and abstains on ambiguous scope.
A 300-character/45-word proxy measures availability, not correctness. Token
retention flags possible loss and additions, not verified accuracy. No automatic
promotion. A real improvement requires a reviewed held-out sample, an exact
comparison against the current production extractor and company/event matching
from authorized private data, separately in the production environment. A local
operator may use --baseline-file /path/to/article_text.py for the same-page
comparator; do not upload the private source or data to this public repository.

Run tests:
    python -m unittest discover -s experiments -p test_article_extraction_lab.py -v

Manual bounded public trial:
    python experiments/article_extraction_lab.py --source calcalist --sample 20

Scope selectors are initial hypotheses; not verified Calcalist-specific selectors.
Only adopt selectors after reviewing actual permitted pages and evaluating
precision/recall on fresh held-out pages. Stop on access denial.

## Run 1 — 2026-12-29

[CI run](https://github.com/AvivCU/NEWS/actions/runs/52559326669): all 9 tests passed. Calcalist robots denied or unavailable, one request, zero pages sampled. No retries or alternative access attempted. Follow-up is limited to two independent publishers, Globes and Nadlan Center (12 public URLs each); no claim of improved extraction.

## Round 2 — 2026-12-30

Nadlan Center: main plus five public category feeds, deduplicated; up to 25
article pages. Three independent publishers (Magdilim, ice, Ynet) each receive
the same bounded maximum. Ice excludes irrelevant sections before sampling.
The candidate now diagnoses paragraph/list/table/quote blocks and tests a
conservative variant that retains one visibly labelled subheading before the
body, only inside a nearby heading-bearing container. Multiple possible
subheadings are not added. Counts and token overlap are aggregate proxies,
not ground-truth accuracy. Prior runs on Calcalist and Globes stopped because
of restrictions; no repeat access attempts there. Twelve synthetic tests pass.
No content or private source data is written to this public repository.

### Round 2 live result

[Run 52751745922](https://github.com/AvivCU/NEWS/actions/runs/52751745922).
Nadlan Center: 55 distinct public URLs, 25 compared; both baseline and
candidate usable on 25/25; 21 visibly labelled subtitles absent from the
NEWS baseline, one large baseline-loss flag, one page with a list, one
with a quote. No ground-truth claim. Ynet: 25/25 baseline usable and 0/25
candidate scope found. Ice and Magdilim: discovery endpoint HTTP 301, no
article samples. Follow-up: structural-label diagnostics on Ynet, strictly
same-origin HTTPS feed redirect support with robots recheck for the two
redirecting feeds. No access-refusal retries. No automatic promotion.

### Round 3 live diagnostic

[Run 52752308920](https://github.com/AvivCU/NEWS/actions/runs/52752308920):
Ynet 12/12 baseline usable, generic candidate 0/12; observed div.article and
div.articleContainer on all 12. Ice same-origin feed redirect permitted,
152 eligible URLs, 12 compared; baseline usable 12/12, candidate 1/12;
11 missing-scope pages showed section.article-container and div.paragraph.
Magdilim 301 remained outside permitted redirect rules; no further request.
Round 4 tests narrowly scoped profiles for Ynet and Ice, reports generic and
profile candidates on identical bytes, and retains all safety gates. These
are hypotheses based on observed structural labels, not approved selectors.
18 synthetic tests pass. No additional live Nadlan Center requests here.

### Round 4 result and round 5 plan

[Run 52752665725](https://github.com/AvivCU/NEWS/actions/runs/52752665725)
confirmed that the tentative publisher profiles failed to improve the generic
candidate: Ynet 0/11 and Ice 1/12. Do not promote those rules.
Round 5 adds a shadow-only visible-text variant for these two publishers.
It requires agreement in both directions with a single corroborating structured
article body; no structured text is supplied to the candidate. It abstains
on missing/ambiguous witness or a noisy/incomplete scope. Agreement is not
ground truth and does not prove incremental value over production.

Add three high-value public sources: Funder news sitemap, Mega Pro public
homepage article links (allowlisted host and path), and Haipo feed. Report
explicit publication metadata versus arbitrary time tags, particularly for Mega Pro.
A new deterministic sample seed changes selection but does not guarantee a
disjoint holdout. Up to 12 pages per publisher; no retries after refusals.
24 local tests passed. No raw HTML, article text, URLs or private company data
are committed or logged.

### Round 5 result and round 6 correction

[Run 52753640247](https://github.com/AvivCU/NEWS/actions/runs/52753640247):
Ynet 12 compared, baseline 12 usable, V3 0; all had structured articleBody
but visible scope disagreed, summed largest-root text 7,567 chars vs 48,670
baseline chars. Ice 12 compared, generic 2 usable, V3 0, no structured witness;
scope diagnosis reported article-container but strict class-only selector found
zero roots. All 24 accessible pages showed explicit publication evidence.
Funder, Mega Pro and Haipo stopped at robots denied/unavailable; no repeated access.

The scope diagnostics previously combined class and id but profiles only matched
classes. Test both exact class/id labels, report them separately (omit numeric
identifiers), remove talkback subtrees, and test observed scoped ICE div.text.floated
blocks. 26 synthetic tests passed. Another bounded differently seeded test is
required to see whether this correction restores the scope. No promotion.

## Exact-reference replay experiment

Production source remains private and out of NEWS. The operator has an
authorized local production archive. A one-off public-page capture uses the same
robots-aware client and stops on access restrictions. HTML and URLs are sealed
in memory via AES-256-GCM with a randomly generated key, wrapped with RSA-OAEP
using the ephemeral session public key; only ciphertext is uploaded (one-day
retention). The private key never leaves the local workspace. No raw article
HTML or URLs are logged or committed. Up to 12 permitted public pages each
from Ice, Nadlan Center, and Ynet. Local comparison checks the exact same
bytes against the private baseline. This is an extraction comparison, not
a company/event-matching or publication-accuracy claim.

### ICE visible lead and local replay follow-up

The observed ICE article container has an explicit `div.art-descr` subheading
before the first `div.paragraph`. Recover it only if a unique preceding H1 and
unique lead are scoped to the same container; reject duplicate or ambiguous leads.
No production changes are implied. On 12 replayed public pages the shadow extractor
recovered a separate lead on 10; 28 offline synthetic tests passed. The exact
external baseline was evaluated locally; no private inputs or details are published
here. Neither replacement nor extra lead should be promoted without demonstrated
downstream benefit on a labeled holdout. Automated CI is offline again; any future
live replay requires an intentional bounded run and a new encryption key.

### Round 7: C1 and regional publishers

Bounded public-page replay on Maariv, News08, C1, Zman Kibbutz, TLV Online,
and Walla real estate. Public endpoint failures are kept separate from
extraction failures. Four publishers yielded ten permitted pages each;
TLV Online did not yield a usable feed and Walla's sitemap yielded no
eligible same-publisher URLs. No access alternatives were attempted.

Zman Kibbutz has an observed `div.cont_wr.fz24` under `div.sing_post`
with a unique headline. A host-bound shadow profile recovered usable
article text on all ten replayed pages versus zero before. The baseline
was evaluated locally, and this is not a promotion recommendation.

C1 has explicit Elementor related-post card grids: use a unique post
content scope, a single heading-bearing article ancestor, and the explicit
post widget, grid, and card-skin labels. Remove only these grids in the
shadow variant; preserve the main article and abstain on changed markup.
The exact external baseline was checked locally. The candidate's lower
coverage can represent removal of related-post contamination rather than
loss of editorial information, but any downstream difference still needs
manual labeling and independent validation. Do not publish private data,
matcher outputs, or extracted article text. 32 local synthetic tests pass.
Production unchanged. CI remains offline.

### Round 8: independent publishers and local-only match audit

A bounded local run sampled eight pages each from Geektime, Hashmalnet,
Tashtiot, People & Computers, PNNS and Ashdod10 (48 pages). Wheel did not
yield an eligible feed. No raw pages, URLs, identity cards or private match
outputs are committed. A host-bound People & Computers profile recognizes
a unique heading-bearing `div.rela` ancestor and `div.row.content`, recovering
8/8 usable shadow bodies from 0/8 previously. PNNS led to a date-evidence
helper: only the unique visible `post-date updated` inside the post's
`post-meta meta-main-img` is considered, with a strictly parsed date.
All eight local sampled dates agreed with feed publication dates. The
visible field by itself is never treated as publication metadata.

`related_match_audit.py` is a local callback-based shadow tool. It preserves
title/summary/lead, requires a verified C1 card grid and a usable scoped
editorial body with at least 85% token retention in the original body. It
counts pairs absent from editorial matching but present in linked cards,
separately from other missing pairs; it never suppresses or writes matches.
Other hosts, ambiguous pages, restricted pages and incomplete baselines
abstain. The matching callback and data remain private. Do not generalize
the Elementor widget removal to other publishers without independently
labeled evidence. 39 synthetic tests pass locally. Production unchanged.

### Round 9: rank scarce reads by historical source yield

`yield_rank.py` is a standalone, offline shadow policy for the NEW article
lane only. Caller supplies chronologically ordered distinct URLs and
pre-cutoff (read count, unique body-match article count) by publisher.
It uses a pooled-rate prior (50 pseudo-observations) and preserves the
first quarter of the original order as exploration. It does not enlarge
the quota, change retry reservations, promote matches, fetch URLs, or
interact with an access-review queue. Unknown publishers receive the
pooled rate rather than zero. Integration must preserve existing retry
fairness and access controls; rank spare capacity consistently too.

Private local replay used disjoint chronological training/evaluation pools
of previously read articles. Training only used match records written by
the training cutoff; missing contemporaneous publication dates are sorted
last. Fixed equal daily selection caps and independent sensitivity checks
showed improved recovery of already recorded body-match articles over the
chronological proxy. This is retrospective selection on successfully
fetched articles, NOT proof of additional true matches, production
uplift, or current queue throughput. No private replay or metrics are
published. A production shadow trial must measure incremental body-only
matches and manually verify precision, before changing live ordering.
44 local synthetic tests pass. No production changes.

### Round 10: rolling categories, diversity, closed-loop replay

`rank_category_lane` extends source ranking with a conservative first URL
path segment (never an article ID), shrunk toward the publisher rate with
25 pseudo-observations and a minimum of 10 category reads. The caller can
build seven-day as-of training statistics using only reads and labels
known before the cutoff. A soft 20% host allocation cap applies to the
priority portion (counts the original chronological reserve; fills spare
capacity if needed). This is not a network rate limit. Existing retries,
robots, refusal controls and chronological exploration are not replaced.

Tested fixed, rolling, category and diversity variants on the same private
historical cohorts. Then ran a more conservative online simulation using
`yield_replay.py`: reserve a quarter of each budget for the oldest pending
work, carry the remainder to the next day, update training from ONLY the
articles selected by that policy, and never learn labels before their
historical recorded date. Equal daily caps, identical starting week, and
the same successfully-read article candidate pool. Outcomes improved at
all three tested caps, but this is not a live or independent prospective
holdout, and recorded matches are not manually validated true positives.
Review counts need monitoring separately; categorical ranking can trade
off reviews for recorded matches. Unknown categories use the source prior;
unknown sources use pooled prior. All 53 local synthetic tests pass.
No production data or metrics are published; no production change.
