"""Build the sourced media/coordinate file used by the demo travel dataset.

Development tool only. For each attraction title it asks the public Wikipedia API
for the page's primary coordinates and free-licence lead image, then asks
Wikimedia Commons for that image's licence and author. Results are written to
``src/localmate/demo/data/wikimedia.json`` so seeding never needs the network.

It also collects, per title:

* ``gallery`` — further photos the Wikipedia article itself shows in its gallery
  (article order, with the article's caption), freely licensed only;
* ``videos`` — short, freely licensed Commons videos, taken from curated sources
  only: the Wikidata item's "video" (P10), then the Commons "Videos of …"
  category, then videos used in the article, then the place's own Commons
  category. Each keeps the Commons transcodes (VP9 WebM for Android/web, MPEG-4
  for iOS) and a poster frame. Free-text search is never used: it is too noisy.

Nothing is guessed: a title without coordinates or a free image is recorded
with ``null`` values and the seeder leaves that field unavailable.

Usage (from apps/api):  python scripts/fetch_demo_media.py
"""

from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from localmate.demo.dataset import ATTRACTIONS, CITIES  # noqa: E402

OUTPUT = ROOT / "src" / "localmate" / "demo" / "data" / "wikimedia.json"
USER_AGENT = "LocalMateDemoSeeder/0.1 (development data preparation)"


GALLERY_SIZE = 4
VIDEOS_PER_TITLE = 2
# Short clips only: long walk-throughs and commutes are not useful previews.
VIDEO_SECONDS = (4.0, 300.0)
MAX_SOURCE_HEIGHT = 480
# Commons asks API clients to throttle; it answers bursts with HTTP 429.
REQUEST_INTERVAL = 0.5
FREE_LICENCE = re.compile(r"^(cc[ -]by|cc0|public domain|pd\b|gfdl|attribution)", re.IGNORECASE)
NOT_A_PHOTO = re.compile(
    r"(map|locator|logo|flag|coat[ _]of[ _]arms|seal|icon|diagram|plan|chart|svg|signature)",
    re.IGNORECASE,
)
_last_request = 0.0


def _throttle() -> None:
    global _last_request
    wait = REQUEST_INTERVAL - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    _last_request = time.monotonic()


def fetch_json(url: str) -> Any:
    for attempt in range(5):
        _throttle()
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 404:
                return None
            if error.code not in (429, 503) or attempt == 4:
                raise
            retry_after = error.headers.get("Retry-After")
            time.sleep(
                float(retry_after) if retry_after and retry_after.isdigit() else 5 * 2**attempt
            )
    return None


def get(url: str, params: dict[str, str]) -> dict:
    return fetch_json(f"{url}?{urllib.parse.urlencode(params)}") or {}


def strip_tags(value: str | None) -> str | None:
    if not value:
        return None
    text = html.unescape(re.sub(r"<[^>]+>", "", value)).strip()
    return re.sub(r"\s+", " ", text) or None


def wikipedia(titles: list[str]) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for start in range(0, len(titles), 20):
        batch = titles[start : start + 20]
        data = get(
            "https://en.wikipedia.org/w/api.php",
            {
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "redirects": "1",
                "prop": "coordinates|pageimages|info|pageprops",
                "ppprop": "wikibase_item",
                "inprop": "url",
                "piprop": "thumbnail|name",
                "pithumbsize": "960",
                "pilicense": "free",
                "titles": "|".join(batch),
            },
        )
        aliases = {item["to"]: item["from"] for item in data["query"].get("redirects", [])}
        aliases.update({item["to"]: item["from"] for item in data["query"].get("normalized", [])})
        for page in data["query"]["pages"]:
            requested = aliases.get(page["title"], page["title"])
            requested = aliases.get(requested, requested)
            found[requested] = page
    return found


