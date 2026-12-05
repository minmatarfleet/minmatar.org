import json
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from agent_access.keys import create_key
from agent_access.models import AgentKey, AgentRedditCall, AgentRedditSettings
from reddit.client import RedditClient

URL = "/api/agent/reddit/mcp"


def post_data(post_id="1abc234", subreddit="evejobs", **extra):
    return {
        "id": post_id,
        "subreddit": subreddit,
        "title": "LF corp, EUTZ",
        "author": "pilot",
        "created_utc": 1764500000,
        "permalink": f"/r/{subreddit}/comments/{post_id}/lf_corp/",
        "url": f"https://www.reddit.com/r/{subreddit}/comments/{post_id}/",
        "is_self": True,
        "selftext": "Looking for a home.",
        "score": 3,
        "num_comments": 2,
        **extra,
    }


def listing(*posts, after=None):
    return {
        "kind": "Listing",
        "data": {
            "after": after,
            "children": [{"kind": "t3", "data": p} for p in posts],
        },
    }


def comment(comment_id, body, author="someone", depth=0, replies=None):
    return {
        "kind": "t1",
        "data": {
            "id": comment_id,
            "parent_id": "t3_1abc234",
            "depth": depth,
            "author": author,
            "created_utc": 1764500100,
            "body": body,
            "score": 1,
            "replies": (
                {"kind": "Listing", "data": {"children": replies}}
                if replies
                else ""
            ),
        },
    }


class FakeResponse:
    def __init__(self, data, status=200):
        self.status_code = status
        self._data = data

    def json(self):
        return self._data


class RedditMcpTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.key, self.raw = create_key("test")
        self.responses = []
        self.requests = []
        patcher = mock.patch("agent_access.reddit_tools.RedditClient")
        client_class = patcher.start()
        self.addCleanup(patcher.stop)
        client_class.return_value.get.side_effect = self._get

    def _get(self, path, params=None, timeout=None):
        self.requests.append((path, params))
        return self.responses.pop(0) if self.responses else None

    def respond(self, data, status=200):
        self.responses.append(FakeResponse(data, status))

    def rpc(self, method, params=None, raw=None, **headers):
        body = {"jsonrpc": "2.0", "id": 1, "method": method}
        if params is not None:
            body["params"] = params
        return self.client.post(
            URL,
            data=json.dumps(body),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {raw or self.raw}",
            **headers,
        )

    def call(self, name, **arguments):
        response = self.rpc(
            "tools/call", {"name": name, "arguments": arguments}
        )
        self.assertEqual(response.status_code, 200)
        return response.json()["result"]

    def ok(self, name, **arguments) -> dict:
        result = self.call(name, **arguments)
        self.assertFalse(result["isError"], result)
        return result["structuredContent"]

    def refused(self, name, **arguments) -> str:
        result = self.call(name, **arguments)
        self.assertTrue(result["isError"], result)
        return result["content"][0]["text"]


class AuthTests(RedditMcpTestCase):
    def test_no_key_is_not_found(self):
        response = self.client.post(
            URL, data="{}", content_type="application/json"
        )
        self.assertEqual(response.status_code, 404)

    def test_revoked_key_is_not_found(self):
        AgentKey.objects.filter(pk=self.key.pk).update(
            revoked_at=timezone.now()
        )
        self.assertEqual(self.rpc("ping").status_code, 404)

    def test_browser_requests_are_refused(self):
        response = self.rpc("ping", HTTP_ORIGIN="https://evil.example")
        self.assertEqual(response.status_code, 403)

    def test_kill_switch(self):
        AgentRedditSettings.objects.update_or_create(
            pk=1, defaults={"enabled": False}
        )
        self.assertEqual(self.rpc("ping").status_code, 403)

    def test_initialize_names_the_reddit_server(self):
        result = self.rpc(
            "initialize", {"protocolVersion": "2025-06-18"}
        ).json()["result"]
        self.assertEqual(result["serverInfo"]["name"], "minmatar-reddit")
        tools = self.rpc("tools/list").json()["result"]["tools"]
        self.assertEqual(
            [t["name"] for t in tools],
            [
                "list_subreddits",
                "list_new",
                "search",
                "get_post",
                "list_user_posts",
            ],
        )
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))


