"""Keep public/videos.json in step with the Wafflers Studios YouTube channel.

Reads YouTube's public feed (no keys; it lists the newest 15 uploads), adds
anything new, refreshes what changed, drops videos that were deleted or made
private. GitHub runs this every 30 minutes (.github/workflows/site.yml).

Run:  python update.py            update the list
      python update.py --selftest check the sorting rules
"""
import datetime as dt, json, pathlib, re, sys, time, urllib.error, urllib.request
import xml.etree.ElementTree as ET

CHANNEL = "UCD1HjxhfiLkoTDJK5fxJ9Dg"
HERE = pathlib.Path(__file__).parent
DATA = HERE / "public" / "videos.json"
NS = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/",
      "y": "http://www.youtube.com/xml/schemas/2015"}

SPORTS = {
    "Cricket": r"cricket\w*|proteas|sa20|ipl|big bash|sandpaper\w*|odis?|t20|ashes|wickets?|newlands",
    "Rugby": r"rugby|springboks?|boks?|stormers|six nations|urc",
    "Football": r"football|premier league|champions league|nations league|la liga|fifa|uefa|bafana|man united|manchester|arsenal|liverpool|chelsea|barcelona|psg|afcon",
    "Motorsport": r"motogp|m[aá]rquez|f1|formula 1|formula one|grand prix",
    "Baseball": r"mlb|baseball",
    "American football": r"nfl|super bowl|touchdowns?",
    "Basketball": r"nba|basketball",
    "Hockey": r"hockey",
    "Combat sports": r"fighters?|fight night|boxing|ufc|mma",
    "Tennis": r"tennis|wimbledon",
    "Golf": r"golf|ryder cup",
}


def sport(title, desc):
    """The sport named most; a mention in the title counts for five."""
    def score(rx):
        rx = re.compile(rf"\b(?:{rx})\b", re.I)
        return 5 * len(rx.findall(title)) + len(rx.findall(desc))
    best = max(SPORTS, key=lambda s: score(SPORTS[s]))
    return best if score(SPORTS[best]) else None


def strand(title, desc, short):
    """Which show a video belongs to. Wrong guess? Put the right one in overrides.json."""
    tagged = (title + " " + " ".join(re.findall(r"#\w+", desc))).lower()
    everything = (title + " " + desc).lower()
    if "forking" in everything:
        return "news"
    if re.search(r"commentat|commentary|live stream", tagged) or re.search(
            r"becoming a commentator|road to newlands|the nelson", everything):
        return "commentator"
    if not short or "full video" in everything:  # shorts that point to a long-form belong with it
        return "stories"
    if not desc.strip() or "#meme" in tagged:    # his takes always carry a description; memes don't
        return "memes"
    return "takes"


def entry(vid, title, desc, published, short):
    first = next((p for p in re.split(r"\n\s*\n", desc.strip()) if not p.lstrip().startswith("#")), "")
    first = " ".join(re.sub(r"https?://\S+", "", first).split())
    if len(first) > 260:  # stop at the end of a sentence if there is one
        whole = re.match(r".*[.?!](?=\s)", first[:260])
        first = whole.group() if whole else first[:260].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return {"id": vid, "title": title.strip(), "published": published, "short": short,
            "strand": strand(title, desc, short), "sport": sport(title, desc), "blurb": first}


def get(url, tries=4):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                return r.read()
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(3 * 2 ** n)


def status(url):
    """HTTP status, or 0 if the request itself failed."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET", headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return 0


def parse_feed(xml):
    out = []
    for e in ET.fromstring(xml).findall("a:entry", NS):
        out.append(entry(e.findtext("y:videoId", "", NS), e.findtext("a:title", "", NS),
                         e.findtext("m:group/m:description", "", NS) or "",
                         dt.datetime.fromisoformat(e.findtext("a:published", "", NS)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "/shorts/" in e.find("a:link", NS).get("href")))
    return out


def merge(old, new, gone):
    by_id = {v["id"]: v for v in old}
    for v in new:
        by_id[v["id"]] = {**by_id.get(v["id"], {}), **v}
    return sorted((v for v in by_id.values() if v["id"] not in gone), key=lambda v: v["published"], reverse=True)


def is_gone(vid):
    return status(f"https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v={vid}") in (400, 401, 403, 404)


def thumb(v):
    """YouTube's full-size cover, or the fallback while (or if) that one doesn't exist."""
    big = f"https://i.ytimg.com/vi/{v['id']}/maxresdefault.jpg"
    return big if status(big) == 200 else f"https://i.ytimg.com/vi/{v['id']}/{'oar2' if v['short'] else 'hqdefault'}.jpg"


def secs(vid):
    """Length in seconds, or None if YouTube won't say this time (the next run asks again)."""
    try:
        page = get(f"https://www.youtube.com/watch?v={vid}", tries=1).decode("utf-8", "replace")
    except OSError:
        return None
    m = re.search(r'"lengthSeconds":"(\d+)"', page)
    return int(m.group(1)) or None if m else None


