import discovery
import jobs
from test_app import Setup


class DiscoveryTests(Setup):
    def watch(self, url="https://example.org/feed"):
        return self.post("discovery",dict(title="Watch", branch="reliability", keywords="report, software", url=url))

    def test_feed_review_dedup_and_removal(self):
        ref=self.watch()
        xml="<rss><channel><item><title>New report</title><link>/story</link></item></channel></rss>"
        self.drain(lambda url:xml)
        self.post("discovery/check?item="+ref["id"],{})
        self.drain(lambda url:xml)
        leads=self.c.get("/api/discovery").json()["leads"]
        self.assertEqual([x["locator"] for x in leads],["https://example.org/story"])
        self.post(f'discovery/dismiss?item={leads[0]["id"]}&dismissed=true',{})
        self.assertEqual(self.c.get("/api/discovery").json()["leads"],[])
        self.assertEqual(self.home()["base"],4)
        self.post("discovery/remove",ref)
        self.assertFalse(self.c.get("/api/discovery?dismissed=true").json()["leads"])

    def test_atom_and_invalid_feed(self):
        row=list(discovery.feed('<feed xmlns="urn:atom"><entry><title>A</title><link href="/a"/></entry></feed>',"https://example.org/f"))
        self.assertEqual(row[0][1],"https://example.org/a")
        with self.assertRaises(ValueError):
            list(discovery.feed("<!DOCTYPE feed><feed/>","https://example.org"))

    def test_cross_goal_and_obsolete_lease(self):
        self.drain()
        cfg=self.home()["goals"][0]["config"]
        self.post("apply",dict(operation="brief",scope="other",brief=cfg,base=4))
        ref=self.post("discovery",dict(title="Local", branch="other", keywords="report"))
        self.drain()
        self.assertEqual(len(self.c.get("/api/discovery").json()["leads"]),3)
        self.post("discovery/check?item="+ref["id"],{})
        job=jobs.claim(self.db)
        self.post("discovery/remove",ref)
        jobs.execute(self.db,job,None)
        self.assertEqual(self.db.execute("SELECT state FROM job WHERE id=?", (job["id"],)).fetchone()[0],"obsolete")