def commons(files: list[str]) -> dict[str, dict]:
    meta: dict[str, dict] = {}
    for start in range(0, len(files), 25):
        batch = files[start : start + 25]
        data = get(
            "https://commons.wikimedia.org/w/api.php",
            {
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|size",
                "iiurlwidth": "960",
                "titles": "|".join(f"File:{name}" for name in batch),
            },
        )
        normalized = {item["to"]: item["from"] for item in data["query"].get("normalized", [])}
        for page in data["query"]["pages"]:
            info = (page.get("imageinfo") or [None])[0]
            if not info:
                continue
            name = normalized.get(page["title"], page["title"]).removeprefix("File:")
            ext = info.get("extmetadata", {})
            meta[name] = {
                "image_url": info.get("thumburl") or info.get("url"),
                "file_page": info.get("descriptionurl"),
                "license": (ext.get("LicenseShortName") or {}).get("value"),
                "license_url": (ext.get("LicenseUrl") or {}).get("value"),
                "artist": strip_tags((ext.get("Artist") or {}).get("value")),
                "width": info.get("width"),
                "height": info.get("height"),
            }
    return meta


def is_free(meta: dict[str, Any]) -> bool:
    return bool(meta.get("license") and FREE_LICENCE.match(meta["license"]))


def article_media(title: str) -> tuple[list[tuple[str, str | None]], list[str]]:
    """Photos (file name, caption) and video file names the article shows, in article order."""
    path = urllib.parse.quote(title.replace(" ", "_"), safe="")
    data = fetch_json(f"https://en.wikipedia.org/api/rest_v1/page/media-list/{path}") or {}
    photos: list[tuple[str, str | None]] = []
    videos: list[str] = []
    for item in data.get("items", []):
        name = item.get("title", "").removeprefix("File:")
        if item.get("type") == "video":
            videos.append(name)
        elif (
            item.get("type") == "image"
            and item.get("showInGallery")
            and name.lower().endswith((".jpg", ".jpeg"))
            and not NOT_A_PHOTO.search(name)
        ):
            caption = strip_tags((item.get("caption") or {}).get("text"))
            photos.append((name, caption[:200] if caption else None))
    return photos, videos


def gallery(
    photos: list[tuple[str, str | None]], lead: str | None, images: dict[str, dict]
) -> list[dict]:
    result: list[dict] = []
    for name, caption in photos:
        meta = images.get(name) or images.get(name.replace("_", " "))
        if not meta or name.replace("_", " ") == (lead or "").replace("_", " "):
            continue
        # Landscape or square, large enough to fill a card; free licence only.
        if not is_free(meta) or (meta.get("width") or 0) < 800:
            continue
        if (meta.get("height") or 0) > (meta.get("width") or 0) * 1.2:
            continue
        result.append({**meta, "caption": caption})
        if len(result) == GALLERY_SIZE:
            break
    return result


def wikidata_media_claims(items: list[str]) -> dict[str, dict[str, Any]]:
    """Per Wikidata item: curated videos (P10) and Commons category (P373)."""
    found: dict[str, dict[str, Any]] = {}
    for start in range(0, len(items), 40):
        data = get(
            "https://www.wikidata.org/w/api.php",
            {
                "action": "wbgetentities",
                "format": "json",
                "props": "claims",
                "ids": "|".join(items[start : start + 40]),
            },
        )
        for qid, entity in data.get("entities", {}).items():
            claims = entity.get("claims", {})

            def values(prop: str, claims: dict = claims) -> list[str]:
                return [
                    c["mainsnak"]["datavalue"]["value"]
                    for c in claims.get(prop, [])
                    if c.get("mainsnak", {}).get("datavalue")
                ]

            category = values("P373")
            found[qid] = {"videos": values("P10"), "category": category[0] if category else None}
    return found


def category_videos(category: str) -> list[str]:
    data = get(
        "https://commons.wikimedia.org/w/api.php",
        {
            "action": "query",
            "format": "json",
            "formatversion": "2",
            "list": "categorymembers",
            "cmtitle": f"Category:{category}",
            "cmtype": "file",
            "cmlimit": "200",
        },
    )
    return [
        member["title"].removeprefix("File:")
        for member in data.get("query", {}).get("categorymembers", [])
        if member["title"].lower().endswith((".webm", ".ogv"))
    ]


def pick_source(derivatives: list[dict], suffix: str) -> dict | None:
    matching = [d for d in derivatives if d.get("transcodekey", "").endswith(suffix)]
    fitting = [d for d in matching if (d.get("height") or 0) <= MAX_SOURCE_HEIGHT]
    pool = fitting or matching
    if not pool:
        return None
    best = (
        max(pool, key=lambda d: d.get("height") or 0)
        if fitting
        else min(pool, key=lambda d: d.get("height") or 0)
    )
    return {
        "url": best["src"],
        "type": best["type"].split(";")[0],
        "height": best.get("height"),
    }


