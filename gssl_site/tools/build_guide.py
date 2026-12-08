"""
Build the console's user guide as a PDF.

    python tools/build_guide.py

Writes static/console/docs/green-spark-guide.pdf, which the console links to
under Settings. Rebuild it whenever the guide text below changes, and commit
the result: the PDF is served as a static file, so it has to be in the
repository rather than generated on the server.

No third-party library. A PDF is a text format and the fourteen standard
fonts need no embedding, so the whole thing is written here with the standard
library -- which keeps reportlab out of requirements.txt for a file that is
built once and committed.
"""

from __future__ import annotations

import sys
import zlib
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "static" / "console" / "docs" / "green-spark-guide.pdf"

# A4, in points.
PAGE_W, PAGE_H = 595.28, 841.89
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 56.0, 72.0, 60.0
BODY_SIZE, BODY_LEAD = 10.0, 15.0
GREEN = (0.016, 0.596, 0.267)        # #049844, the panel's own green
INK = (0.067, 0.098, 0.157)          # #111928
MUTED = (0.294, 0.333, 0.388)        # #4B5563

# Helvetica at 10pt averages a shade under 5pt a character. 92 keeps the
# longest plausible line inside the measure without measuring every glyph.
WRAP = 92


def esc(text: str) -> str:
    """PDF strings escape backslash and both parentheses."""
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")


def to_latin1(text: str) -> str:
    """The standard fonts are Latin-1. Fold what this guide actually uses."""
    for bad, good in (
        ("—", "-"), ("–", "-"), ("’", "'"), ("‘", "'"),
        ("“", '"'), ("”", '"'), ("…", "..."), ("·", "-"),
    ):
        text = text.replace(bad, good)
    return text.encode("latin-1", "replace").decode("latin-1")


def wrap(text: str, width: int = WRAP) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if len(trial) <= width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines or [""]


class Doc:
    """Lays text out down the page, starting a new one when it runs out."""

    def __init__(self) -> None:
        self.pages: list[list[str]] = []
        self.ops: list[str] = []
        self.y = PAGE_H - MARGIN_TOP

    def _break(self) -> None:
        self.pages.append(self.ops)
        self.ops = []
        self.y = PAGE_H - MARGIN_TOP

    def room(self, needed: float) -> None:
        if self.y - needed < MARGIN_BOTTOM:
            self._break()

    def text(self, body: str, size: float, font: str, colour, lead: float,
             gap_before: float = 0.0, indent: float = 0.0) -> None:
        if gap_before:
            self.y -= gap_before
        for line in wrap(to_latin1(body), int(WRAP * (10.0 / size)) if size < 10 else WRAP):
            self.room(lead)
            r, g, b = colour
            self.ops.append(
                f"BT /{font} {size} Tf {r:.3f} {g:.3f} {b:.3f} rg "
                f"1 0 0 1 {MARGIN_X + indent:.2f} {self.y:.2f} Tm "
                f"({esc(line)}) Tj ET"
            )
            self.y -= lead

    def h1(self, s: str) -> None:
        self.room(40)
        self.text(s, 20, "F2", GREEN, 26, gap_before=10)

    def h2(self, s: str) -> None:
        self.room(46)
        self.text(s, 13, "F2", INK, 19, gap_before=16)

    def p(self, s: str) -> None:
        self.text(s, BODY_SIZE, "F1", INK, BODY_LEAD, gap_before=4)

    def note(self, s: str) -> None:
        self.text(s, 9, "F1", MUTED, 13, gap_before=4)

    def bullet(self, s: str) -> None:
        self.text("- " + s, BODY_SIZE, "F1", INK, BODY_LEAD, indent=10)

    def rule(self) -> None:
        self.room(12)
        self.y -= 6
        r, g, b = 0.902, 0.922, 0.945
        self.ops.append(
            f"{r:.3f} {g:.3f} {b:.3f} RG 0.8 w {MARGIN_X} {self.y:.2f} m "
            f"{PAGE_W - MARGIN_X} {self.y:.2f} l S"
        )
        self.y -= 10

    def finish(self) -> list[list[str]]:
        self.pages.append(self.ops)
        return self.pages


