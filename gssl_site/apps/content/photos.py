"""
Where a photograph's files are, and what happens when one is missing.

The site's photographs are static files with several renditions each:
``img/photos/gallery-1-600.jpg`` and ``-1600.jpg``, plus a WebP of every size.
The design build hand-wrote that markup; a content row only needs the base name
and the widths that exist for it, and the rest is built from those two.

Resolving the URLs here rather than with ``{% static %}`` in the template means
one place decides what happens when the file is not there. Under production's
hashed static files ``{% static %}`` **raises** for a name that is not in the
manifest, so a photo name with a typo in it would take the page down rather
than leave a gap -- the latent risk ``HomePage.video_name`` already carries,
and one an editable gallery would hand to whoever mistypes first. Here a
missing rendition is dropped from the markup instead.

Reading and resizing happen here too, for an upload: ``validate_upload`` and
``shrink`` are what the console calls when a row is saved. Nothing in this
module runs during a page render except the URL builders.
"""

from __future__ import annotations

from pathlib import Path
from typing import NamedTuple

from django.conf import settings
from django.core.exceptions import ValidationError
from django.templatetags.static import static

# Every photograph on the site lives here, under the static root.
PHOTO_DIR = "img/photos"

# The renditions the design build's photo pipeline produces. A width outside
# this set is not refused -- it just has to exist on disk like any other.
KNOWN_WIDTHS = (480, 573, 600, 960, 1200, 1600, 1920)


def static_url(path: str) -> str:
    """
    The URL for a static file, or "" when there is no such file.

    ManifestStaticFilesStorage raises ValueError for a name it has never
    hashed, which is the production answer to a mistyped photo name. An empty
    string is the signal to leave that rendition out of the markup.
    """
    try:
        return static(path)
    except ValueError:
        return ""


def rendition(name: str, width: int, ext: str = "jpg") -> str:
    """The URL of one rendition, e.g. ``gallery-1`` at 600 as a jpg."""
    if not name:
        return ""
    return static_url(f"{PHOTO_DIR}/{name}-{width}.{ext}")


def srcset(name: str, widths, ext: str = "jpg") -> str:
    """
    A ``srcset`` value: every rendition that exists, smallest first.

    A width whose file is missing is left out rather than named, so a broken
    entry cannot send the browser after a 404.
    """
    parts = []
    for width in widths:
        url = rendition(name, width, ext)
        if url:
            parts.append(f"{url} {width}w")
    return ", ".join(parts)


def parse_widths(value: str) -> list[int]:
    """``"600, 1600"`` -> ``[600, 1600]``, smallest first, duplicates dropped."""
    widths = set()
    for part in (value or "").split(","):
        part = part.strip()
        if part.isdigit() and int(part) > 0:
            widths.add(int(part))
    return sorted(widths)


def source_path(name: str, width: int, ext: str = "jpg", folder: str = PHOTO_DIR) -> Path | None:
    """Where a rendition sits on disk, or None when it is not there."""
    if not name or not settings.STATICFILES_DIRS:
        return None
    path = Path(settings.STATICFILES_DIRS[0]) / folder / f"{name}-{width}.{ext}"
    return path if path.is_file() else None


def measure(name: str, width: int, ext: str = "jpg") -> tuple[int, int] | None:
    """
    The real pixel size of a rendition, or None when it cannot be read.

    Used to fill in a photo's ``width`` and ``height`` when a row is saved, so
    the numbers in the markup are the file's own rather than something typed
    from memory. Those two attributes are what stops the gallery jumping about
    as it loads, and a wrong pair is worse than none.
    """
    path = source_path(name, width, ext)
    if path is None:
        return None
    try:
        from PIL import Image

        with Image.open(path) as image:
            return int(image.width), int(image.height)
    except Exception:
        # Pillow missing, or a file that is not an image. Either way the row
        # saves and the markup goes out without the two attributes.
        return None


# --- One photograph, as a template needs it ---------------------------------

class Picture(NamedTuple):
    """Everything a ``<picture>`` needs, with "" for anything there is none of."""

    src: str           # what the <img> loads
    srcset: str        # the jpgs, or "" when there is only one file
    webp_srcset: str   # the webps, or "" when there are none
    largest: str       # what a lightbox opens


