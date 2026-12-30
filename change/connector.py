"""The connector: lets Claude and other AI assistants read the saved searches, over MCP, at /mcp. No account needed. It cannot start a search.
service.py gives it the same three functions the page uses, so it can never show more than the page does."""
import os

from fastapi import HTTPException
from mcp.server import MCPServer
from mcp.server.mcpserver import Image
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import ToolAnnotations

SITE = os.environ.get("CHANGE_SITE", "https://similar.earth")
WARNING = "Found with AlphaEarth, Google's satellite model, then checked in pictures by a vision model. Nobody has visited these places, so expect some mistakes. Tell the user this in your own words."
CREDITS = ("AlphaEarth satellite embeddings by Google and Google DeepMind. Pictures: Copernicus Sentinel-2. Example places: OpenStreetMap contributors. "
           "Place names: GeoNames.")
READS = ToolAnnotations(read_only_hint=True, open_world_hint=False)


def connect(saved, one, picture):
    mcp = MCPServer("Similar Earth", website_url=SITE, instructions=(
        "Similar Earth finds places on Earth that changed in the same way, such as new mines or cleared forest, or that look alike, from satellite data. "
        "Use list_searches to see which searches exist, get_search for the places in one, and see_place to look at the pictures of a place. "
        "This connector only reads saved searches. If none fits, say so and send the user to " + SITE + " to start a new one. "
        "Always give the link to the search, and say in one line how the places were found and that nobody has confirmed them on the ground."))

    def get(f, *a):
        try:
            return f(*a)
        except HTTPException as e:
            raise ToolError(e.detail)

    def finished(id):
        d = get(one, id)
        if d["status"] != "done":
            raise ToolError("This search is not finished.")
        return d

    # ponytail: the newest 200 titles, and the assistant picks. Add a filter when there are more
    @mcp.tool(annotations=READS, structured_output=False)
    def list_searches() -> list[dict]:
        """List the saved searches, newest first. "changed" searches found places that changed in the same way. "looks" searches found places that look alike."""
        return [dict(id=t["id"], title=t["title"], kind=t["mode"], since=t["since"]) for t in saved()[:200]]

    @mcp.tool(annotations=READS, structured_output=False)
    def get_search(id: str) -> dict:
        """Get the places found by one saved search: where they are, what the pictures show, and links. Take the id from list_searches."""
        d = finished(id)
        looks = d["mode"] == "looks"
        out = dict(title=d["title"], kind=d["mode"], link=f"{SITE}/?s={id}", warning=WARNING)
        if not looks:
            out["compared"] = f"{d['since']} with 2025"
            if d["since"] > 2018:
                out["dates"] = "Approximate. They come from yearly pictures, with above 70% accuracy in our tests."
        if d["note"]:
            out["note"] = d["note"]
        if d["more"]:
            out["more"] = "There may be more places. A visitor can ask for them on the page."
        out["places"] = [dict(place=p["place"], near=p["name"], region=p["region"], country=p["country"], lat=round(p["lat"], 4), lon=round(p["lon"], 4),
                              pictures_show=p["change"], link=f"{SITE}/?s={id}&p={p['place']}", **({"looks_older_than_asked": True} if p["old"] else {})) for p in d["places"]]
        return dict(out, credits=CREDITS)

    @mcp.tool(annotations=READS, structured_output=False)
    def see_place(id: str, place: str) -> list:
        """See the satellite pictures of one place from get_search, before and after. Each shows a few kilometers around it."""
        d = finished(id)
        years = [2025] if d["mode"] == "looks" else [d["since"], 2025]
        out = []
        for y in years:
            out += [f"{y}: {SITE}/changes/{id}/{place}/{y}.jpg", Image(data=get(picture, id, place, y).body, format="jpeg")]
        return out + [f"Page: {SITE}/?s={id}&p={place}", WARNING]

    # Firebase Hosting checks the host name, and calls us by another one. Web pages of others are still refused
    app = mcp.streamable_http_app(stateless_http=True, json_response=True, max_request_body_size=100_000,
                                  transport_security=TransportSecuritySettings(validate_host=False))
    for r in app.routes:
        r.methods = {"POST"}  # nothing to read or keep open with a GET
    return mcp, app.routes