def build(doc: Doc) -> None:
    doc.h1("Green Spark Solutions")
    doc.text("Website and console: a guide for the people who run it",
             12, "F1", MUTED, 17)
    doc.rule()
    doc.p("There are two halves to this system. The website is what the public "
          "sees. The console is where Green Spark change it: no file is edited "
          "and nothing is deployed, so anything in here is safe to do.")

    doc.h2("1. Signing in")
    doc.p("The console is at:")
    doc.text("https://greensparksolutions.com/office/sign-in/", 11, "F2", GREEN, 16)
    doc.p("Your account is your own; do not share it. The console signs you out "
          "after two hours without use, because content is often edited on a "
          "shared machine. After eight failed attempts it stops answering for "
          "fifteen minutes.")
    doc.p("To change your password: your name, top right, then Change password.")

    doc.h2("2. What your role lets you do")
    doc.bullet("Read only - see everything, change nothing. New accounts start here.")
    doc.bullet("Editor - change wording and add records, but not publish them.")
    doc.bullet("Publisher - everything an editor can do, plus publish, unpublish, "
               "delete, and approve impact figures.")
    doc.bullet("Administrator - all of it, plus staff accounts and site settings.")
    doc.note("A new account has no role until someone gives it one. That is "
             "deliberate: creating an account never hands out the ability to "
             "change the website by accident.")

    doc.h2("3. Finding your way around")
    doc.p("The menu down the left has four parts.")
    doc.bullet("Web - the pages of the website. Start here. Pick a page and you "
               "see everything on it.")
    doc.bullet("Content - the site map: every page, and every band on every page.")
    doc.bullet("Messages - enquiries sent through the contact form.")
    doc.bullet("Settings - the company details, the notice bar, staff accounts "
               "and the activity log.")

    doc.h2("4. Changing the words on a page")
    doc.p("Web, then the page. Each box on that screen is one part of the page: "
          "the hero, the cards, the figures. Open one, change the wording, save. "
          "The website changes immediately - there is nothing to publish and no "
          "wait.")
    doc.p("Longer descriptions have a small toolbar: bold, italic, a link, and "
          "the two kinds of list. Those are the only things the website will "
          "accept. Anything else is refused when you save, by name, so you are "
          "told what went wrong rather than losing the work.")

    doc.h2("5. Taking a band off a page, and putting it back")
    doc.p("Every page is made of bands - the hero, a row of figures, a map. On "
          "the page's screen you can see which are showing and which are hidden. "
          "Hiding one takes it off the website at once.")
    doc.note("Nothing is deleted when you hide a band. The words stay exactly "
             "as they were and come back untouched when you show it again.")

    doc.h2("6. Pages that are live, unlisted, or off")
    doc.bullet("Live - on the website, linked from the menu, found by search engines.")
    doc.bullet("Unlisted - the page works if you know its address, but nothing "
               "links to it and search engines are told to ignore it. Use this "
               "while a page is being written.")
    doc.bullet("Off - the address answers 'not found'. The page is kept, not lost.")

    doc.h2("7. Impact figures need approving")
    doc.p("Numbers like 'stoves installed' or 'people benefiting' do not appear "
          "on the website until somebody ticks 'approved for the site'. Each one "
          "also carries the date it was true.")
    doc.p("This is on purpose. A figure on that page is a claim about Green "
          "Spark's impact, and it takes a publisher to make it, not an editor. "
          "If a number is not yet measured, leave it unapproved and the website "
          "says so instead of showing a zero.")

    doc.h2("8. Photographs and videos")
    doc.p("Photographs are uploaded in the console and stored on the server, not "
          "in the website's code, so they survive every update. Give each one a "
          "description: it is read aloud to people using a screen reader, and it "
          "is what shows if the picture fails to load.")
    doc.p("The home page's background video can be replaced in the same way. "
          "Until one is uploaded the site uses the video it shipped with.")
    doc.note("The video does not start by itself for visitors whose computer "
             "asks for reduced motion, who have data saving switched on, or who "
             "are on a slow connection. They see the still picture and a play "
             "button. That is intended.")

    doc.h2("9. Enquiries")
    doc.p("Everything sent through the contact form is saved here first and "
          "emailed second, so nothing is lost if email is down. Mark one handled "
          "once it has been answered; the overview counts the ones that are not.")
    doc.note("An enquiry is somebody's own words: it can be read and marked "
             "handled, never edited.")

    doc.h2("10. Settings")
    doc.bullet("Site settings - the site's name and the picture used when a page "
               "is shared on social media.")
    doc.bullet("Contact details - the phone number, email and opening hours in "
               "the top bar and the footer.")
    doc.bullet("Notice bar - the strip across the top of every page. Use it for "
               "a consultation that is open, and take it down afterwards.")
    doc.bullet("Staff accounts - who can sign in, and what they may do.")
    doc.bullet("Activity - who changed what, and when.")

    doc.h2("11. Things worth not doing")
    doc.bullet("Do not publish a consultation notice or an event that has not "
               "happened. These are Gold Standard compliance records and are read "
               "as fact.")
    doc.bullet("Do not approve an impact figure nobody has checked.")
    doc.bullet("Do not delete a page to hide it - set it to off, so it can come "
               "back.")
    doc.bullet("Do not share an account. The activity log is only useful while "
               "each name is one person.")

    doc.h2("12. If something looks wrong")
    doc.p("Every change is recorded under Settings, Activity: who did it, when, "
          "and what the value was before. Almost nothing here is irreversible - "
          "hidden bands, unpublished pages and unapproved figures can all be put "
          "back as they were.")
    doc.p("If a page looks broken rather than merely wrong, that is one for the "
          "developers, not for the console.")


