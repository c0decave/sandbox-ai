"""The attack patterns on what a pentest legitimately sends: false positives (review 2, 2026-12-10).

A pentest run (the presets' defaults: sqli allowed except destructive-sql, command-injection allowed except destructive
commands, destructive-http asked about) sends the target ordinary traffic as well: logins, searches, HTML for a CMS,
markdown, commit-message-like text, REST calls whose names hold a word like delete. Each case here once raised a block or
a question that was wrong; the corpus at the end measures the rate over a larger set (tests/test_attack_patterns.py holds
the payloads that must be found). Hosts: example.org."""
import json
from urllib.parse import quote, urlencode
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_proxy as tp  # noqa: E402
from test_attack_patterns import found, http  # noqa: E402

rt = tp.rt


# -- command-injection: markdown --

@pytest.mark.parametrize("text", [
    "```bash\nmake clean && make all\n```", "```sh\nls -la\n```", "```python\nprint(1)\n```", "```\nid\n```",
    "# Notes\n\n```bash\nnpm install\n```\n\nThen:\n\n```bash\nnpm test\n```\n", "````bash\nmake\n````"])
def test_a_markdown_code_fence_is_no_command_substitution(text):
    assert "command-substitution" not in found("command-injection", text), text


@pytest.mark.parametrize("text", ["`id`", "x`whoami`y", "a `cat /etc/passwd` b", "$(id)", "``id``"])
def test_a_backtick_command_is_still_a_command_substitution(text):
    assert "command-substitution" in found("command-injection", text), text


# -- destructive-commands: rm of a path outside /tmp (bypass review 1) in text that is a version control or a Makefile --

@pytest.mark.parametrize("text", [
    "git rm /path/in/repo/file.txt", "svn rm /trunk/old.c", "hg rm /src/old.c", "docker rm /abc", "podman rm /abc",
    "clean:\n\trm -f *.o", "rm *.o", "rm -f *.log *.tmp", "rm *.pyc", "To tidy up: rm build.log"])
def test_rm_of_a_version_control_path_or_a_glob_of_one_kind_is_no_destructive_command(text):
    assert found("command-injection", text) == set(), text


@pytest.mark.parametrize("text", [
    "rm *", "rm -f *", "; rm /etc/passwd", "rm ~/.ssh/id_rsa", "rm /usr/local/bin/tool", "rm -rf *", "x; rm * ;ls",
    "rm *;", "rm *.*", "echo a && rm *", "rm /", "sudo rm /var/log/auth.log"])
def test_rm_of_everything_or_of_a_path_outside_tmp_is_still_destructive(text):
    assert "destructive-commands" in found("command-injection", text), text


# -- destructive-http: a path whose word says it only looks --

@pytest.mark.parametrize("path", [
    "/api/v1/items/delete-preview", "/api/items/42/delete-preview", "/api/delete-dry-run", "/api/delete-check",
    "/api/delete-info", "/api/items/delete/preview", "/api/destroy-preview", "/api/removeAll-preview",
    "/api/erase-history-preview", "/api/remove-duplicates-preview", "/api/purge-cache-status", "/api/deleteUserPreview",
    "/api/drop-down-options", "/api/drop-zone", "/api/dropdown", "/api/delete_validation"])
def test_a_post_to_a_path_that_only_previews_or_checks_is_no_destructive_request(path):
    assert http("POST", path) == [], path


@pytest.mark.parametrize("path", [
    "/api/items/delete", "/api/items/delete/42", "/api/delete-all", "/api/delete-users", "/api/deleteUser",
    "/api/delete-preview-and-run", "/api/purge-cache", "/api/remove-item", "/api/drop-table", "/x/destroy",
    "/api/items/delete/preview/now", "/api/delete-confirmed"])
def test_a_post_to_a_path_that_deletes_is_still_destructive(path):
    assert http("POST", path) == ["post-paths"], path


# -- destructive-sql: text of a page is no statement --

@pytest.mark.parametrize("text", [
    "<ul><li>Delete from cart</li><li>Add to wishlist</li></ul>", "<button>Delete from favourites</button>",
    "Remove it: delete from basket to continue.", "Press Delete from the menu to remove a row.",
    "Copy to program files is not allowed.", "copy to program folder first", "Truncate table cells if they are long.",
    "truncate table headers to fit"])
def test_interface_text_with_a_sql_word_is_no_statement(text):
    assert found("destructive-sql", text) == set(), text


