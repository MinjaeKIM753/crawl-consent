# crawl-consent

<p align="center">
  <img src="header.png" alt="crawl-consent: reads robots.txt, Content-Signal, ai.txt, TDMRep and noai tags and says whether an AI crawler may use a page for training, search or RAG." width="820">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.9%2B-3776ab" alt="python 3.9+">
  <img src="https://img.shields.io/badge/dependencies-0-brightgreen" alt="no dependencies">
  <img src="https://img.shields.io/badge/Google%20robots%20tests-141%2F142-brightgreen" alt="Google robots tests 141/142">
  <img src="https://img.shields.io/badge/license-MIT-lightgrey" alt="MIT">
</p>

<p align="center">Give it a URL and a purpose. It says whether an AI crawler may use the page, and which file said so.</p>

```console
$ crawl-consent https://example.com/post -p train -p rag
DENY   train   https://example.com/post
         deny   robots.txt      disallowed for GPTBot (Disallow: /), CCBot (Disallow: /)
         deny   content-signal  ai-train=no
ALLOW  rag     https://example.com/post
         allow  robots.txt      allowed for 4 agent token(s)
```

Sites say "no AI" in five different places. Most crawlers read one.

![What each signal can say no to](signals.png)

## Quick start

```bash
pip install git+https://github.com/MinjaeKIM753/crawl-consent
```

```python
from crawl_consent import Checker

d = Checker().check("https://example.com/post", "train")   # or "search", "rag"
if not d:
    print([(s.source, s.detail) for s in d.reasons])
```

Pass `user_agent="MyBot"` to check only your crawler, or `fetch=` to use your own HTTP client. The CLI exits with 1 when anything is denied.

## Tested against Google's own suite

| | Checks | Pass |
|---|---|---|
| RFC 9309 behaviour | 72 | 72 |
| Google-only extensions | 70 | 69 |

The one left is Google treating `/dir/index.html` as `/dir/`, which isn't in the RFC. The suite found four real bugs in the first version, all fixed.

<details>
<summary>What each purpose reads</summary>

| Purpose | Means | Read from |
|---|---|---|
| `train` | collect to train or fine-tune | training crawler tokens, `ai-train`, ai.txt, TDMRep, `noai`, `noimageai` on images |
| `search` | index and link back | search crawler tokens, `search`, `noindex` |
| `rag` | fetch at answer time | user-triggered fetcher tokens, `ai-input`, TDMRep, `noai` |
</details>

<details>
<summary>Rules and limits</summary>

- **robots.txt** follows RFC 9309: longest match wins, `*` and `$` work, same-name groups merge. A 4xx means no rules; a 5xx or no answer means full disallow.
- **Default tokens**: if any known crawler for the purpose is blocked, the answer is no. The list in [`purposes.py`](src/crawl_consent/purposes.py) is kept by hand and goes stale. PRs welcome.
- **Pages** are fetched only when robots.txt hasn't already said no. `check_page=False` skips it.
- **Law**: it reads what the site published. Copyright and terms of service are a separate question.
</details>

## Next

- [ ] IETF AI preferences (`Content-Usage`), once [the drafts](https://datatracker.ietf.org/doc/draft-ietf-aipref-vocab/) settle. As of December 2026 they don't yet reflect working group consensus
- [ ] [RSL](https://en.wikipedia.org/wiki/Really_Simple_Licensing) `License:` lines in robots.txt
- [ ] how often each signal appears across the top 10k sites
- [ ] async checker, PyPI release

MIT
