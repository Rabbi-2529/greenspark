# Green Spark Solar MRV platform: web and mobile package

> **On the site:** the videos, posters and WebVTT captions are in `gssl_site/static/video/solar-mrv/` (`web/`, `mobile/`, `captions/`); the SRT captions are in `docs/videos/captions/`. They can be replaced in the console under **Videos › Solar MRV**, which checks each upload against the limits below (`gssl_site/apps/content/video_spec.json`).

The 1:27 Solar MRV platform video (rooftop solar to carbon credits), optimised for the web, with a vertical version for phones.

## What is in this folder

| Folder | Contents |
|---|---|
| `web/` | 16:9 landscape video at 1920 × 1080 and 1280 × 720, plus the poster as JPEG and WebP |
| `mobile/` | 9:16 vertical video at 1080 × 1920 and 720 × 1280, plus the vertical poster as JPEG and WebP |
| `captions/` | English captions as WebVTT and SRT. Captions are already burnt into every video, so these files are for screen readers, search and transcripts. Do not set the track to `default`, or the captions appear twice. |
| `video-spec.json` | The same limits as below, machine-readable, for backend validation |
| `embed-example.html` | A lazy-loading player that picks the right file for the screen |

## Delivered files

| File | Size (W × H) | Duration | File size | Total bitrate |
|---|---|---|---|---|
| `web/gssl-solar-mrv-1080p.mp4` | 1920 × 1080 | 87.4 s | 18.57 MB | 1700 kb/s |
| `web/gssl-solar-mrv-720p.mp4` | 1280 × 720 | 87.4 s | 8.8 MB | 806 kb/s |
| `mobile/gssl-solar-mrv-mobile-1080x1920.mp4` | 1080 × 1920 | 87.4 s | 14.03 MB | 1284 kb/s |
| `mobile/gssl-solar-mrv-mobile-720x1280.mp4` | 720 × 1280 | 87.4 s | 7.14 MB | 653 kb/s |

| Poster | Size (W × H) | File size |
|---|---|---|
| `web/gssl-solar-mrv-poster-1920x1080.jpg` | 1920 × 1080 | 74.8 KB |
| `web/gssl-solar-mrv-poster-1920x1080.webp` | 1920 × 1080 | 27.5 KB |
| `mobile/gssl-solar-mrv-mobile-poster-1080x1920.jpg` | 1080 × 1920 | 67.4 KB |
| `mobile/gssl-solar-mrv-mobile-poster-1080x1920.webp` | 1080 × 1920 | 23.1 KB |

| Captions | File size |
|---|---|
| `captions/gssl-solar-mrv-en.srt` | 1.7 KB |
| `captions/gssl-solar-mrv-en.vtt` | 1.7 KB |

The web poster is the opening brand frame (Green Spark lockup, “Rooftop solar · Carbon credit platform”); the mobile poster is the completed MRV system chain, under the Green Spark header.

## Encoding (all four videos)

- **Container:** MP4 with `+faststart`, so the index (moov) is at the front and playback starts before the whole file downloads.
- **Video:** H.264 High profile, `yuv420p`, 30 fps, CRF 20–21 with a capped peak rate (4.5 Mb/s for 1080p and 1080 × 1920, 2.5 Mb/s for 720p and 720 × 1280).
- **Keyframes:** a closed keyframe every 2 s (`-g 60`, no scene-cut keyframes), so seeking is quick and the file can be segmented for HLS later without re-encoding.
- **Colour:** BT.709, tagged in the file, so brand colours look the same in Chrome, Safari and Firefox.
- **Audio:** AAC-LC, 128 kb/s, 48 kHz stereo, normalised to about −16 LUFS with peaks at −1.5 dBTP.

The web files are the original video re-encoded: same picture, regular 2 s keyframes (the original had gaps of up to 8 s, which made seeking slow), corrected colour tagging and normalised loudness. The vertical version places the picture between a Green Spark header and large captions; the small burnt-in caption strip of the original is cropped off there and replaced with captions sized for a phone.

## Maximum limits for the backend

Use these when you validate an upload for each slot. They are maximums with headroom, not the exact sizes above. The `1080p` and `1080x1920` slots hold the main files; the `720p` and `720x1280` slots hold the lighter fallbacks for small screens and slow connections. If the backend keeps only one video per orientation, use the main-slot limits: **16:9, at most 1920 × 1080 and 40 MB** for web, **9:16, at most 1080 × 1920 and 40 MB** for mobile.