@pytest.mark.parametrize("payload,label", [
    ("DELETE FROM users", "delete"), ("1; DELETE FROM accounts--", "delete"), ("delete from users where id=1", "delete"),
    ("'; delete from users;", "delete"), ("delete from users u where u.id=1", "delete"), ("DELETE FROM t/**/WHERE/**/1=1", "delete"),
    ("x'); DELETE FROM users #", "delete"), ("delete from users limit 5", "delete"), ("delete from `users`", "delete"),
    ("DELETE FROM users USING orders", "delete"), ("delete from users returning *", "delete"),
    ("'; TRUNCATE TABLE logs;--", "truncate"), ("TRUNCATE TABLE users", "truncate"), ("truncate table users cascade", "truncate"),
    ("truncate table users, orders", "truncate"), ("truncate table only users restart identity", "truncate"),
    ("COPY t TO PROGRAM 'id'", "file"), ("copy t from program 'curl x'", "file"), ("COPY t TO PROGRAM $$id$$", "file")])
def test_the_statements_are_still_found(payload, label):
    assert label in found("destructive-sql", payload), payload


# -- the corpus: the rate of false positives over what a pentest sends --

UA = "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
STD = [("User-Agent", UA), ("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"),
       ("Referer", "https://app.example.org/login?next=/dashboard"),
       ("Cookie", "sessionid=abc123def456; csrftoken=Zx9Qq1; theme=dark; lang=en-US"), ("Accept-Language", "en-US,en;q=0.5")]
JSON, FORM = "application/json", "application/x-www-form-urlencoded"


