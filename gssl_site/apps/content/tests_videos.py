"""
Meet GSSL and Solar MRV: the shipped files reach the page, an upload replaces
them, and the console refuses a file outside the video package's limits.
"""

import io
import shutil
import struct
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Video
from .videos import SHIPPED, PosterValidator, VideoSlotValidator, inspect_mp4, validate_captions

STATIC = Path(settings.BASE_DIR) / "static" / "video"


def box(kind: str, payload: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(payload), kind.encode()) + payload


def mp4(width=1920, height=1080, codec="avc1", seconds=60, faststart=True, mdat=b"\0" * 64) -> bytes:
    """A minimal MP4 with the boxes inspect_mp4 reads."""
    mvhd = box("mvhd", b"\0" * 12 + struct.pack(">II", 1000, int(seconds * 1000)) + b"\0" * 80)
    hdlr = box("hdlr", b"\0" * 8 + b"vide" + b"\0" * 13)
    entry = box(codec, b"\0" * 6 + b"\0\1" + b"\0" * 16 + struct.pack(">HH", width, height) + b"\0" * 50)
    stsd = box("stsd", b"\0" * 4 + struct.pack(">I", 1) + entry)
    trak = box("trak", box("mdia", hdlr + box("minf", box("stbl", stsd))))
    moov = box("moov", mvhd + trak)
    ftyp = box("ftyp", b"isom\0\0\2\0isomavc1")
    data = box("mdat", mdat)
    return ftyp + (moov + data if faststart else data + moov)


def upload(name, data):
    return SimpleUploadedFile(name, data)


def picture(width, height, fmt="JPEG"):
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (20, 60, 40)).save(buffer, format=fmt)
    return buffer.getvalue()


class ShippedVideoTests(TestCase):
    def test_every_shipped_file_is_on_disk_and_within_its_limits(self):
        for key, files in SHIPPED.items():
            for slot, rel in files.items():
                path = STATIC / key / rel
                with self.subTest(file=str(rel)):
                    self.assertTrue(path.is_file(), path)
                    with open(path, "rb") as fh:
                        f = SimpleUploadedFile(path.name, fh.read())
                    if slot.startswith(("web", "mobile")):
                        VideoSlotValidator(slot)(f)
                    elif slot.startswith("poster"):
                        PosterValidator(slot.split("_")[1])(f)
                    else:
                        validate_captions(f)

    def test_meet_gssl_plays_the_new_cuts(self):
        body = self.client.get(reverse("website:home")).content.decode()
        for name in ("meet-gssl-1080p.mp4", "meet-gssl-720p.mp4",
                     "meet-gssl-mobile-1080x1920.mp4", "meet-gssl-mobile-720x1280.mp4",
                     "meet-gssl-poster-1920x1080.webp", "meet-gssl-mobile-poster-1080x1920.webp",
                     "meet-gssl-en.vtt", "meet-gssl-mobile-en.vtt"):
            with self.subTest(file=name):
                self.assertIn(name, body)
        self.assertIn('<track kind="captions" srclang="en" label="English"', body)
        self.assertNotIn(" default", body[body.index("<track"):body.index("<track") + 200])

    def test_the_about_page_carries_the_same_video(self):
        body = self.client.get(reverse("website:about")).content.decode()
        self.assertIn("meet-gssl-1080p.mp4", body)

    def test_rooftop_solar_plays_the_solar_mrv_video(self):
        body = self.client.get(reverse("website:programme_rooftop_solar")).content.decode()
        self.assertIn("gssl-solar-mrv-1080p.mp4", body)
        self.assertIn("gssl-solar-mrv-mobile-720x1280.mp4", body)
        self.assertIn("gssl-solar-mrv-en.vtt", body)

    def test_the_page_still_renders_without_the_rows(self):
        Video.objects.all().delete()
        body = self.client.get(reverse("website:home")).content.decode()
        self.assertIn("meet-gssl-1080p.mp4", body)