class SubredditTests(RedditMcpTestCase):
    def test_lists_the_allowed_subreddits(self):
        result = self.ok("list_subreddits")
        self.assertEqual(
            result["subreddits"], ["evejobs", "eve", "MinmatarFleet"]
        )

    def test_list_new(self):
        self.respond(listing(post_data(), after="t3_1abc234"))
        result = self.ok("list_new", subreddit="r/EveJobs", limit=500)
        self.assertEqual(
            self.requests,
            [("/r/evejobs/new", {"limit": 100, "raw_json": 1})],
        )
        post = result["posts"][0]
        self.assertEqual(post["id"], "1abc234")
        self.assertEqual(
            post["url"],
            "https://www.reddit.com/r/evejobs/comments/1abc234/lf_corp/",
        )
        self.assertEqual(post["text"], "Looking for a home.")
        self.assertTrue(post["created"].startswith("2025-11-30"))
        self.assertEqual(result["after"], "t3_1abc234")
        call = AgentRedditCall.objects.get()
        self.assertEqual(
            (call.tool, call.subreddit, call.reddit_status, call.ok),
            ("list_new", "evejobs", 200, True),
        )

    def test_other_subreddits_are_refused(self):
        error = self.refused("list_new", subreddit="AskReddit")
        self.assertIn("not an allowed subreddit", error)
        self.assertEqual(self.requests, [])
        call = AgentRedditCall.objects.get()
        self.assertFalse(call.ok)
        self.assertIsNone(call.reddit_status)

    def test_list_text_is_cut(self):
        self.respond(listing(post_data(selftext="x" * 900)))
        post = self.ok("list_new", subreddit="eve")["posts"][0]
        self.assertEqual(len(post["text"]), 500)
        self.assertTrue(post["text_cut"])

    def test_bad_after_is_refused(self):
        error = self.refused("list_new", subreddit="eve", after="&q=x")
        self.assertIn("after", error)

    def test_search(self):
        self.respond(listing(post_data()))
        self.ok("search", subreddit="evejobs", query="lf corp", time="week")
        path, params = self.requests[0]
        self.assertEqual(path, "/r/evejobs/search")
        self.assertEqual(params["q"], "lf corp")
        self.assertEqual(params["restrict_sr"], 1)
        self.assertEqual(params["t"], "week")

    def test_search_needs_a_query(self):
        self.assertIn(
            "query", self.refused("search", subreddit="evejobs", query=" ")
        )

    def test_answers_are_cached(self):
        self.respond(listing(post_data()))
        self.ok("list_new", subreddit="evejobs")
        self.ok("list_new", subreddit="evejobs")
        self.assertEqual(len(self.requests), 1)
        statuses = list(
            AgentRedditCall.objects.order_by("id").values_list(
                "reddit_status", flat=True
            )
        )
        self.assertEqual(statuses, [200, None])


class GetPostTests(RedditMcpTestCase):
    def thread(self, subreddit="evejobs", comments=None):
        self.respond(
            [
                listing(post_data(subreddit=subreddit, selftext="y" * 7000)),
                {
                    "kind": "Listing",
                    "data": {"children": comments or []},
                },
            ]
        )

    def test_reads_a_post_and_its_comments_in_order(self):
        self.thread(
            comments=[
                comment(
                    "c1",
                    "Try Soltech",
                    author="MinmatarFleet",
                    replies=[comment("c2", "Thanks!", "pilot", depth=1)],
                ),
                comment("c3", "Come to null"),
                {"kind": "more", "data": {"count": 7}},
            ]
        )
        url = "https://www.reddit.com/r/evejobs/comments/1ABC234/lf_corp/"
        result = self.ok("get_post", post=url)
        self.assertEqual(self.requests[0][0], "/comments/1abc234")
        self.assertEqual(len(result["post"]["text"]), 6000)
        self.assertEqual(
            [(c["id"], c["author"], c["depth"]) for c in result["comments"]],
            [
                ("c1", "MinmatarFleet", 0),
                ("c2", "pilot", 1),
                ("c3", "someone", 0),
            ],
        )
        self.assertEqual(result["comments_not_shown"], 7)

    def test_accepts_ids(self):
        self.thread()
        self.ok("get_post", post="t3_1abc234")
        self.assertEqual(self.requests[0][0], "/comments/1abc234")

    def test_share_links_are_refused(self):
        error = self.refused(
            "get_post", post="https://www.reddit.com/r/evejobs/s/AbCdEf"
        )
        self.assertIn("Share links", error)

    def test_posts_outside_the_allowlist_are_refused(self):
        self.thread(subreddit="AskReddit")
        error = self.refused("get_post", post="1abc234")
        self.assertIn("r/AskReddit", error)

    def test_reddit_errors_are_tool_errors(self):
        self.respond({}, status=404)
        self.assertIn("404", self.refused("get_post", post="1abc234"))
        self.assertEqual(AgentRedditCall.objects.get().reddit_status, 404)

    def test_no_credentials(self):
        self.assertIn(
            "no Reddit credentials", self.refused("get_post", post="1abc234")
        )