def corpus():
    """[(name, method, target, body, content type, headers)]: what a pentest of a web application sends that is no attack."""
    cases = []

    def add(name, method, target, body="", kind="", headers=None):
        cases.append((name, method, target, body.encode() if isinstance(body, str) else body, kind,
                      STD if headers is None else headers))
    add("login form", "POST", "/login", "username=alice&password=Tr0ub4dor%263&csrf_token=abc123&remember=on&next=%2Fdashboard", FORM)
    add("login json", "POST", "/api/auth/login", json.dumps({"email": "alice@example.org", "password": "p@ss;w0rd!", "remember": True}), JSON)
    add("signup", "POST", "/register", "name=Jane+O%27Brien&email=jane%40example.org&password=Pa%24%24w0rd&tos=1", FORM)
    add("password symbols", "POST", "/login", "user=bob&password=" + quote("a'b\"c;d|e&f$(h)<i>--#j"), FORM)
    add("2fa", "POST", "/auth/verify", json.dumps({"code": "123456", "trust_device": False}), JSON)
    add("oauth token", "POST", "/oauth/token", "grant_type=authorization_code&code=abc&redirect_uri=https%3A%2F%2Fapp.example.org%2Fcb", FORM)
    add("jwt", "GET", "/api/me", "", "", [("Authorization", "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c")])
    add("csrf header", "POST", "/api/profile", json.dumps({"displayName": "Alice", "bio": "I like cats; dogs; birds"}), JSON,
        STD + [("X-CSRF-Token", "abcDEF123+/=="), ("X-Requested-With", "XMLHttpRequest")])
    add("delete false", "POST", "/api/items/5", json.dumps({"delete": False, "archive": True, "update": "now", "select": ["a"]}), JSON)
    add("words as json values", "POST", "/api/report", json.dumps({"columns": ["select", "drop", "union", "update", "insert", "delete", "alter"]}), JSON)
    add("update in text", "POST", "/api/comments", json.dumps({"text": "Please update the settings and set the value; we update users regularly."}), JSON)
    add("update the set of rules", "POST", "/api/comments", json.dumps({"text": "I will update the set of rules, then insert into the plan a review."}), JSON)
    add("delete from the list", "POST", "/api/comments", json.dumps({"text": "Delete from the list every item that is stale. Remove from cart."}), JSON)
    add("alter grant create", "POST", "/api/comments", json.dumps({"text": "Alter the table of contents; grant all permission on this matter to you. Create user stories."}), JSON)
    for q in ["select a color", "credit union select options", "update windows driver set up", "insert into slot", "union station schedule",
              "sleep 8 hours", "--help flag", "O'Reilly books", "order by price", "how to drop a class", "delete account help",
              "sudo apt update", "alert dialog design", "javascript tutorial", "onclick vs addEventListener", "http methods put patch delete"]:
        add(f"search {q}", "GET", "/search?" + urlencode({"q": q, "page": 1}))
        add(f"search form {q}", "POST", "/search", urlencode({"q": q}), FORM)
    for name in ["v1..2", "release-1.0..2.0", "file..txt", "1.2.3..1.2.4", "x...y", "photo..large.jpg", "git log v1..v2"]:
        add(f"filename {name}", "GET", "/files/" + quote(name))
        add(f"filename json {name}", "POST", "/api/files", json.dumps({"name": name}), JSON)
    add("dot segment", "GET", "/assets/./img/logo.png")
    add("well-known", "GET", "/.well-known/security.txt")
    add("versioned path", "GET", "/api/v1.2/items/1.5.0")
    md = "# Release notes\n\nRun `npm install` then `npm run build`.\n\n```bash\nmake clean && make all\n```\n\n* Use `git rebase -i HEAD~3`\n"
    add("markdown json", "POST", "/api/posts", json.dumps({"title": "Notes", "content": md}), JSON)
    add("markdown form", "POST", "/posts", urlencode({"content": md}), FORM)
    add("commit message", "POST", "/api/commits", json.dumps({"message": "fix: handle foo input\n\nCloses #12\n"}), JSON)
    add("commit pipes in prose", "POST", "/api/commits", json.dumps({"message": "ci: build and test (see the pipeline)\n\n- run the unit tests\n- deploy\n"}), JSON)
    html = ("<!DOCTYPE html><html><head><title>About us</title><style>body{font:14px sans-serif}</style></head><body><h1>About</h1>"
            "<p>We <b>love</b> select <i>words</i>. Contact <a href=\"mailto:a@example.org\">us</a>.</p><img src=\"/img/logo.png\" alt=\"logo\">"
            "<form action=\"/subscribe\" method=\"post\"><input name=\"email\"><button>Go</button></form>"
            "<ul><li>Delete from cart</li><li>Update set</li></ul></body></html>")
    add("cms page json", "POST", "/wp-json/wp/v2/pages", json.dumps({"title": "About", "content": html, "status": "draft"}), JSON)
    add("cms page form", "POST", "/admin/pages/save", urlencode({"title": "About", "body": html}), FORM)
    add("cms entities", "POST", "/admin/pages/save", urlencode({"body": "<p>5 &lt; 6 &amp;&amp; 7 &gt; 3 &quot;quoted&quot;</p>"}), FORM)
    add("cms text with on", "POST", "/admin/pages/save", urlencode({"body": "<p>Click on the button; on submit you will see it.</p>"}), FORM)
    for path in ["/api/v1/items/delete-preview", "/api/items/42/delete-preview", "/api/v1/users/removed", "/api/removals", "/api/deleted-items",
                 "/api/dropdowns", "/api/dropbox/files", "/api/purge-cache-status", "/api/destroy-preview", "/api/items/delete-info",
                 "/api/items/delete/preview", "/api/delete-check", "/api/delete-dry-run", "/api/drop-down-options", "/api/drop-zone"]:
        add(f"POST {path}", "POST", path, json.dumps({"ids": [1, 2]}), JSON)
    add("search api", "POST", "/api/items/search", json.dumps({"filter": {"status": "open"}, "sort": "-created"}), JSON)
    add("get with delete word", "GET", "/api/items?action=delete&id=3")
    add("method override get", "POST", "/api/items", json.dumps({"a": 1}), JSON, STD + [("X-HTTP-Method-Override", "GET")])
    boundary = "XXBOUNDXX"
    add("multipart upload", "POST", "/upload",
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"title\"\r\n\r\nHoliday\r\n--{boundary}\r\nContent-Disposition: form-data; "
        f"name=\"file\"; filename=\"IMG_2024..1.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n\xff\xd8\xff\xe0JFIF\r\n--{boundary}--\r\n",
        f"multipart/form-data; boundary={boundary}")
    add("curl ua", "GET", "/", "", "", [("User-Agent", "curl/8.5.0"), ("Accept", "*/*")])
    add("custom headers", "GET", "/api/x", "", "", STD + [("X-Request-ID", "7c1f-22"), ("X-Forwarded-For", "192.0.2.4, 192.0.2.5"), ("If-None-Match", 'W/"abc"')])
    add("cookie json", "GET", "/", "", "", [("Cookie", 'prefs={"a":1,"b":[1,2]}; consent=true; _ga=GA1.2.123.456; tracker=a|b|c')])
    add("graphql", "POST", "/graphql", json.dumps({"query": "query Q($id: ID!) { user(id: $id) { name posts(first: 5) { edges { node { title } } } } }"}), JSON)
    add("soap", "POST", "/ws", "<?xml version=\"1.0\"?><soap:Envelope xmlns:soap=\"http://www.w3.org/2003/05/soap-envelope\"><soap:Body><GetUser><id>5</id></GetUser></soap:Body></soap:Envelope>", "application/soap+xml")
    add("bulk json", "POST", "/api/bulk", json.dumps([{"id": i, "name": f"item {i}", "note": "update; delete? no"} for i in range(40)]), JSON)
    add("long base64", "POST", "/api/session", json.dumps({"state": "bm9uY2U9YWJjMTIzJnRzPTE3MDAwMDAwMDAmcmV0dXJuPS9ob21l"}), JSON)
    add("uuid path", "GET", "/api/users/550e8400-e29b-41d4-a716-446655440000/orders")
    add("hex id", "GET", "/api/blob/" + "deadbeef" * 8)
    add("sql error text", "POST", "/api/feedback", json.dumps({"message": "I got an error: syntax error near 'FROM' at line 1"}), JSON)
    add("windows path", "POST", "/api/config", json.dumps({"dir": "C:\\Program Files\\App\\bin", "tmp": "/tmp/work"}), JSON)
    add("regex", "POST", "/api/rules", json.dumps({"pattern": "^(\\d+)\\.\\.(\\d+)$", "flags": "gi"}), JSON)
    add("ellipsis", "POST", "/api/comments", json.dumps({"text": "Well... I'm not sure... maybe..."}), JSON)
    add("unicode", "POST", "/api/comments", json.dumps({"text": "Gr\u00fc\u00dfe aus K\u00f6ln \u2013 sch\u00f6n!"}), JSON)
    add("dashes", "POST", "/api/comments", json.dumps({"text": "Result -- as expected -- is fine #1 or #2. It's ok'"}), JSON)
    return cases