class UploadedVideoTests(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp(prefix="gssl-media-")
        self.addCleanup(shutil.rmtree, media, True)
        override = override_settings(MEDIA_ROOT=media)
        override.enable()
        self.addCleanup(override.disable)
        self.video = Video.objects.get(key=Video.MEET_GSSL)

    def put(self, **files):
        for field, name in files.items():
            getattr(self.video, field).save(name, ContentFile(b"x"), save=False)
        self.video.save()

    def test_uploads_replace_the_shipped_set(self):
        self.put(web_1080="new-1080.mp4", poster_web="new.jpg")
        body = self.client.get(reverse("website:home")).content.decode()
        self.assertIn("/media/videos/new-1080.mp4", body)
        self.assertNotIn("meet-gssl-1080p.mp4", body)
        self.assertNotIn("meet-gssl-mobile", body)
        # Nothing uploaded for captions: no track that would not match.
        self.assertNotIn("<track", body[body.index('id="meet-gssl"'):])

    def test_missing_sizes_and_shapes_fall_back_to_the_uploads(self):
        self.put(web_720="new-720.mp4", poster_web="new.jpg")
        s = self.video.sources()
        self.assertTrue(s["web_1080"].endswith("new-720.mp4"))
        self.assertEqual(s["mobile_1080"], s["web_1080"])
        self.assertEqual(s["poster_mobile"], s["poster_web"])

    def test_phone_cut_keeps_its_own_poster_and_captions(self):
        self.put(web_1080="w.mp4", poster_web="w.jpg", mobile_720="m.mp4",
                 poster_mobile="m.jpg", captions="c.vtt", captions_mobile="cm.vtt")
        s = self.video.sources()
        self.assertTrue(s["mobile_1080"].endswith("m.mp4"))
        self.assertTrue(s["poster_mobile"].endswith("m.jpg"))
        self.assertTrue(s["captions_mobile"].endswith("cm.vtt"))

    def test_an_upload_needs_a_computer_video_and_posters(self):
        self.video.mobile_1080.name = "videos/m.mp4"
        with self.assertRaises(ValidationError) as caught:
            self.video.clean()
        self.assertEqual(set(caught.exception.message_dict),
                         {"web_1080", "poster_web", "poster_mobile"})

    def test_the_console_form_offers_every_slot(self):
        from django.contrib.auth import get_user_model

        user = get_user_model().objects.create_superuser("v", "", "pw-for-tests-only")
        self.client.force_login(user)
        body = self.client.get(f"/office/videos/{self.video.pk}/edit/").content.decode()
        for field in ("web_1080", "web_720", "mobile_1080", "mobile_720",
                      "poster_web", "poster_mobile", "captions", "captions_mobile"):
            with self.subTest(field=field):
                self.assertIn(f'name="{field}"', body)
        self.assertIn('enctype="multipart/form-data"', body)


class VideoValidatorTests(TestCase):
    def check(self, slot, data, name="v.mp4"):
        VideoSlotValidator(slot)(upload(name, data))

    def test_a_good_file_passes(self):
        self.check("web_1080", mp4())
        self.check("mobile_720", mp4(720, 1280))

    def test_reads_what_it_needs(self):
        info = inspect_mp4(io.BytesIO(mp4(1280, 720, seconds=87.4)))
        self.assertEqual((info["codec"], info["width"], info["height"]), ("avc1", 1280, 720))
        self.assertAlmostEqual(info["duration"], 87.4)

    def test_refuses_what_the_package_rules_out(self):
        cases = {
            "not mp4": (mp4(), "v.mov"),
            "not an mp4 inside": (b"hello world, not a video", "v.mp4"),
            "not H.264": (mp4(codec="av01"), "v.mp4"),
            "wrong shape": (mp4(1080, 1920), "v.mp4"),
            "too big for the slot": (mp4(2560, 1440), "v.mp4"),
            "too long": (mp4(seconds=181), "v.mp4"),
            "no faststart": (mp4(faststart=False), "v.mp4"),
        }
        for label, (data, name) in cases.items():
            with self.subTest(label), self.assertRaises(ValidationError):
                self.check("web_1080", data, name)

    def test_refuses_a_file_over_the_slot_size(self):
        with self.assertRaises(ValidationError):
            self.check("web_720", mp4(1280, 720, mdat=b"\0" * 20_000_001))

    def test_posters(self):
        PosterValidator("web")(upload("p.jpg", picture(1920, 1080)))
        PosterValidator("mobile")(upload("p.webp", picture(720, 1280, "WEBP")))
        for label, (kind, name, data) in {
            "png": ("web", "p.png", picture(1920, 1080, "PNG")),
            "wrong shape": ("web", "p.jpg", picture(1080, 1920)),
            "too small": ("mobile", "p.jpg", picture(540, 960)),
        }.items():
            with self.subTest(label), self.assertRaises(ValidationError):
                PosterValidator(kind)(upload(name, data))

    def test_captions(self):
        validate_captions(upload("c.vtt", b"WEBVTT\n\n00:00.000 --> 00:01.000\nHello\n"))
        for label, (name, data) in {
            "srt": ("c.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHello\n"),
            "no header": ("c.vtt", b"00:00.000 --> 00:01.000\nHello\n"),
            "not utf-8": ("c.vtt", b"WEBVTT\n\n\xff\xfe"),
        }.items():
            with self.subTest(label), self.assertRaises(ValidationError):
                validate_captions(upload(name, data))
