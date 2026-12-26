from test_app import Setup


class Knowledge(Setup):
    def graph(self, **variables):
        q = """query Q($live:Boolean, $version:Int) {
           graph(branch:"reliability",live:$live,version:$version) {
             nodes{id kind version detail inputs{id fields}} versions truncated
           }}"""
        return self.post("graphql", dict(query=q, variables=variables))["data"]["graph"]

    def test_history_remains_navigable(self):
        old = self.graph()
        self.post("apply", self.change(active=False))
        self.assertEqual(old["nodes"], self.graph(live=False, version=4)["nodes"])
        current = self.graph()["nodes"]
        self.assertEqual(sum(n["kind"]=="source" for n in current), 2)
        ids = {n["id"] for n in current}
        self.assertTrue(all(i["id"] in ids for n in current for i in n["inputs"]))
        self.assertTrue(any(n["kind"] == "task" for n in current))

    def test_query_is_bounded_and_read_only(self):
        for query in ['mutation { save }', '{ __schema { types {name} }}', '{graph(branch:"bad"){versions}}',
                      '{a:graph(branch:"a"){versions} b:graph(branch:"a"){versions}}', "{", "{variables}"]:
            self.assertEqual(self.c.post("/api/graphql", json={"query": query}).status_code, 400)
        self.assertEqual(self.home()["base"], 4)

    def test_field_selection(self):
        r = self.post("graphql", {"query":'{graph(branch:"reliability"){nodes{kind}}}'})
        self.assertTrue(all(list(x)==["kind"] for x in r["data"]["graph"]["nodes"]))