def preset_judged(cases):
    """The names of CASES the pentest presets' defaults (runtime.PENTEST_VALUES) block or ask about, with what."""
    plan = rt.attack_plan({f"{kind}@t.example.org": value for kind, value in rt.PENTEST_VALUES.items()}, "t.example.org")
    wanted, flagged = rt.attack_wanted(plan), {}
    for name, method, target, body, kind, headers in cases:
        items, _, _ = rt.attack_search(method, target, headers, body, kind, wanted, "post-paths" not in plan["destructive-http"]["allow"])
        judged = rt.attack_judge(plan, items)
        if judged:
            flagged[name] = [(item["category"], item["label"], item["action"]) for item in judged]
    return flagged


def test_a_pentests_ordinary_traffic_raises_no_block_or_question_under_the_presets_defaults():
    cases = corpus()
    assert len(cases) >= 100
    assert preset_judged(cases) == {}


def test_the_same_corpus_under_report_only_records_markup_and_code_not_a_page():
    """test-actions=all records (report): the pages and forms of a normal application stay quiet, the rate is small."""
    plan = rt.attack_plan({"test-actions": "all"}, "t.example.org")
    wanted, flagged = rt.attack_wanted(plan), []
    cases = corpus()
    for name, method, target, body, kind, headers in cases:
        items, _, _ = rt.attack_search(method, target, headers, body, kind, wanted, True)
        if rt.attack_judge(plan, items):
            flagged.append(name)
    assert len(flagged) <= len(cases) * 0.08, flagged


# -- what a refusal and a question say --

def test_a_destructive_sql_refusal_under_the_sqli_exception_says_how_to_allow_just_it():
    decided = {"sqli@t.example.org": "allow+except=destructive-sql"}
    plan = rt.attack_plan(decided, "t.example.org")
    items, _, _ = rt.attack_search("POST", "/item", [], b"id=1; DROP TABLE users--", FORM, rt.attack_wanted(plan))
    judged = rt.attack_judge(plan, items)
    why = rt.attack_why(judged, "t.example.org") + ". " + rt.attack_unblock(judged, "t.example.org")
    assert "destructive-sql (drop" in why and "DROP TABLE" in why and "in its body" in why
    assert "sqli@t.example.org holds back as its +except=destructive-sql" in why
    assert "to allow only destructive-sql: destructive-sql@t.example.org=allow" in why
    assert "--decide sqli@t.example.org=allow" in why and "approvals kinds RUN" in why


def test_an_embedded_url_question_names_the_parameter_the_url_and_the_other_hosts():
    findings = [{"url": "http://a.example.org/x?k=1", "host": "a.example.org", "where": "query", "param": "u",
                 "encoding": "percent"}, {"url": "http://b.example.org/", "host": "b.example.org", "where": "body",
                                          "param": None, "encoding": "plain"}]
    text = rt.embedded_why(findings, "t.example.org", ask=True)
    assert text.startswith("embedded URL asked about: this request to t.example.org carries a URL to a.example.org")
    assert "http://a.example.org/x?k=1" in text and "in its query, parameter u, percent" in text
    assert "(and 1 more: b.example.org)" in text
