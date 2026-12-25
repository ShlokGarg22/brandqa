import unittest
from unittest.mock import patch
from datetime import date
from brandqa.trend_social import add_social, sample


def post(i):
    return dict(hashtags=["Protein"],timestamp="2026-06-01T00:00:00Z",
                url=f"https://www.instagram.com/p/{i}/",ownerUsername=str(i),
                likesCount=10,commentsCount=i)


@patch.dict("os.environ",APIFY_TOKEN="example")
class SocialTests(unittest.TestCase):
    def test_filters(self):
        rows=[post(1),post(1),dict(post(2),likesCount=-1),dict(post(3),timestamp="2025-01-01T00:00:00Z"),
              dict(post(4),url="https://example.org"),dict(post(5),hashtags=["unrelated"])]
        result=sample(rows,"protein",date(2026,6,2))
        self.assertEqual(result["count"],1)
        self.assertIn("missing",result)
        self.assertNotIn("author",result["examples"][0])

    @patch("brandqa.trend_social.fetch_posts")
    def test_score(self,fetch):
        fetch.return_value=[post(i) for i in range(5)]
        trend=dict(search_term="protein",score=dict(points=42,coverage=75,parts={"Social":None}))
        add_social([trend],date(2026,6,2))
        self.assertEqual(trend["score"]["points"],62)
        self.assertEqual(trend["score"]["coverage"],100)
        self.assertEqual(trend["social"]["median"],12)

    @patch("brandqa.trend_social.fetch_posts",side_effect=TimeoutError)
    def test_outage(self,fetch):
        trends=[dict(search_term=f"term{i}",score={"points":30}) for i in range(5)]
        add_social(trends,date(2026,6,2))
        self.assertEqual(len(fetch.call_args.args[0]),3)
        self.assertEqual(trends[0]["score"],{"points":30})
        self.assertIn("missing",trends[0]["social"])

class CompetitorTests(unittest.TestCase):
    def test_scope(self):
        from brandqa.trends import TrendScope
        def scope(value):
            return TrendScope(mode="overall", market="India", instagram_accounts=value)
        self.assertEqual(scope("@Example, example, second").instagram_accounts,"example,second")
        for value in ["a,b,c,d","https://instagram.com/brand","bad/name"]:
            with self.assertRaises(ValueError):
                scope(value)

    def test_profile_filter_and_median(self):
        from brandqa.trend_social import profile_summary
        rows=[dict(post(i),ownerUsername="Brand",type="Sidecar",caption="Which one?") for i in range(3)]
        rows.extend([rows[0],dict(post(4),ownerUsername="collaborator"),
                     dict(post(5),ownerUsername="brand",likesCount=-1),
                     dict(post(6),ownerUsername="brand",isPinned=True),
                     dict(post(7),ownerUsername="brand",timestamp="2025-06-01T00:00:00Z")])
        accounts=profile_summary(rows,["brand","other"],date(2026,6,2))["accounts"]
        self.assertEqual(accounts[0]["formats"],{"Carousel":3})
        self.assertEqual(accounts[0]["median"],11)
        self.assertEqual(accounts[0]["questions"],3)
        self.assertEqual(accounts[1]["posts"],[])

    def test_hidden_likes_keep_caption_without_biasing_median(self):
        from brandqa.trend_social import profile_summary
        rows = [dict(post(i),ownerUsername="brand",caption="New product",likesCount=-1 if i==0 else 10) for i in range(4)]
        account = profile_summary(rows,["brand"],date(2026,6,2))["accounts"][0]
        self.assertEqual(len(account["posts"]),4)
        self.assertEqual(account["counted"],3)
        self.assertEqual(account["median"],12)
        self.assertIsNone(account["posts"][0]["likes"])
