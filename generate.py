"""Refresh the public RSS for 奇遇志. Run with Python 3.9+ (standard library)."""

import argparse
import json
import os
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import format_datetime
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


SHOW_ID = 6821559322
LIMIT = 200
LOOKUP = f"https://itunes.apple.com/lookup?id={SHOW_ID}&country=cn&entity=podcastEpisode&limit={LIMIT}"
SHOW_PAGE = "https://www.xiaoyuzhoufm.com/podcast/6ab61e1cd95d26700416aaa6"
# Public profile of this show. Apple supplies the episode records on each run.
AUTHOR = "智毓"
SUMMARY = "听一段奇遇，找到人生杠杆，撬动更大更精彩的世界"
ARTWORK = "https://image.xyzcdn.net/Fv_t3UK84dhcxjV5ynWGR861bNrV.jpg"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
ATOM = "{http://www.w3.org/2005/Atom}"
ET.register_namespace("itunes", ITUNES[1:-1])
ET.register_namespace("atom", ATOM[1:-1])


def fetch(url, reader, headers=None):
    request = Request(url, headers={"User-Agent": "QiyuzhiFeed/1.0", **(headers or {})})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                return reader(response)
        except (OSError, HTTPException) as error:
            if isinstance(error, HTTPError):
                error.close()
                if error.code < 500 and error.code not in (408, 429):
                    raise
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def audio_headers(response):
    mime = response.headers.get_content_type()
    if not mime.startswith("audio/") or not response.read(1):
        raise ValueError(f"Expected a nonempty audio file at {response.url}")
    if response.status == 206:
        match = re.fullmatch(r"bytes 0-0/(\d+)", response.headers.get("Content-Range", ""))
        if not match:
            raise ValueError(f"Missing full audio length at {response.url}")
        size = int(match[1])
    elif response.status == 200:
        size = int(response.headers.get("Content-Length", 0))
    else:
        raise ValueError(f"Unexpected audio response {response.status} at {response.url}")
    if size < 1:
        raise ValueError(f"Invalid audio length at {response.url}")
    return str(size), mime


def element(parent, tag, value):
    ET.SubElement(parent, tag).text = value


def episode_item(episode):
    for field in ("episodeUrl", "trackName", "episodeGuid", "releaseDate", "description", "trackViewUrl"):
        if not isinstance(episode.get(field), str) or not episode[field].strip():
            raise ValueError(f"Missing {field} in episode {episode.get('trackId')}")
    url = episode["episodeUrl"]
    if urlsplit(url).scheme not in ("https", "http"):
        raise ValueError(f"Invalid episodeUrl for {episode['trackName']}")
    length, mime = fetch(url, audio_headers, {"Range": "bytes=0-0", "Accept-Encoding": "identity"})
    item = ET.Element("item")
    element(item, "title", episode["trackName"])
    element(item, "link", episode["trackViewUrl"])
    ET.SubElement(item, "guid", isPermaLink="false").text = episode["episodeGuid"]
    released = datetime.fromisoformat(episode["releaseDate"].replace("Z", "+00:00"))
    element(item, "pubDate", format_datetime(released.astimezone(timezone.utc), usegmt=True))
    element(item, "description", episode["description"])
    ET.SubElement(item, "enclosure", url=url, type=mime, length=length)
    if episode.get("trackTimeMillis") is not None:
        element(item, ITUNES + "duration", str(episode["trackTimeMillis"] // 1000))
    return item


def build(owner_email="", feed_url=""):
    rows = fetch(LOOKUP, json.load)["results"]
    show, = [row for row in rows if row.get("kind") == "podcast" and row.get("collectionId") == SHOW_ID]
    episodes = [row for row in rows if row.get("kind") == "podcast-episode" and row.get("collectionId") == SHOW_ID]
    guids = {row["episodeGuid"] for row in episodes}
    if not episodes or len(rows) != len(episodes) + 1 or not all(guids) or len(guids) != len(episodes):
        raise ValueError(f"Invalid Apple catalog: {len(episodes)} rows, {len(guids)} GUIDs")

    root = ET.Element("rss", version="2.0")
    channel = ET.SubElement(root, "channel")
    element(channel, "title", show["collectionName"])
    element(channel, "link", SHOW_PAGE)
    element(channel, "description", SUMMARY)
    element(channel, "language", "zh-Hans")
    element(channel, ITUNES + "author", AUTHOR)
    ET.SubElement(channel, ITUNES + "image", href=ARTWORK)
    if show.get("collectionExplicitness") in ("explicit", "notExplicit", "cleaned"):
        element(channel, ITUNES + "explicit", str(show["collectionExplicitness"] == "explicit").lower())
    for genre in episodes[0].get("genres", []):
        if genre.get("id") == show["genreIds"][0]:
            ET.SubElement(channel, ITUNES + "category", text=genre["name"])
            break
    if owner_email:
        if not re.fullmatch(r"[^@\s]+@[^@\s]+", owner_email):
            raise ValueError("Invalid PODCAST_OWNER_EMAIL")
        owner = ET.SubElement(channel, ITUNES + "owner")
        element(owner, ITUNES + "name", AUTHOR)
        element(owner, ITUNES + "email", owner_email)
    if feed_url:
        location = urlsplit(feed_url)
        if location.scheme not in ("https", "http") or not location.netloc:
            raise ValueError("FEED_URL must be an absolute HTTP(S) URL")
        ET.SubElement(channel, ATOM + "link", rel="self", href=feed_url, type="application/rss+xml")
    episodes.sort(key=lambda episode: episode["releaseDate"], reverse=True)
    with ThreadPoolExecutor(max_workers=4) as workers:
        channel.extend(workers.map(episode_item, episodes))
    ET.indent(root)
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True) + b"\n"
    ET.fromstring(data)
    return data, len(episodes)


def update(path):
    data, count = build(os.environ.get("PODCAST_OWNER_EMAIL", "").strip(),
                        os.environ.get("FEED_URL", "").strip())
    if path.exists() and path.read_bytes() == data:
        return f"Unchanged ({count} episodes): {path}"
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = tempfile.NamedTemporaryFile(dir=path.parent, prefix=".feed-", delete=False)
    pending = Path(temp.name)
    try:
        with temp:
            temp.write(data)
        if os.name == "posix":
            pending.chmod(0o644)
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)
    return f"Updated ({count} episodes): {path}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("feed.xml"))
    try:
        print(update(parser.parse_args().output))
    except (OSError, HTTPException, KeyError, ValueError, TypeError, ET.ParseError) as error:
        print(f"RSS update failed: {error}", file=sys.stderr)
        sys.exit(1)
