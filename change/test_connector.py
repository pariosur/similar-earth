"""Free checks of the connector, with a real MCP client and made-up searches.   python change/test_connector.py"""
import asyncio
import json
import os
import tempfile

os.environ["CHANGE_SAVED"] = tempfile.mkdtemp()
import service as V  # noqa: E402
from mcp import Client  # noqa: E402

base = dict(step="Done", what="a gold mine", countries=["PE"], note="", updated=1, examples=[], flags={}, want=10, spec=dict(question="SECRET WORDS"))
place = dict(place="77", lat=-12.6, lon=-69.8, change="a clearing", old=None)
V.save("gold-mine-pe", dict(base, id="gold-mine-pe", title="New gold mines in Peru", status="done", since=2021, places=[place, dict(place, place="78", old=True)]))
V.save("busy", dict(base, id="busy", title="Busy", status="running", since=2018, places=[place], started=1))
V.judge.picture = lambda lon, lat, year, box=True: V.judge.Image.new("RGB", (64, 64))


async def main():
    async with Client(V.mcp) as c:
        assert {t.name for t in (await c.list_tools()).tools} == {"list_searches", "get_search", "see_place"}
        call = c.call_tool
        listed = await call("list_searches", {})
        assert "New gold mines in Peru" in str(listed) and "Busy" not in str(listed)
        text = (await call("get_search", {"id": "gold-mine-pe"})).content[0].text
        d = json.loads(text)
        assert [p.get("looks_older_than_asked") for p in d["places"]] == [None, True] and "70%" in d["dates"] and "mistakes" in d["warning"]
        assert "SECRET" not in text, "never the question as it was typed"
        seen = await call("see_place", {"id": "gold-mine-pe", "place": "77"})
        assert [x.type for x in seen.content] == ["text", "image", "text", "image", "text", "text"], "before, after, link and warning"
        for name, a, why in (("get_search", {"id": "nope"}, "No such search"), ("get_search", {"id": "../_spent"}, "No such search"), ("get_search", {"id": "busy"}, "not finished"),
                             ("see_place", {"id": "gold-mine-pe", "place": "99"}, "No such picture")):
            r = await call(name, a)
            assert r.is_error and why in str(r.content), (name, a, r)

asyncio.run(main())
codes = [V.opened_in_a_browser(V.Request(dict(type="http", headers=[(b"accept", a)]))).status_code for a in (b"text/event-stream", b"text/html,*/*")]
assert codes == [405, 307], "an assistant hears that there is nothing to listen to, and a person sees how to use it"
print("all good")