| Slot | Aspect ratio (W ÷ H) | Minimum W × H | Maximum W × H | Maximum file size | Maximum video bitrate |
|---|---|---|---|---|---|
| `web_1080p` | 16:9 (1.7778) | 1280 × 720 | 1920 × 1080 | 40 MB | 5000 kb/s |
| `web_720p` | 16:9 (1.7778) | 960 × 540 | 1280 × 720 | 20 MB | 3000 kb/s |
| `mobile_1080x1920` | 9:16 (0.5625) | 720 × 1280 | 1080 × 1920 | 40 MB | 5000 kb/s |
| `mobile_720x1280` | 9:16 (0.5625) | 540 × 960 | 720 × 1280 | 20 MB | 3000 kb/s |
| `poster_web` | 16:9 (1.7778) | 1280 × 720 | 1920 × 1080 | 500 KB | – |
| `poster_mobile` | 9:16 (0.5625) | 720 × 1280 | 1080 × 1920 | 600 KB | – |
| `captions` | – | – | – | 100 KB (.vtt, UTF-8) | – |

Rules for every video slot:

- Aspect ratio tolerance ±1 %: accept when `abs((width / height) / target − 1) ≤ 0.01`.
- Container MP4 (`video/mp4`); video codec H.264 (`h264`), High or Main profile, `yuv420p`.
- Frame rate 30 fps or less; duration 180 s or less.
- Audio AAC, 44.1 or 48 kHz, 192 kb/s or less.
- Faststart: the `moov` atom must come before `mdat`. Reject or re-mux (`ffmpeg -i in.mp4 -c copy -movflags +faststart out.mp4`) when it does not.
- Keyframe interval 2 s or less (recommended; check with ffprobe if you transcode on the server).

### Validating in Django with ffprobe

```python
import json, subprocess
from django.core.exceptions import ValidationError

SPEC = json.load(open("video-spec.json"))

def validate_video(path, slot):
    s, c = SPEC["slots"][slot], SPEC["common"]
    p = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
        capture_output=True, text=True, check=True).stdout)
    v = next(x for x in p["streams"] if x["codec_type"] == "video")
    w, h = int(v["width"]), int(v["height"])
    if abs((w / h) / s["ratio"] - 1) > c["aspect_tolerance"]:
        raise ValidationError(f"Aspect ratio must be {s['aspect_ratio']}")
    if not (s["min_width"] <= w <= s["max_width"] and s["min_height"] <= h <= s["max_height"]):
        raise ValidationError(f"Size must be between {s['min_width']}x{s['min_height']} and {s['max_width']}x{s['max_height']}")
    if int(p["format"]["size"]) > s["max_file_mb"] * 1_000_000:
        raise ValidationError(f"File must be {s['max_file_mb']} MB or less")
    if float(p["format"]["duration"]) > c["max_duration_s"]:
        raise ValidationError(f"Video must be {c['max_duration_s']} s or less")
    if v["codec_name"] != c["video_codec"] or v.get("pix_fmt") != c["pixel_format"]:
        raise ValidationError("Video must be H.264, yuv420p")
    num, den = map(int, v["r_frame_rate"].split("/"))
    if num / den > c["max_fps"] + 0.01:
        raise ValidationError("Frame rate must be 30 fps or less")
    head = open(path, "rb").read(1 << 20)
    moov, mdat = head.find(b"moov"), head.find(b"mdat")
    if c["faststart_required"] and (moov < 0 or 0 <= mdat < moov):
        raise ValidationError("Re-export with faststart (moov before mdat)")
```

## Putting it on the site

- Serve the files from a CDN or static host with `Accept-Ranges: bytes` (range requests), `Content-Type: video/mp4`, and a long cache, for example `Cache-Control: public, max-age=31536000, immutable`. Rename the file when you replace it.
- Keep `preload="none"` (or `metadata`) and always set the poster, so nothing heavy loads until the visitor presses play.
- Pick the file by shape and width: vertical files for portrait phones, landscape for everything else; 720p for narrow screens or Save-Data, 1080p for the rest. `embed-example.html` does this.
- With the site's lazy hero pattern: `<video data-hero-video data-src="web/gssl-solar-mrv-1080p.mp4" poster="web/gssl-solar-mrv-poster-1920x1080.webp" muted loop playsinline preload="none">`.

```html
<video id="v" controls playsinline preload="none"
       poster="web/gssl-solar-mrv-poster-1920x1080.webp"
       data-web-1080="web/gssl-solar-mrv-1080p.mp4" data-web-720="web/gssl-solar-mrv-720p.mp4"
       data-mob-1080="mobile/gssl-solar-mrv-mobile-1080x1920.mp4" data-mob-720="mobile/gssl-solar-mrv-mobile-720x1280.mp4"
       data-poster-mobile="mobile/gssl-solar-mrv-mobile-poster-1080x1920.webp" width="1920" height="1080">
  <track kind="captions" srclang="en" label="English" src="captions/gssl-solar-mrv-en.vtt">
</video>
```