EMPTY = Picture("", "", "", "")


def picture(name: str = "", widths: str = "", upload=None, prefer: int | None = None) -> Picture:
    """
    Resolve a photograph, whichever of the two kinds it is.

    An **upload** is one file: it is its own src and its own largest, and it
    carries no srcset, because offering the browser a choice of one tells it
    nothing. A photograph that **ships with the site** has a rendition per
    width, and ``prefer`` says which one the ``<img>`` should load -- the
    smallest by default, which is what a grid wants, or a named width for a
    card that is bigger than a thumbnail.
    """
    if upload:
        return Picture(upload.url, "", "", upload.url)
    sizes = parse_widths(widths)
    if not name or not sizes:
        return EMPTY
    wanted = prefer if prefer in sizes else sizes[0]
    return Picture(
        rendition(name, wanted),
        srcset(name, sizes),
        srcset(name, sizes, "webp"),
        rendition(name, sizes[-1]),
    )


# The renditions a full-width hero illustration is cut to. Every illustration
# in the design build has all six; one that is missing simply drops out of the
# markup rather than sending the browser after a 404.
HERO_WIDTHS = (1280, 1920)


class Hero(NamedTuple):
    mobile_webp: str
    mobile_jpg: str
    webp_srcset: str
    jpg_srcset: str
    src: str


def illustration(name: str) -> Hero:
    """The six files behind a page hero, by the illustration's base name."""
    if not name:
        return Hero("", "", "", "", "")
    base = "img/illustrations"
    return Hero(
        static_url(f"{base}/{name}-m.webp"),
        static_url(f"{base}/{name}-m.jpg"),
        ", ".join(
            f"{static_url(f'{base}/{name}-{w}.webp')} {w}w" for w in HERO_WIDTHS
            if static_url(f"{base}/{name}-{w}.webp")
        ),
        ", ".join(
            f"{static_url(f'{base}/{name}-{w}.jpg')} {w}w" for w in HERO_WIDTHS
            if static_url(f"{base}/{name}-{w}.jpg")
        ),
        static_url(f"{base}/{name}-1280.jpg"),
    )


# --- Uploaded photographs ---------------------------------------------------
#
# The nine photographs the design build ships are static files with a set of
# renditions each. A photograph Green Spark adds through the console is one
# file in MEDIA_ROOT, with no renditions, so it is served at its own size --
# which is why it is scaled down on the way in rather than left as the 4000px
# file a phone produces.

def validate_upload(uploaded) -> None:
    """Refuse a file the gallery should not be serving, by name and by size."""
    name = getattr(uploaded, "name", "") or ""
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if suffix not in settings.UPLOAD_IMAGE_EXTENSIONS:
        allowed = ", ".join(settings.UPLOAD_IMAGE_EXTENSIONS)
        raise ValidationError(
            f"A photograph has to be one of: {allowed}. "
            f"“{name}” is not, so it would not be shown as a picture."
        )
    size = getattr(uploaded, "size", 0) or 0
    limit = settings.UPLOAD_IMAGE_MAX_BYTES
    if size > limit:
        raise ValidationError(
            f"That photograph is {size / 1024 / 1024:.1f} MB and the limit is "
            f"{limit / 1024 / 1024:.0f} MB. Save it smaller and try again."
        )


def shrink(path) -> tuple[int, int] | None:
    """
    Scale a saved upload down to ``UPLOAD_IMAGE_MAX_EDGE`` and report its size.

    Returns the pixel size the file ends up at, or None when it cannot be read
    — in which case the row still saves and the markup goes out without the
    width and height, the same as for a static photograph whose file is gone.
    """
    try:
        from PIL import Image

        with Image.open(path) as image:
            image.load()
            width, height = image.size
            edge = settings.UPLOAD_IMAGE_MAX_EDGE
            if max(width, height) <= edge:
                return int(width), int(height)
            scale = edge / max(width, height)
            size = (max(1, round(width * scale)), max(1, round(height * scale)))
            resized = image.resize(size, Image.LANCZOS)
            # Keep the format the file already has: the name says .jpg or
            # .png and nginx serves it by that name.
            resized.save(path, format=image.format, quality=82, optimize=True)
            return size
    except Exception:
        return None
