# crawl-consent

<p align="center">
  <img src="header.png" alt="crawl-consent" width="640">
</p>

<p align="center">You hand it a URL and what you want it for. It tells you yes or no, and which file said so.</p>

## What it is

| You bring | You get back |
|---|---|
| A URL | `allowed` (True / False) |
| A purpose: `train`, `search` or `rag` | The signals that decided it |
| Your crawler's name, if you have one | Every other signal it found on the way |

No dependencies. Python 3.9 or newer. Site files are fetched once per site and reused.

## Why it matters

Sites say "no AI" in five different places now. Most crawlers read one.

![What each signal can say no to](signals.png)

| Signal | Where it lives |
|---|---|
| robots.txt bot groups | `/robots.txt`, per crawler token (GPTBot, ClaudeBot, Google-Extended ...) |
| Content-Signal | a `Content-Signal: search=yes, ai-train=no` line in robots.txt |
| ai.txt | `/ai.txt`, often by file type |
| TDMRep | `/.well-known/tdmrep.json`, `tdm-reservation` header or meta |
| noai / noindex | `<meta name="robots">`, `X-Robots-Tag` |

## The three purposes

| | Means | Read from |
|---|---|---|
| `train` | collect to train or fine-tune | training crawler tokens, `ai-train`, ai.txt, TDMRep, `noai`, `noimageai` on images |
| `search` | index and link back | search crawler tokens, `search`, `noindex` |
| `rag` | fetch at answer time | user-triggered fetcher tokens, `ai-input`, TDMRep, `noai` |

## Rules, and the limits

| | |
|---|---|
| robots.txt | RFC 9309. Longest match wins, `*` and `$` work, same-name groups merge |
| robots.txt missing | 4xx means no rules. 5xx or no answer means treat as full disallow |
| Default tokens | if any default crawler for the purpose is blocked, the answer is no. Pass `user_agent=` to check only yours |
| Token list | hand-kept in [`purposes.py`](src/crawl_consent/purposes.py). It goes stale. PRs welcome |
| Page fetch | only when robots.txt has not said no already. `check_page=False` skips it |
| Law | it reads what the site published. Copyright and terms of service are a separate question |

## Checked against Google's tests

Google's own robots.txt parser ships its test suite. The 142 checks in it that use plain strings are in [`tests/google/`](tests/google).

| | Checks | Pass |
|---|---|---|
| RFC 9309 behaviour | 72 | 72 |
| Google-only extensions | 70 | 69 |

The one left is Google treating `/dir/index.html` as `/dir/`, which is not in the RFC. Running these found four real bugs in the first version, now fixed: an unknown line used to split a user-agent group, `User-agent: FOO BAR` did not match `foo`, `disallow /` without a colon was ignored, and non-ASCII paths were not percent-encoded.

## Install and run

```bash
pip install git+https://github.com/MinjaeKIM753/crawl-consent
crawl-consent https://example.com/post -p train -p rag
```

```text
DENY   train   https://example.com/post
         deny   robots.txt      disallowed for GPTBot (Disallow: /), CCBot (Disallow: /)
         deny   content-signal  ai-train=no
ALLOW  rag     https://example.com/post
         allow  robots.txt      allowed for 4 agent token(s)
```

`--json` prints one line per check. Exit code is 1 when anything was denied.

```python
from crawl_consent import Checker

checker = Checker()
d = checker.check("https://example.com/post", "train")

if not d:
    for s in d.reasons:
        print(s.source, s.detail)

checker.check(url, "rag", user_agent="MyBot")   # only your token
```

Bring your own HTTP client with `Checker(fetch=...)`. It takes a URL and returns `Response(status, headers, text)`.

## Next

- [ ] Count how often each signal shows up across the top 10k sites, and publish the table
- [ ] `llms.txt` and `Link` headers
- [ ] async checker, PyPI release

## 한국어

URL과 용도(학습, 검색, RAG)를 넣으면 가져가도 되는지 알려 줍니다. robots.txt 봇별 규칙, Content-Signal, ai.txt, TDMRep, `noai` 메타를 한 번에 읽고, 막혔다면 어느 파일 때문인지 같이 돌려줍니다.

MIT.
