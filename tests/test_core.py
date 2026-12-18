from crawl_consent import Checker, Purpose, Response
from crawl_consent import robots as R
from crawl_consent import signals as S


def site(files: dict[str, Response]):
    def fetch(url: str) -> Response:
        return files.get(url, Response(404))
    return fetch


O = "https://ex.com"


# ---------------- robots.txt parser ----------------

def test_longest_match_and_wildcards():
    r = R.parse("""
User-agent: *
Disallow: /private
Allow: /private/public
Disallow: /*.pdf$
""")
    assert r.is_allowed("AnyBot", "/private/x")[0] is False
    assert r.is_allowed("AnyBot", "/private/public/x")[0] is True
    assert r.is_allowed("AnyBot", "/doc.pdf")[0] is False
    assert r.is_allowed("AnyBot", "/doc.pdf?x=1")[0] is True
    assert r.is_allowed("AnyBot", "/")[0] is True


def test_agent_group_beats_star_and_groups_merge():
    r = R.parse("""
User-agent: GPTBot
User-agent: ClaudeBot
Disallow: /

User-agent: *
Allow: /

User-agent: gptbot
Allow: /open
""")
    assert r.is_allowed("GPTBot", "/a")[0] is False
    assert r.is_allowed("GPTBot", "/open/a")[0] is True  # merged group, longer allow wins
    assert r.is_allowed("ClaudeBot", "/a")[0] is False
    assert r.is_allowed("Googlebot", "/a")[0] is True


def test_empty_disallow_allows_everything():
    r = R.parse("User-agent: *\nDisallow:\n")
    assert r.is_allowed("x", "/anything")[0] is True


def test_content_signal():
    r = R.parse("""
User-agent: *
Content-Signal: search=yes, ai-train=no
Allow: /
""")
    assert r.signal_for("GPTBot") == {"search": True, "ai-train": False}


# ---------------- page signals ----------------

def test_meta_and_header_directives():
    ps = S.parse_page(
        '<html><head><meta name="robots" content="noai, noimageai">'
        '<meta name="tdm-reservation" content="1"></head></html>',
        {"X-Robots-Tag": "googlebot: noindex"},
    )
    assert ps.robots["robots"] == {"noai", "noimageai"}
    assert ps.robots["googlebot"] == {"noindex"}
    assert ps.tdm_reserved is True


def test_tdmrep_json_first_match():
    rules = S.parse_tdmrep_json(
        '[{"location":"/news/*","tdm-reservation":1,"tdm-policy":"https://ex.com/p.json"},'
        '{"location":"/*","tdm-reservation":0}]'
    )
    assert S.tdmrep_for_path(rules, "/news/a").reserved is True
    assert S.tdmrep_for_path(rules, "/blog/a").reserved is False


# ---------------- end to end ----------------

def test_train_denied_search_allowed_by_robots():
    fetch = site({
        O + "/robots.txt": Response(200, {}, "User-agent: GPTBot\nDisallow: /\n"),
        O + "/a": Response(200, {"Content-Type": "text/html"}, "<html></html>"),
    })
    c = Checker(fetch)
    d = c.check(O + "/a", "train")
    assert not d.allowed and d.reasons[0].source == "robots.txt" and "GPTBot" in d.reasons[0].detail
    assert c.check(O + "/a", "search").allowed


def test_content_signal_blocks_rag_only():
    fetch = site({
        O + "/robots.txt": Response(200, {}, "User-agent: *\nContent-Signal: search=yes, ai-input=no\nAllow: /\n"),
        O + "/a": Response(200, {"Content-Type": "text/html"}, ""),
    })
    c = Checker(fetch)
    assert c.check(O + "/a", Purpose.SEARCH).allowed
    assert not c.check(O + "/a", Purpose.RAG).allowed
    assert c.check(O + "/a", Purpose.TRAIN).allowed


def test_noai_meta_blocks_train_not_search():
    fetch = site({
        O + "/a": Response(200, {"Content-Type": "text/html; charset=utf-8"},
                           '<meta name="robots" content="noai">'),
    })
    c = Checker(fetch)
    assert not c.check(O + "/a", "train").allowed
    assert c.check(O + "/a", "search").allowed


def test_noimageai_only_for_images():
    page = Response(200, {"Content-Type": "text/html"}, '<meta name="robots" content="noimageai">')
    img = Response(200, {"Content-Type": "image/png", "X-Robots-Tag": "noimageai"}, "")
    c = Checker(site({O + "/a": page, O + "/i.png": img}))
    assert c.check(O + "/a", "train").allowed
    assert not c.check(O + "/i.png", "train").allowed


def test_tdm_header_and_ai_txt():
    fetch = site({
        O + "/ai.txt": Response(200, {}, "User-Agent: *\nDisallow: *.jpg\n"),
        O + "/x.jpg": Response(200, {"Content-Type": "image/jpeg"}, ""),
        O + "/t": Response(200, {"tdm-reservation": "1", "Content-Type": "text/html"}, ""),
    })
    c = Checker(fetch)
    assert not c.check(O + "/x.jpg", "train").allowed
    d = c.check(O + "/t", "train")
    assert not d.allowed and d.reasons[0].source == "tdm-header"
    assert c.check(O + "/t", "search").allowed  # TDM does not cover search indexing


def test_robots_5xx_means_disallow():
    c = Checker(site({O + "/robots.txt": Response(503)}))
    assert not c.check(O + "/a", "search").allowed


def test_custom_user_agent():
    fetch = site({
        O + "/robots.txt": Response(200, {}, "User-agent: MyBot\nDisallow: /\n"),
        O + "/a": Response(200, {}, ""),
    })
    c = Checker(fetch)
    assert not c.check(O + "/a", "train", user_agent="MyBot").allowed
    assert c.check(O + "/a", "train").allowed


def test_site_files_cached():
    calls = []

    def fetch(url):
        calls.append(url)
        return Response(404)

    c = Checker(fetch, check_page=False)
    c.check(O + "/a")
    c.check(O + "/b", "search")
    assert sum(u.endswith("/robots.txt") for u in calls) == 1


def test_robots_429_means_disallow():
    d = Checker(site({O + "/robots.txt": Response(429)})).check(O + "/a", "search")
    assert not d.allowed


def test_page_fetched_once_for_several_purposes():
    calls = []

    def fetch(url):
        calls.append(url)
        return Response(200, {"Content-Type": "text/html"}, "<html></html>") if url == O + "/a" else Response(404)

    c = Checker(fetch)
    for p in ("train", "search", "rag"):
        c.check(O + "/a", p)
    assert calls.count(O + "/a") == 1


def test_repeated_headers_are_kept():
    from email.message import Message
    from crawl_consent.core import _headers
    m = Message()
    m["X-Robots-Tag"] = "noindex"
    m["X-Robots-Tag"] = "noai"
    ps = S.parse_page(None, _headers(m))
    assert ps.robots["robots"] == {"noindex", "noai"}
