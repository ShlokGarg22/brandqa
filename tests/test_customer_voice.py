import unittest
from brandqa.customer_voice import identity,select_quotes,Mention

class ReviewTests(unittest.TestCase):
    def test_identity(self):
        self.assertEqual(identity({"name":"Test","company":{"website":"https://www.example.com/shop"}}),("Test","example.com"))
        with self.assertRaises(ValueError):
            identity({"name":"Test"})

    def test_exact_quotes(self):
        def item(q,n=0):
            return Mention(source=n,quote=q,topic="Shipping",kind="Concern")
        phrase="My order took two weeks."
        pages=[dict(text=phrase+" My order took ...",url="https://example.com/",title="",origin="example.com")]
        self.assertEqual(len(select_quotes(pages,[item(phrase),item(phrase),item("My order took two"),item("My order took ..."),item("My order took three weeks."),item(phrase,-1)])),1)

    def test_marketplace_identity_and_dates(self):
        from brandqa.review_sources import normalize
        from datetime import date
        products={"ABC":{"title":"Example","url":"https://www.amazon.in/dp/ABC"}}
        row=dict(body="Great taste and texture",date="2026-04-01",asin="ABC")
        rows=[row,dict(row,asin="XYZ"),dict(row,date="2020-01-01"),dict(row,date="2029-01-01")]
        result=list(normalize("Amazon",products,rows,"Example",date(2026,5,1)))
        self.assertEqual(len(result),1)
        self.assertTrue(result[0]["recent"])

    def test_summary_requires_matching_evidence(self):
        from brandqa.customer_voice import verified_insights, Insight
        rows=[dict(source=1,direct=True,kind="Praise")]
        ideas=[Insight(label=label,takeaway="Test",sources=[i]) for label,i in
               [("Liked",1),("Disliked",1),("Improve",9)]]
        result=verified_insights(rows,ideas)
        self.assertEqual([len(v) for v in result.values()],[1,0,0])

    def test_collect_partial(self):
        from brandqa.review_sources import gather
        from unittest.mock import patch
        from datetime import date
        with patch.dict("os.environ",APIFY_TOKEN="test"), patch("brandqa.review_sources.collect",return_value=({},([],True))):
            rows,notes=gather("Example","example.in","Example",date.today())
            self.assertEqual(len(notes),3)
            self.assertEqual(rows,[])
