"""Tests for Reddit/YouTube → EvePost import helpers."""

from datetime import datetime, timezone as dt_timezone
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User

from app.test import TestCase
from creators.models import (
    CreatorAccount,
    CreatorAccountStatus,
    CreatorProvider,
)
from creators.post_import import (
    ImportCandidate,
    apply_imports,
    candidate_from_reddit,
    classify_reddit,
    collect_candidates,
    fetch_youtube_window,
    import_recent_creator_posts,
    parse_youtube_playlist_item,
    partition_candidates,
    parse_reddit_child,
    reddit_image_url,
    reddit_image_urls,
    reddit_post_content,
    rewrite_reddit_inline_images,
    youtube_post_content,
)
from creators.reddit_media_backfill import backfill_reddit_media
from posts.models import EvePost, EveTag


def _published():
    return datetime(2026, 8, 20, 12, 0, tzinfo=dt_timezone.utc)


class CreatorPostImportTestCase(TestCase):
    def test_reddit_image_url_unescapes_preview(self):
        url = reddit_image_url(
            {
                "url": "https://www.reddit.com/r/Eve/comments/abc/",
                "preview": {
                    "images": [
                        {
                            "source": {
                                "url": "https://preview.redd.it/x.png?width=100&amp;s=1"
                            }
                        }
                    ]
                },
            }
        )
        self.assertEqual(url, "https://preview.redd.it/x.png?width=100&s=1")

    def test_gallery_keeps_every_image_in_order(self):
        data = {
            "gallery_data": {"items": [{"media_id": "b"}, {"media_id": "a"}]},
            "media_metadata": {
                "a": {"s": {"u": "https://preview.redd.it/a.png?w=1&amp;s=2"}},
                "b": {"s": {"u": "https://preview.redd.it/b.png"}},
            },
        }
        self.assertEqual(
            reddit_image_urls(data),
            [
                "https://preview.redd.it/b.png",
                "https://preview.redd.it/a.png?w=1&s=2",
            ],
        )
        content = reddit_post_content(
            permalink="https://www.reddit.com/r/Eve/comments/g1/x/",
            image_url="https://preview.redd.it/b.png",
            selftext="",
            image_urls=reddit_image_urls(data),
        )
        self.assertEqual(content.count("![image]("), 2)

    def test_reddit_video_imports_as_reddit_player(self):
        item = parse_reddit_child(
            {
                "id": "1xnjsr1",
                "created_utc": _published().timestamp(),
                "title": "Goons foolproof plan",
                "permalink": "/r/Eve/comments/1xnjsr1/goons_foolproof_plan/",
                "url": "https://v.redd.it/abc123",
                "subreddit": "Eve",
                "is_video": True,
                "secure_media": {"reddit_video": {"hls_url": "x"}},
                "preview": {
                    "images": [
                        {
                            "source": {
                                "url": "https://external-preview.redd.it/p.png"
                            }
                        }
                    ]
                },
            },
            datetime(2020, 1, 1, tzinfo=dt_timezone.utc),
        )
        self.assertEqual(
            item["video_embed_url"],
            "https://embed.reddit.com/r/Eve/comments/1xnjsr1/goons_foolproof_plan/"
            "?embed=true&theme=dark",
        )
        content = candidate_from_reddit(
            {**item, "subreddit": "eve"}, "creator"
        ).content
        # The still stays as the card image; the player plays it.
        self.assertIn(
            '<div class="hidden">\n![image](https://external-preview.redd.it/p.png)',
            content,
        )
        self.assertIn('<iframe class="reddit-embed"', content)
        self.assertIn("[Posted on Reddit](", content)

    def test_reddit_image_url_prefers_i_reddit(self):
        url = reddit_image_url({"url": "https://i.redd.it/poster.png"})
        self.assertEqual(url, "https://i.redd.it/poster.png")

    def test_classify_youtube_link_on_reddit_is_videos(self):
        tag, skip = classify_reddit(
            {
                "subreddit": "eve",
                "title": "AT XXII SUPER FEEDERS",
                "post_hint": "rich:video",
                "is_self": False,
                "link_url": "https://www.youtube.com/watch?v=09-PtM6K3Xs",
            }
        )
        self.assertEqual(tag, "Videos")
        self.assertIsNone(skip)

    def test_reddit_youtube_link_uses_lite_youtube_content(self):
        candidate = candidate_from_reddit(
            {
                "id": "1w56c27",
                "title": "AT XXII SUPER FEEDERS",
                "permalink": (
                    "https://www.reddit.com/r/Eve/comments/"
                    "1w56c27/at_xxii_super_feeders/"
                ),
                "link_url": "https://www.youtube.com/watch?v=09-PtM6K3Xs",
                "subreddit": "eve",
                "is_self": False,
                "post_hint": "rich:video",
                "removed": False,
                "selftext": "",
                "image_url": "https://external-preview.redd.it/x.jpeg",
                "published_at": _published(),
            },
            self.user.username,
        )
        self.assertEqual(candidate.suggested_tag, "Videos")
        self.assertIn('videoid="09-PtM6K3Xs"', candidate.content)
        self.assertIn(
            "i.ytimg.com/vi/09-PtM6K3Xs/maxresdefault.jpg", candidate.content
        )
        self.assertNotIn("external-preview.redd.it", candidate.content)

    def test_classify_image_on_eve_is_propaganda(self):
        tag, skip = classify_reddit(
            {
                "subreddit": "eve",
                "title": "Green numbers go brrr",
                "post_hint": "image",
                "is_self": False,
                "image_url": "https://i.redd.it/x.png",
            }
        )
        self.assertEqual(tag, "Propaganda")
        self.assertIsNone(skip)

    def test_classify_aar_is_dispatches(self):
        tag, skip = classify_reddit(
            {
                "subreddit": "eve",
                "title": "AAR: 350B DOWN IN KAMELA",
                "post_hint": "",
                "is_self": True,
            }
        )
        self.assertEqual(tag, "Dispatches")
        self.assertIsNone(skip)

    def test_classify_self_post_is_dispatches(self):
        tag, skip = classify_reddit(
            {
                "subreddit": "eve",
                "title": "The problem with loyalty points",
                "post_hint": "",
                "is_self": True,
            }
        )
        self.assertEqual(tag, "Dispatches")
        self.assertIsNone(skip)

    def test_rewrite_reddit_preview_urls_to_markdown_images(self):
        bare = rewrite_reddit_inline_images(
            "Hello\n\nhttps://preview.redd.it/abc.png?width=100&s=1\n\nBye"
        )
        self.assertIn(
            "![image](https://preview.redd.it/abc.png?width=100&s=1)", bare
        )
        linked = rewrite_reddit_inline_images(
            "[Source: Warlock](https://preview.redd.it/xyz.png?width=10)"
        )
        self.assertEqual(
            linked,
            "![Source: Warlock](https://preview.redd.it/xyz.png?width=10)",
        )
        external = rewrite_reddit_inline_images(
            "https://external-preview.redd.it/abc.jpg?width=10"
        )
        self.assertEqual(
            external,
            "![image](https://external-preview.redd.it/abc.jpg?width=10)",
        )

    def test_classify_skips_other_subreddits(self):
        tag, skip = classify_reddit(
            {
                "subreddit": "funny",
                "title": "meme",
                "is_self": False,
                "post_hint": "image",
            }
        )
        self.assertEqual(skip, "subreddit:funny")
        self.assertEqual(tag, "Propaganda")

    def test_reddit_and_youtube_content_shapes(self):
        reddit = reddit_post_content(
            permalink="https://www.reddit.com/r/Eve/comments/abc/title/",
            image_url="https://i.redd.it/x.png",
            selftext="",
        )
        self.assertIn("![image](https://i.redd.it/x.png)", reddit)
        self.assertIn("comments/abc/", reddit)
        youtube = youtube_post_content("SK0jimasEuc")
        self.assertIn('videoid="SK0jimasEuc"', youtube)
        self.assertIn("i.ytimg.com/vi/SK0jimasEuc/maxresdefault.jpg", youtube)

    def test_partition_skips_existing_youtube_and_title(self):
        EvePost.objects.create(
            title="Existing video",
            state="published",
            seo_description="x",
            slug="existing-video",
            content=youtube_post_content("SK0jimasEuc"),
            user=self.user,
        )
        EvePost.objects.create(
            title="Green numbers go brrr",
            state="published",
            seo_description="x",
            slug="green",
            content="body",
            user=self.user,
        )
        youtube = ImportCandidate(
            provider=CreatorProvider.YOUTUBE,
            external_id="SK0jimasEuc",
            title="AT XXII Ad",
            url="https://www.youtube.com/watch?v=SK0jimasEuc",
            published_at=_published(),
            suggested_tag="Videos",
            content=youtube_post_content("SK0jimasEuc"),
            seo_description="AT",
            author_username=self.user.username,
        )
        reddit = ImportCandidate(
            provider=CreatorProvider.REDDIT,
            external_id="1vlhgk0",
            title="Green numbers go brrr",
            url="https://www.reddit.com/r/Eve/comments/1vlhgk0/green_numbers_go_brrr/",
            published_at=_published(),
            suggested_tag="Propaganda",
            content="![image](https://i.redd.it/x.png)",
            seo_description="Green",
            author_username=self.user.username,
        )
        fresh = ImportCandidate(
            provider=CreatorProvider.REDDIT,
            external_id="1vyvwvo",
            title="Supply and Trade",
            url="https://www.reddit.com/r/Eve/comments/1vyvwvo/supply/",
            published_at=_published(),
            suggested_tag="Propaganda",
            content="![image](https://i.redd.it/y.png)\n",
            seo_description="Supply",
            author_username=self.user.username,
        )
        to_import, skipped = partition_candidates(
            [youtube, reddit, fresh],
            posts=EvePost.objects.all(),
        )
        self.assertEqual([c.title for c in to_import], ["Supply and Trade"])
        reasons = {c.skip_reason for c in skipped}
        self.assertEqual(reasons, {"existing_youtube", "existing_title"})

    def test_a_video_and_its_reddit_post_in_one_run_import_once(self):
        video = ImportCandidate(
            provider=CreatorProvider.YOUTUBE,
            external_id="SK0jimasEuc",
            title="Battle of Amamake II",
            url="https://www.youtube.com/watch?v=SK0jimasEuc",
            published_at=_published(),
            suggested_tag="Videos",
            content=youtube_post_content("SK0jimasEuc"),
            seo_description="Amamake",
            author_username=self.user.username,
        )
        reddit = ImportCandidate(
            provider=CreatorProvider.REDDIT,
            external_id="1abcd",
            title="Battle of Amamake II",
            url="https://www.youtube.com/watch?v=SK0jimasEuc",
            published_at=_published(),
            suggested_tag="Videos",
            content=youtube_post_content("SK0jimasEuc")
            + "\n\n[Posted on Reddit](https://reddit.com/r/Eve/comments/1abcd/)\n",
            seo_description="Amamake",
            author_username=self.user.username,
        )
        to_import, skipped = partition_candidates(
            [video, reddit], posts=EvePost.objects.none()
        )
        self.assertEqual(to_import, [video])
        self.assertEqual(skipped[0].skip_reason, "existing_title")

    def test_two_untitled_posts_in_one_run_both_import(self):
        first, second = (
            ImportCandidate(
                provider=CreatorProvider.REDDIT,
                external_id=post_id,
                title="",
                url=f"https://reddit.com/r/Eve/comments/{post_id}/",
                published_at=_published(),
                suggested_tag="Videos",
                content=f"A post {post_id}",
                seo_description="",
                author_username=self.user.username,
            )
            for post_id in ("1aaaa", "1bbbb")
        )
        to_import, _ = partition_candidates(
            [first, second], posts=EvePost.objects.none()
        )
        self.assertEqual(to_import, [first, second])

    def test_a_retitled_reddit_post_of_the_same_video_imports_once(self):
        video = ImportCandidate(
            provider=CreatorProvider.YOUTUBE,
            external_id="SK0jimasEuc",
            title="The Cope | EVE Online",
            url="https://www.youtube.com/watch?v=SK0jimasEuc",
            published_at=_published(),
            suggested_tag="Videos",
            content=youtube_post_content("SK0jimasEuc"),
            seo_description="Cope",
            author_username=self.user.username,
        )
        reddit = ImportCandidate(
            provider=CreatorProvider.REDDIT,
            external_id="1efgh",
            title="We made a video about the cope",
            url="https://www.youtube.com/watch?v=SK0jimasEuc",
            published_at=_published(),
            suggested_tag="Videos",
            content=youtube_post_content("SK0jimasEuc"),
            seo_description="Cope",
            author_username=self.user.username,
        )
        to_import, skipped = partition_candidates(
            [reddit, video], posts=EvePost.objects.none()
        )
        self.assertEqual(to_import, [reddit])
        self.assertEqual(skipped[0].skip_reason, "existing_youtube")

    def test_apply_imports_writes_tagged_post_with_source_date(self):
        EveTag.objects.create(tag="Propaganda")
        published = _published()
        candidate = candidate_from_reddit(
            {
                "id": "1vlhgk0",
                "title": "Green numbers go brrr",
                "url": "https://www.reddit.com/r/Eve/comments/1vlhgk0/x/",
                "subreddit": "eve",
                "is_self": False,
                "post_hint": "image",
                "removed": False,
                "selftext": "",
                "image_url": "https://i.redd.it/poster.png",
                "published_at": published,
            },
            self.user.username,
        )
        created = apply_imports([candidate], state="published")
        self.assertEqual(len(created), 1)
        post = EvePost.objects.get(pk=created[0].pk)
        self.assertEqual(post.state, "published")
        self.assertEqual(post.date_posted, published)
        self.assertEqual(
            list(post.tags.values_list("tag", flat=True)), ["Propaganda"]
        )
        self.assertIn("i.redd.it/poster.png", post.content)

    @patch("creators.post_import.User.objects.create")
    def test_apply_imports_reuses_existing_username(self, create_user):
        other = User.objects.create_user("orionsasolo")
        candidate = ImportCandidate(
            provider=CreatorProvider.YOUTUBE,
            external_id="abcABCabcAB",
            title="Shameless Minmatar Fleet Plug",
            url="https://www.youtube.com/watch?v=abcABCabcAB",
            published_at=_published(),
            suggested_tag="Videos",
            content=youtube_post_content("abcABCabcAB"),
            seo_description="plug",
            author_username="orionsasolo",
        )
        created = apply_imports([candidate])
        self.assertEqual(created[0].user_id, other.id)
        create_user.assert_not_called()

    def test_apply_imports_skips_missing_username(self):
        candidate = ImportCandidate(
            provider=CreatorProvider.YOUTUBE,
            external_id="abcABCabcAB",
            title="Missing author video",
            url="https://www.youtube.com/watch?v=abcABCabcAB",
            published_at=_published(),
            suggested_tag="Videos",
            content=youtube_post_content("abcABCabcAB"),
            seo_description="plug",
            author_username="does-not-exist",
        )
        created = apply_imports([candidate])
        self.assertEqual(created, [])
        self.assertFalse(
            EvePost.objects.filter(title="Missing author video").exists()
        )

    @patch("creators.post_import._youtube_rss_window")
    @patch("creators.post_import._youtube_playlist_window")
    @patch("creators.post_import._youtube_access_token")
    def test_youtube_empty_playlist_falls_back_to_rss(
        self, access_token, playlist_window, rss_window
    ):
        access_token.return_value = "tok"
        playlist_window.return_value = []
        rss_window.return_value = [{"id": "SK0jimasEuc"}]
        account = MagicMock(platform_user_id="UCexample", token_invalid=False)
        result = fetch_youtube_window(account, cutoff=_published())
        rss_window.assert_called_once_with("UCexample", _published())
        self.assertEqual(result, [{"id": "SK0jimasEuc"}])

    @patch("creators.post_import.fetch_youtube_window", return_value=[])
    def test_import_start_raises_the_cutoff(self, fetch_window):
        user = User.objects.create(username="fleet-channel")
        start = datetime(2026, 9, 1, tzinfo=dt_timezone.utc)
        account = CreatorAccount.objects.create(
            user=user,
            provider=CreatorProvider.YOUTUBE,
            platform_user_id="UCstart",
            import_start_at=start,
        )
        collect_candidates([account], cutoff=_published(), reddit_token=None)
        fetch_window.assert_called_once_with(account, cutoff=start)

        account.import_start_at = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)
        fetch_window.reset_mock()
        collect_candidates([account], cutoff=_published(), reddit_token=None)
        fetch_window.assert_called_once_with(account, cutoff=_published())

    def test_playlist_item_skips_unlisted_and_private_videos(self):
        def item(privacy):
            return {
                "contentDetails": {
                    "videoId": "IIZpQzg37vY",
                    "videoPublishedAt": "2026-10-11T14:49:11Z",
                },
                "snippet": {"title": "Town Hall"},
                "status": {"privacyStatus": privacy},
            }

        cutoff = _published()
        self.assertIsNotNone(
            parse_youtube_playlist_item(item("public"), cutoff)
        )
        self.assertIsNone(
            parse_youtube_playlist_item(item("unlisted"), cutoff)
        )
        self.assertIsNone(parse_youtube_playlist_item(item("private"), cutoff))
        no_status = item("public")
        del no_status["status"]
        self.assertIsNone(parse_youtube_playlist_item(no_status, cutoff))

    @patch("creators.post_import.org_reddit_token", return_value="tok")
    @patch("creators.post_import.collect_candidates")
    def test_import_recent_skips_suspended_accounts(self, collect, token):
        self.assertEqual(token.return_value, "tok")
        CreatorAccount.objects.create(
            user=self.user,
            provider=CreatorProvider.REDDIT,
            platform_user_id="bearthatcares",
            platform_username="BearThatCares",
            status=CreatorAccountStatus.APPROVED,
        )
        other = User.objects.create_user("suspended-creator")
        CreatorAccount.objects.create(
            user=other,
            provider=CreatorProvider.REDDIT,
            platform_user_id="gone",
            platform_username="Gone",
            status=CreatorAccountStatus.SUSPENDED,
        )
        collect.return_value = []
        result = import_recent_creator_posts(days=7, dry_run=True)
        self.assertEqual(result["accounts"], 1)
        accounts = list(collect.call_args.args[0])
        self.assertEqual(len(accounts), 1)
        self.assertEqual(accounts[0].platform_username, "BearThatCares")

    @patch("creators.post_import.org_reddit_token", return_value="tok")
    @patch("creators.post_import.fetch_reddit_window")
    def test_import_recent_creates_propaganda_poster(
        self, fetch_window, token
    ):
        self.assertEqual(token.return_value, "tok")
        CreatorAccount.objects.create(
            user=self.user,
            provider=CreatorProvider.REDDIT,
            platform_user_id="bearthatcares",
            platform_username="BearThatCares",
            status=CreatorAccountStatus.APPROVED,
        )
        published = _published()
        fetch_window.return_value = [
            {
                "id": "1xpf9he",
                "title": "The Goonswarm Effect - YC 128",
                "url": "https://www.reddit.com/r/Eve/comments/1xpf9he/x/",
                "permalink": (
                    "https://www.reddit.com/r/Eve/comments/1xpf9he/x/"
                ),
                "link_url": "https://i.redd.it/poster.png",
                "subreddit": "eve",
                "is_self": False,
                "post_hint": "image",
                "removed": False,
                "selftext": "",
                "image_url": "https://i.redd.it/poster.png",
                "published_at": published,
            }
        ]
        result = import_recent_creator_posts(days=30, state="published")
        self.assertEqual(result["created"], 1)
        post = EvePost.objects.get(title="The Goonswarm Effect - YC 128")
        self.assertEqual(post.state, "published")
        self.assertEqual(
            list(post.tags.values_list("tag", flat=True)), ["Propaganda"]
        )


class RedditMediaBackfillTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create(username="creator")

    def _post(self, title, content):
        return EvePost.objects.create(
            title=title,
            slug=title.lower().replace(" ", "-"),
            content=content,
            user=self.user,
            state="published",
        )

    @patch("creators.reddit_media_backfill.org_reddit_token", return_value="t")
    @patch("creators.reddit_media_backfill._fetch")
    def test_rebuilds_galleries_and_videos_only(self, fetch, token):
        gallery = self._post(
            "Gallery",
            "![image](https://preview.redd.it/1.png)\n\n"
            "[Posted on Reddit](https://www.reddit.com/r/Eve/comments/g1/gallery/)\n",
        )
        single = self._post(
            "Single",
            "![image](https://i.redd.it/s.png)\n\n"
            "[Posted on Reddit](https://www.reddit.com/r/Eve/comments/s1/single/)\n",
        )
        created = _published().timestamp()
        fetch.return_value = {
            "g1": {
                "id": "g1",
                "created_utc": created,
                "title": "Gallery",
                "permalink": "/r/Eve/comments/g1/gallery/",
                "url": "https://www.reddit.com/gallery/g1",
                "gallery_data": {
                    "items": [{"media_id": "a"}, {"media_id": "b"}]
                },
                "media_metadata": {
                    "a": {"s": {"u": "https://preview.redd.it/1.png"}},
                    "b": {"s": {"u": "https://preview.redd.it/2.png"}},
                },
            },
            "s1": {
                "id": "s1",
                "created_utc": created,
                "title": "Single",
                "permalink": "/r/Eve/comments/s1/single/",
                "url": "https://i.redd.it/s.png",
            },
        }

        dry = backfill_reddit_media()
        token.assert_called_once()
        self.assertEqual(
            [(f.post_id, f.reason) for f in dry],
            [(gallery.id, "gallery of 2")],
        )
        gallery.refresh_from_db()
        self.assertEqual(gallery.content.count("![image]("), 1)

        backfill_reddit_media(apply=True)
        gallery.refresh_from_db()
        single.refresh_from_db()
        self.assertEqual(gallery.content.count("![image]("), 2)
        self.assertEqual(single.content.count("![image]("), 1)
