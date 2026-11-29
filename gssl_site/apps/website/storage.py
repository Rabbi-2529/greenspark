"""
Where a visitor's attachment is kept.

Two kinds of upload end up on this server and they must not share a
directory. A photograph Green Spark add to the gallery is published: it goes
in ``MEDIA_ROOT``, which nginx serves at /media/. A file a visitor attaches to
a grievance is the opposite — it may be a photograph of somebody, or a
document about a complaint — and a Gold Standard grievance channel that
published its attachments at a guessable address would be worse than no
channel at all.

So attachments are written to ``PRIVATE_ROOT``, which nginx has no location
for, and handed out one at a time by a console view that requires a signed-in
member of staff and writes a line in the activity log.
"""

import os

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateStorage(FileSystemStorage):
    """
    FileSystemStorage rooted at PRIVATE_ROOT, with no URL at all.

    ``base_url`` stays None so ``.url()`` raises rather than quietly producing
    an address that 404s in development and leaks in production. The location
    is read from settings every time rather than captured when this module is
    imported, so a test can point it at a temporary directory.
    """

    def __init__(self):
        super().__init__(base_url=None)

    @property
    def base_location(self):
        return settings.PRIVATE_ROOT

    @property
    def location(self):
        return os.path.abspath(settings.PRIVATE_ROOT)

    def url(self, name):
        """
        There is no address for one of these.

        FileSystemStorage falls back to MEDIA_URL when base_url is None, which
        would hand out exactly the public address this class exists to avoid,
        so the fallback is refused rather than relied on.
        """
        raise ValueError(
            "A private file has no public address. Link to the console's file "
            "view instead (console:file)."
        )

    def __eq__(self, other):
        return isinstance(other, PrivateStorage)

    def __hash__(self):
        return hash(PrivateStorage)


private_storage = PrivateStorage()