def pdf(pages: list[list[str]]) -> bytes:
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                       b"/Encoding /WinAnsiEncoding >>")
    font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
                    b"/Encoding /WinAnsiEncoding >>")
    resources = add(
        f"<< /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >>".encode()
    )

    # Three objects exist already; each page adds two, then the tree itself.
    pages_id = len(objects) + 2 * len(pages) + 1
    page_ids: list[int] = []
    for number, ops in enumerate(pages, start=1):
        footer = (
            f"BT /F1 8 Tf 0.294 0.333 0.388 rg "
            f"1 0 0 1 {PAGE_W / 2 - 10:.2f} {MARGIN_BOTTOM - 24:.2f} Tm "
            f"({number}) Tj ET"
        )
        stream = zlib.compress(("\n".join(ops + [footer])).encode("latin-1", "replace"))
        content = add(
            b"<< /Length " + str(len(stream)).encode() + b" /Filter /FlateDecode >>\n"
            b"stream\n" + stream + b"\nendstream"
        )
        page_ids.append(add(
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 {PAGE_W:.2f} {PAGE_H:.2f}] "
            f"/Resources {resources} 0 R /Contents {content} 0 R >>".encode()
        ))

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    tree = add(f"<< /Type /Pages /Count {len(page_ids)} /Kids [{kids}] >>".encode())
    assert tree == pages_id, f"page tree id drifted: {tree} != {pages_id}"
    catalog = add(f"<< /Type /Catalog /Pages {tree} 0 R >>".encode())
    info = add(b"<< /Title (Green Spark Solutions - website and console guide) "
               b"/Author (Green Spark Solutions Australia) >>")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"

    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R "
            f"/Info {info} 0 R >>\nstartxref\n{start}\n%%EOF\n").encode()
    return bytes(out)


def main() -> int:
    doc = Doc()
    build(doc)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(pdf(doc.finish()))
    print(f"{OUT.relative_to(BASE)}: {OUT.stat().st_size / 1024:.0f} KB, "
          f"{len(doc.pages)} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
