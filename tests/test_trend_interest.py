import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from brandqa.trend_interest import enrich, momentum

TODAY = date(2026, 6, 1)


def series():
    return [{"timestamp":str(int(datetime(2026,6,1,tzinfo=timezone.utc).timestamp()-i*86400)),
             "values":[{"query":"protein", "extracted_value":60 if i<=30 else 40}]}
            for i in range(1,91)]


class InterestTests(unittest.TestCase):
    def test_windows(self):
        rows = series()
        self.assertEqual(momentum(rows,"protein",TODAY)["change"],50)
        self.assertIsNone(momentum(rows,"other",TODAY))
        rows[3]["partial_data"]=True
        self.assertIsNone(momentum(rows,"protein",TODAY))
        self.assertIsNone(momentum(series(),"protein",TODAY+timedelta(days=10)))

    @patch.dict("os.environ",SERPAPI_API_KEY="fake")
    @patch("brandqa.trend_interest.fetch_series")
    def test_batch_and_outage(self,fetch):
        fetch.return_value=series()
        trends=[dict(search_term="protein",support="multi_source",evidence=[{"source_id":"s"}],applicability="fit") for _ in range(2)]
        sources=[dict(id="s",published_date=TODAY.isoformat())]
        enrich(trends,sources,"India",TODAY)
        fetch.assert_called_once_with(["protein"],"IN","fake")
        self.assertEqual(trends[0]["score"]["coverage"],75)
        self.assertEqual(trends[0]["interest"]["direction"],"Rising")
        fetch.side_effect=TimeoutError()
        enrich(trends,sources,"India",TODAY)
        self.assertEqual(trends[0]["score"]["coverage"],45)
        self.assertIsNone(trends[0]["score"]["parts"]["Search"])
        self.assertNotIn("fake",str(trends))

    def test_fallback_uses_cited_phrases_only(self):
        from brandqa.trend_interest import shared_phrase
        t = {"name":"India leads in sports nutrition sales", "evidence":[{"excerpt":"New sports nutrition products"}]}
        self.assertEqual(shared_phrase(t, "india"), "sports nutrition")
        t["evidence"] = [{"excerpt":"India leads in sales"}]
        self.assertEqual(shared_phrase(t, "india"), "")

    def test_sparse_or_partial_data(self):
        rows = series()
        rows[0]["partial_data"]=True
        self.assertEqual(momentum(rows,"protein",TODAY)["end"],"2026-05-30")
        for row in rows:
            row["values"][0]["extracted_value"]=1
        self.assertIsNone(momentum(rows,"protein",TODAY))

    @patch.dict("os.environ",SERPAPI_API_KEY="fake")
    @patch("brandqa.trend_interest.fetch_series")
    def test_niche_retry(self,fetch):
        niche=series()
        for row in niche:
            row["values"][0]["query"]="yeast protein"
        fetch.side_effect=[series(),niche]
        trends=[dict(search_term=q,support="single_source",evidence=[]) for q in ("protein","yeast protein")]
        enrich(trends,[],"India",TODAY)
        self.assertEqual(fetch.call_count,2)
        self.assertEqual(trends[1]["interest"]["direction"],"Rising")
