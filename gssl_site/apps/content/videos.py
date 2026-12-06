"""
The Meet GSSL and Solar MRV videos: the files that ship with the site, and the
checks an upload in the console has to pass.

The limits are the video packages' own (video_spec.json, from
docs/videos/): MP4 with H.264, the right shape and size for its slot,
three minutes at most, and "faststart", so playback can begin before the
whole file has downloaded. They are checked by reading the MP4's own boxes,
in Python, so the server needs no ffmpeg.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible

SPEC = json.loads((Path(__file__).with_name("video_spec.json")).read_text(encoding="utf-8"))

# Slot -> (label for messages, spec key)
VIDEO_SLOTS = {
    "web_1080": "web_1080p",
    "web_720": "web_720p",
    "mobile_1080": "mobile_1080x1920",
    "mobile_720": "mobile_720x1280",
}

# What ships with the site, under static/video/<folder>/.
SHIPPED = {
    "meet-gssl": {
        "web_1080": "web/meet-gssl-1080p.mp4",
        "web_720": "web/meet-gssl-720p.mp4",
        "mobile_1080": "mobile/meet-gssl-mobile-1080x1920.mp4",
        "mobile_720": "mobile/meet-gssl-mobile-720x1280.mp4",
        "poster_web": "web/meet-gssl-poster-1920x1080.webp",
        "poster_mobile": "mobile/meet-gssl-mobile-poster-1080x1920.webp",
        "captions": "captions/meet-gssl-en.vtt",
        "captions_mobile": "captions/meet-gssl-mobile-en.vtt",
    },
    "solar-mrv": {
        "web_1080": "web/gssl-solar-mrv-1080p.mp4",
        "web_720": "web/gssl-solar-mrv-720p.mp4",
        "mobile_1080": "mobile/gssl-solar-mrv-mobile-1080x1920.mp4",
        "mobile_720": "mobile/gssl-solar-mrv-mobile-720x1280.mp4",
        "poster_web": "web/gssl-solar-mrv-poster-1920x1080.webp",
        "poster_mobile": "mobile/gssl-solar-mrv-mobile-poster-1080x1920.webp",
        "captions": "captions/gssl-solar-mrv-en.vtt",
        "captions_mobile": "captions/gssl-solar-mrv-en.vtt",
    },
}


# --- reading an MP4 -----------------------------------------------------------

def _boxes(data: bytes, start: int = 0, end: int | None = None):
    """Yield (type, payload start, box end) for the boxes in data[start:end]."""
    end = len(data) if end is None else end
    pos = start
    while pos + 8 <= end:
        size, kind = struct.unpack(">I4s", data[pos:pos + 8])
        head = 8
        if size == 1:
            size = struct.unpack(">Q", data[pos + 8:pos + 16])[0]
            head = 16
        elif size == 0:
            size = end - pos
        if size < head:
            raise ValueError("bad box")
        yield kind.decode("latin-1"), pos + head, pos + size
        pos += size


def inspect_mp4(fileobj) -> dict:
    """
    Read what the checks need from an MP4: the order of its top-level boxes,
    its duration, and its video track's codec and size. Raises ValueError for
    a file that is not an MP4 this can read.
    """
    fileobj.seek(0)
    order, moov = [], None
    pos = 0
    while True:
        head = fileobj.read(16)
        if len(head) < 8:
            break
        size, kind = struct.unpack(">I4s", head[:8])
        kind = kind.decode("latin-1")
        if size == 1:
            size = struct.unpack(">Q", head[8:16])[0]
        elif size == 0:
            order.append(kind)
            break
        if size < 8:
            raise ValueError("bad box")
        order.append(kind)
        if kind == "moov":
            fileobj.seek(pos)
            moov = fileobj.read(size)
        pos += size
        fileobj.seek(pos)
    fileobj.seek(0)
    if not order or order[0] != "ftyp" or moov is None:
        raise ValueError("not an mp4")

    info = {"order": order, "duration": None, "codec": None, "width": None, "height": None}
    for kind, start, end in _boxes(moov, 8):
        if kind == "mvhd":
            version = moov[start]
            if version == 1:
                scale, length = struct.unpack(">IQ", moov[start + 20:start + 32])
            else:
                scale, length = struct.unpack(">II", moov[start + 12:start + 20])
            info["duration"] = length / scale if scale else None
        elif kind == "trak":
            track = _video_track(moov, start, end)
            if track and info["codec"] is None:
                info.update(track)
    return info


def _video_track(data, start, end):
    handler, entry = None, None

    def walk(s, e):
        nonlocal handler, entry
        for kind, ps, pe in _boxes(data, s, e):
            if kind in ("mdia", "minf", "stbl"):
                walk(ps, pe)
            elif kind == "hdlr":
                handler = data[ps + 8:ps + 12].decode("latin-1")
            elif kind == "stsd":
                # version/flags, entry count, then the first sample entry
                entry = ps + 8

    walk(start, end)
    if handler != "vide" or entry is None:
        return None
    codec = data[entry + 4:entry + 8].decode("latin-1")
    width, height = struct.unpack(">HH", data[entry + 32:entry + 36])
    return {"codec": codec, "width": width, "height": height}


# --- validators ---------------------------------------------------------------

def _suffix(name: str) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


@deconstructible
class VideoSlotValidator:
    """Check an uploaded video against its slot in video_spec.json."""

    def __init__(self, slot: str):
        self.slot = slot

    def __eq__(self, other):
        return isinstance(other, VideoSlotValidator) and other.slot == self.slot

    def __call__(self, uploaded):
        s, c = SPEC["slots"][VIDEO_SLOTS[self.slot]], SPEC["common"]
        name = getattr(uploaded, "name", "") or ""
        if _suffix(name) != "mp4":
            raise ValidationError(f"The video has to be an mp4 file. “{name}” is not.")
        size = getattr(uploaded, "size", 0) or 0
        if size > s["max_file_mb"] * 1_000_000:
            raise ValidationError(
                f"That video is {size / 1_000_000:.1f} MB and this slot takes "
                f"{s['max_file_mb']} MB at most."
            )
        try:
            uploaded.open("rb")
            info = inspect_mp4(uploaded)
        except (ValueError, struct.error, UnicodeDecodeError, OSError):
            raise ValidationError("That file could not be read as an MP4 video.")
        if info["codec"] not in ("avc1", "avc3"):
            raise ValidationError("The video has to be H.264. Export it again as H.264 (MP4).")
        w, h = info["width"], info["height"]
        if not w or not h or abs((w / h) / s["ratio"] - 1) > c["aspect_tolerance"]:
            raise ValidationError(f"This slot takes a {s['aspect_ratio']} video; this one is {w} × {h}.")
        if not (s["min_width"] <= w <= s["max_width"] and s["min_height"] <= h <= s["max_height"]):
            raise ValidationError(
                f"This slot takes {s['min_width']} × {s['min_height']} up to "
                f"{s['max_width']} × {s['max_height']}; this one is {w} × {h}."
            )
        if info["duration"] and info["duration"] > c["max_duration_s"]:
            raise ValidationError(f"The video can be {c['max_duration_s'] // 60} minutes long at most.")
        if c["faststart_required"] and "mdat" in info["order"] and \
                info["order"].index("moov") > info["order"].index("mdat"):
            raise ValidationError(
                "Export it again with “fast start” (web optimised) turned on, so it "
                "starts playing before it has finished downloading."
            )


@deconstructible
class PosterValidator:
    """A poster: jpg or webp, the right shape and size, and small."""

    def __init__(self, kind: str):
        self.kind = kind

    def __eq__(self, other):
        return isinstance(other, PosterValidator) and other.kind == self.kind

    def __call__(self, uploaded):
        p = SPEC["posters"][self.kind]
        name = getattr(uploaded, "name", "") or ""
        if _suffix(name) not in ("jpg", "jpeg", "webp"):
            raise ValidationError(f"The poster has to be a jpg or webp. “{name}” is not.")
        size = getattr(uploaded, "size", 0) or 0
        if size > p["max_kb"] * 1000:
            raise ValidationError(f"The poster is {size // 1000} KB; it can be {p['max_kb']} KB at most.")
        try:
            from PIL import Image

            uploaded.open("rb")
            with Image.open(uploaded) as image:
                w, h = image.size
            uploaded.seek(0)
        except Exception:
            raise ValidationError("That file could not be read as a picture.")
        (min_w, min_h), (max_w, max_h) = p["min"], p["max"]
        a, b = (int(x) for x in p["aspect"].split(":"))
        if abs((w / h) / (a / b) - 1) > SPEC["common"]["aspect_tolerance"] or \
                not (min_w <= w <= max_w and min_h <= h <= max_h):
            raise ValidationError(
                f"The poster has to be {p['aspect']}, from {min_w} × {min_h} up to "
                f"{max_w} × {max_h}; this one is {w} × {h}."
            )


def validate_captions(uploaded) -> None:
    """WebVTT, UTF-8, 100 KB at most."""
    name = getattr(uploaded, "name", "") or ""
    if _suffix(name) != "vtt":
        raise ValidationError(f"Captions have to be a WebVTT (.vtt) file. “{name}” is not.")
    limit = SPEC["captions"]["max_kb"] * 1000
    if (getattr(uploaded, "size", 0) or 0) > limit:
        raise ValidationError(f"Captions can be {SPEC['captions']['max_kb']} KB at most.")
    try:
        uploaded.open("rb")
        head = uploaded.read(limit + 1).decode("utf-8-sig")
        uploaded.seek(0)
    except (UnicodeDecodeError, OSError):
        raise ValidationError("Captions have to be saved as UTF-8 text.")
    if not head.startswith("WEBVTT"):
        raise ValidationError("That is not a WebVTT file: it has to start with “WEBVTT”.")