class UserPostsTests(RedditMcpTestCase):
    def test_only_posts_in_allowed_subreddits(self):
        self.respond(
            listing(
                post_data("1aaa111", "evejobs"),
                post_data("1bbb222", "gaming"),
                post_data("1ccc333", "Eve"),
            )
        )
        result = self.ok("list_user_posts", username="u/MinmatarFleet")
        self.assertEqual(self.requests[0][0], "/user/MinmatarFleet/submitted")
        self.assertEqual(
            [p["id"] for p in result["posts"]], ["1aaa111", "1ccc333"]
        )
        self.assertEqual(result["elsewhere"], 1)

    def test_bad_username_is_refused(self):
        self.assertIn(
            "username",
            self.refused("list_user_posts", username="../api/v1/me"),
        )


class RateLimitTests(RedditMcpTestCase):
    def test_per_minute_limit(self):
        AgentRedditSettings.objects.update_or_create(
            pk=1, defaults={"calls_per_minute": 1}
        )
        self.respond(listing(post_data()))
        self.ok("list_new", subreddit="evejobs")
        error = self.refused("list_new", subreddit="eve")
        self.assertIn("rate limit", error)
        self.assertEqual(len(self.requests), 1)


class RedditClientGetTests(TestCase):
    @mock.patch("reddit.client.requests.get")
    @mock.patch("reddit.client.password_access_token", return_value="tok")
    def test_get_calls_oauth_reddit_with_the_token(self, token, get):
        get.return_value = FakeResponse({"ok": True})
        response = RedditClient().get("/r/evejobs/new", {"limit": 5})
        self.assertEqual(response.json(), {"ok": True})
        args, kwargs = get.call_args
        self.assertEqual(args[0], "https://oauth.reddit.com/r/evejobs/new")
        self.assertEqual(kwargs["params"], {"limit": 5})
        self.assertEqual(kwargs["headers"]["Authorization"], "bearer tok")
        token.assert_called_once()


class RemovedContentTests(RedditMcpTestCase):
    """The alliance account moderates some subreddits; agents still see only
    what the public sees."""

    def test_removed_posts_are_left_out_of_listings(self):
        self.respond(
            listing(
                post_data("1aaa111"),
                post_data("1bbb222", removed_by_category="moderator"),
            )
        )
        result = self.ok("list_new", subreddit="evejobs")
        self.assertEqual([p["id"] for p in result["posts"]], ["1aaa111"])

    def test_a_removed_post_is_refused(self):
        self.respond(
            [
                listing(post_data(banned_by="mod")),
                {"kind": "Listing", "data": {"children": []}},
            ]
        )
        self.assertIn("removed", self.refused("get_post", post="1abc234"))

    def test_removed_comments_are_blanked(self):
        hidden = comment("c1", "spam text", author="spammer")
        hidden["data"]["removed"] = True
        self.respond(
            [
                listing(post_data()),
                {"kind": "Listing", "data": {"children": [hidden]}},
            ]
        )
        row = self.ok("get_post", post="1abc234")["comments"][0]
        self.assertEqual((row["text"], row["author"]), ("[removed]", ""))