def commons_videos(files: list[str]) -> dict[str, dict]:
    meta: dict[str, dict] = {}
    for start in range(0, len(files), 20):
        batch = files[start : start + 20]
        data = get(
            "https://commons.wikimedia.org/w/api.php",
            {
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "prop": "videoinfo",
                "viprop": "url|derivatives|extmetadata|size|mime",
                "viextmetadatalanguage": "en",
                "viurlwidth": "960",
                "titles": "|".join(f"File:{name}" for name in batch),
            },
        )
        normalized = {item["to"]: item["from"] for item in data["query"].get("normalized", [])}
        for page in data["query"]["pages"]:
            info = (page.get("videoinfo") or [None])[0]
            if not info or not str(info.get("mime", "")).startswith(("video/", "application/ogg")):
                continue
            if not info.get("height"):
                continue  # audio-only file
            name = normalized.get(page["title"], page["title"]).removeprefix("File:")
            ext = info.get("extmetadata", {})
            derivatives = info.get("derivatives") or []
            # VP9 WebM plays on Android and the web; MPEG-4 is the transcode iOS can play.
            sources = [
                s
                for s in (
                    pick_source(derivatives, ".vp9.webm"),
                    pick_source(derivatives, ".mpeg4.mov"),
                )
                if s
            ]
            description = strip_tags((ext.get("ImageDescription") or {}).get("value"))
            file_title = re.sub(r"\s+", " ", name.rsplit(".", 1)[0].replace("_", " ")).strip()
            meta[name] = {
                "title": video_title(description, file_title),
                "file_page": info.get("descriptionurl"),
                "poster_url": info.get("thumburl"),
                "duration_seconds": round(float(info.get("duration") or 0)),
                "license": (ext.get("LicenseShortName") or {}).get("value"),
                "license_url": (ext.get("LicenseUrl") or {}).get("value"),
                "artist": strip_tags((ext.get("Artist") or {}).get("value")),
                "sources": sources,
                "_duration": float(info.get("duration") or 0),
                "_text": f"{file_title} {description or ''}",
            }
    return meta


BOILERPLATE = re.compile(r"(https?://|www\.|uploaded|wikipedia|wiki loves|own work)", re.IGNORECASE)


def video_title(description: str | None, file_title: str) -> str:
    """The English description when it reads like a caption, else the file name."""
    if (
        description
        and len(description) <= 120
        and description.isascii()
        and not BOILERPLATE.search(description)
    ):
        return description.rstrip(".")
    return file_title[:200]


def place_names(title: str) -> list[str]:
    """Names a relevant clip would mention: "Royal Observatory, Greenwich" → "Royal Observatory"."""
    base = re.sub(r"\s*\(.*?\)", "", title).split(",")[0].strip()
    return [base, base.removeprefix("The ")]


def mentions(text: str, names: list[str]) -> bool:
    folded = re.sub(r"[\s_]+", " ", text).casefold()
    return any(name.casefold() in folded for name in names if name)


def choose_videos(
    title: str, candidates: list[str], curated: set[str], videos: dict[str, dict]
) -> list[dict]:
    chosen: list[dict] = []
    names = place_names(title)
    for name in candidates:
        meta = videos.get(name) or videos.get(name.replace("_", " "))
        if not meta or not is_free(meta) or len(meta["sources"]) < 2 or not meta["poster_url"]:
            continue
        if not VIDEO_SECONDS[0] <= meta["_duration"] <= VIDEO_SECONDS[1]:
            continue
        # Commons categories are loosely maintained (a "London museum" dinosaur clip was
        # filed under the British Museum), so anything not hand-picked on Wikidata must
        # name the place in its file name or description.
        if name not in curated and not mentions(meta["_text"], names):
            continue
        chosen.append({k: v for k, v in meta.items() if not k.startswith("_")})
        if len(chosen) == VIDEOS_PER_TITLE:
            break
    return chosen