def main():
    old = json.loads(DATA.read_text("utf-8")) if DATA.exists() else []
    # YouTube's feed has short outages (503s). Skip quietly; the next run, 30 minutes later, catches up.
    try:
        new = parse_feed(get(f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL}"))
    except OSError as e:
        return print(f"YouTube's feed didn't answer ({e}). Nothing changed; trying again next run.")
    if not new:
        return print("YouTube's feed came back empty. Nothing changed.")
    live = {v["id"] for v in new}
    gone = {v["id"] for v in old if v["id"] not in live and is_gone(v["id"])}
    if len(gone) > 3:  # YouTube blocking us looks the same as everything being deleted
        print(f"::warning::{len(gone)} videos look deleted at once. Keeping them in case YouTube is blocking the check.")
        gone = set()
    videos = merge(old, new, gone)
    overrides = json.loads((HERE / "overrides.json").read_text("utf-8"))
    for v in videos:
        if v["id"] in live or not v.get("thumb"):
            v["thumb"] = thumb(v)
        if not v.get("secs"):
            v["secs"] = secs(v["id"])
        v.update(overrides.get(v["id"], {}))
    videos.sort(key=lambda v: v["published"], reverse=True)
    text = json.dumps(videos, ensure_ascii=False, indent=1) + "\n"
    if DATA.exists() and DATA.read_text("utf-8") == text:
        return print(f"No change: {len(videos)} videos.")
    DATA.write_text(text, "utf-8", newline="\n")
    added = [v["title"] for v in videos if v["id"] not in {o["id"] for o in old}]
    print(f"{len(videos)} videos. New: {added}. Removed: {sorted(gone)}")


def selftest():
    s = strand
    assert s("The Forking Sports News, Ep 1", "", False) == "news"
    assert s("I Called This Goal", "Watch the full video\n#football #commentary", True) == "commentator"
    assert s("Wafflers Studio Live Stream", "", False) == "commentator"
    assert s("The SA20 never set out", "Watch the full video: https://x", True) == "stories"
    assert s("Is Marc Marquez The Goat?", "Ten titles. Tell me in the comments", False) == "stories"
    assert s("What is going on at Man United?", "Tell me in the comments", True) == "takes"
    assert s("It's fine", "", True) == "memes"
    assert sport("Are the Springbok coaches getting banned?", "World Rugby") == "Rugby"
    assert sport("Nobody takes the blame", "Man United under Pochettino") == "Football"
    assert sport("It's fine", "") is None
    e = entry("x", " T ", "Hook line.\nhttps://a.b/c\n\nmore", "2026-01-01T00:00:00Z", True)
    assert e["blurb"] == "Hook line." and e["title"] == "T"
    long = entry("x", "T", "One sentence here. " + "word " * 80, "", False)["blurb"]
    assert long == "One sentence here."
    assert entry("x", "T", "word " * 80, "", False)["blurb"].endswith("word…")
    a, b = {"id": "a", "published": "2026-01-01", "thumb": "t"}, {"id": "b", "published": "2026-02-01"}
    assert [v["id"] for v in merge([a], [b], set())] == ["b", "a"]
    assert merge([a], [{"id": "a", "published": "2026-01-01", "title": "new"}], set())[0] == {**a, "title": "new"}
    assert merge([a, b], [], {"a"}) == [b]
    print("selftest ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    selftest() if "--selftest" in sys.argv else main()
