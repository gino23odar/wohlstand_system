from unittest.mock import patch
import retrieval
from test_app import Setup


class Retrieval(Setup):
    def search(self, **changes):
        return self.post("retrieve", {"text":"report", "branch":"reliability", **changes})

    def test_offline_and_exact_citations(self):
        self.drain()
        with patch("app.labels") as remote:
            results = self.search()["items"]
            remote.assert_not_called()
        self.assertEqual(len(results),3)
        for r in results:
            item = self.c.get("/api/source", params={"item":r["id"],"version":r["revision"]}).json()
            self.assertIn(r["excerpt"], item["source"]["body"])

    @patch("app.labels",return_value=[{"id":"embed"}])
    @patch("retrieval.embed")
    def test_fusion_cache_and_exclusion(self, embed, labels):
        self.drain()
        embed.side_effect=lambda url,model,texts:[[1,0]]*len(texts)
        first=self.search(model="embed")["items"]
        self.assertTrue(all(s["lexical"] and s["semantic"] for s in first))
        self.assertEqual(len(embed.call_args.args[-1]),4)
        self.post("apply",self.change(active=False))
        second=self.search(text="unrelated",model="embed")["items"]
        self.assertEqual(len(second),2)
        self.assertEqual(len(embed.call_args.args[-1]),1)
        self.assertFalse(any(s["lexical"] for s in second))

    def test_reject_bad_embedding_and_remote_model(self):
        for bad in ([],[0,0],[float("nan")],["2"]):
            with self.assertRaises(ValueError):
                retrieval.normalize(bad)
        with patch("app.labels",return_value=[]):
            response=self.c.post("/api/retrieve",json=dict(branch="reliability",text="a",model="remote"))
            self.assertEqual(response.status_code,400)