def wikidata_coordinates(items: list[str]) -> dict[str, tuple[float, float]]:
    """Fallback: coordinate location (P625) from Wikidata for pages without one on Wikipedia."""
    found: dict[str, tuple[float, float]] = {}
    for start in range(0, len(items), 40):
        batch = items[start : start + 40]
        data = get(
            "https://www.wikidata.org/w/api.php",
            {
                "action": "wbgetentities",
                "format": "json",
                "props": "claims",
                "ids": "|".join(batch),
            },
        )
        for qid, entity in data.get("entities", {}).items():
            claims = entity.get("claims", {}).get("P625") or []
            value = (
                claims[0].get("mainsnak", {}).get("datavalue", {}).get("value") if claims else None
            )
            if value:
                found[qid] = (value["latitude"], value["longitude"])
    return found


def main() -> None:
    titles = [item.wikipedia_title for item in ATTRACTIONS] + [
        item.wikipedia_title for item in CITIES
    ]
    pages = wikipedia(titles)
    files = sorted({page["pageimage"] for page in pages.values() if page.get("pageimage")})
    images = commons(files)
    needs_wikidata = [
        page["pageprops"]["wikibase_item"]
        for page in pages.values()
        if not page.get("coordinates") and page.get("pageprops", {}).get("wikibase_item")
    ]
    fallback = wikidata_coordinates(needs_wikidata)

    # Gallery photos and video candidates per title.
    article: dict[str, tuple[list[tuple[str, str | None]], list[str]]] = {}
    for title in titles:
        resolved = pages.get(title, {}).get("title", title)
        article[title] = article_media(resolved)
        print(f"  media list: {title}", file=sys.stderr)
    gallery_files = sorted({name for photos, _ in article.values() for name, _ in photos})
    gallery_meta = commons([name for name in gallery_files if name not in images])
    gallery_meta.update(images)
    qids = sorted(
        {
            page["pageprops"]["wikibase_item"]
            for page in pages.values()
            if page.get("pageprops", {}).get("wikibase_item")
        }
    )
    claims = wikidata_media_claims(qids)
    categories: dict[str, list[str]] = {}
    candidates: dict[str, list[str]] = {}
    curated: dict[str, set[str]] = {}
    for title in titles:
        qid = pages.get(title, {}).get("pageprops", {}).get("wikibase_item")
        claim = claims.get(qid or "", {})
        names: list[str] = list(claim.get("videos", []))
        curated[title] = {n.replace("_", " ") for n in names}
        category = claim.get("category")
        if category:
            for name in (f"Videos of {category}", category):
                if name not in categories:
                    categories[name] = category_videos(name)
            names += categories[f"Videos of {category}"]
        names += article[title][1]
        if category:
            names += categories[category]
        # Keep order, drop duplicates, and cap how many files are inspected per title.
        candidates[title] = list(dict.fromkeys(n.replace("_", " ") for n in names))[:15]
    video_meta = commons_videos(sorted({n for names in candidates.values() for n in names}))

    result: dict[str, dict] = {}
    missing: list[str] = []
    for title in titles:
        page = pages.get(title, {})
        if page.get("missing"):
            missing.append(title)
        coords = next((c for c in page.get("coordinates", []) if c.get("primary")), None)
        coordinate_source = "wikipedia" if coords else None
        qid = page.get("pageprops", {}).get("wikibase_item")
        if not coords and qid in fallback:
            lat, lon = fallback[qid]
            coords = {"lat": lat, "lon": lon}
            coordinate_source = f"wikidata:{qid}"
        image = images.get(page.get("pageimage", "").replace("_", " ")) or images.get(
            page.get("pageimage", "")
        )
        result[title] = {
            "page_url": page.get("canonicalurl"),
            "latitude": coords["lat"] if coords else None,
            "longitude": coords["lon"] if coords else None,
            "coordinate_source": coordinate_source,
            "image": image,
            "gallery": gallery(article[title][0], page.get("pageimage"), gallery_meta),
            "videos": choose_videos(title, candidates[title], curated[title], video_meta),
        }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with_coords = sum(1 for item in result.values() if item["latitude"] is not None)
    with_image = sum(1 for item in result.values() if item["image"])
    photos = sum(len(item["gallery"]) for item in result.values())
    clips = sum(len(item["videos"]) for item in result.values())
    with_video = sum(1 for item in result.values() if item["videos"])
    print(f"{len(result)} titles · {with_coords} with coordinates · {with_image} with images")
    print(f"{photos} gallery photos · {clips} videos across {with_video} titles")
    if missing:
        print("Missing pages:", ", ".join(missing))


if __name__ == "__main__":
    main()
