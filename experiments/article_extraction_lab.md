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
