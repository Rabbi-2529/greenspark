"""
Deployment checks for the two directories uploads land in.

A read-only or unwritable MEDIA_ROOT does not announce itself: the site
serves every page, and then the first person to attach a photograph gets a
500 with ``[Errno 30] Read-only file system`` in the log and nothing on the
screen that says what is wrong. That happened. These run with
``manage.py check --deploy``, which release.sh does, so the deploy fails
instead of the upload.

They write a file and delete it again, because a directory can exist, be
owned by the right user, and still refuse to be written to.
"""

from django.conf import settings
from django.core.checks import Error, register

ERRNO = {
    30: "the filesystem is mounted read-only",
    13: "the service's user is not allowed to write there",
    28: "the disk is full",
}


def writable(path, label: str, hint_id: str) -> list[Error]:
    probe = path / ".gssl-write-test"
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe.write_bytes(b"")
    except OSError as problem:
        why = ERRNO.get(problem.errno, problem.strerror or "it cannot be written to")
        return [
            Error(
                f"{label} ({path}) cannot be written to: {why}.",
                hint=(
                    "Uploads go here. Check `findmnt` and `df` for that path, "
                    "that the directory belongs to the user the service runs "
                    "as, and that the filesystem is mounted read-write."
                ),
                id=hint_id,
            )
        ]
    else:
        probe.unlink(missing_ok=True)
    return []


@register("gssl", deploy=True)
def uploads_are_writable(app_configs, **kwargs) -> list[Error]:
    return [
        *writable(settings.MEDIA_ROOT, "MEDIA_ROOT", "gssl.E001"),
        *writable(settings.PRIVATE_ROOT, "PRIVATE_ROOT", "gssl.E002"),
    ]
