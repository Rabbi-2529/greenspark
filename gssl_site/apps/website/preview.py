"""
A link to a record that is not on the website yet.

An editor writing an article cannot see it until it is published, and
publishing it to check is publishing it. So the console can mint a link to
one unpublished record on its real page, to send to whoever has to say yes.

What the link is, exactly: the model and the primary key, signed with the
project's secret key. It is not a session and it is not a login. It shows one
record -- the one it names, looked up by the same slug the address carries,
so a link to one article cannot be edited into a link to another -- and it
expires. Pages served this way carry noindex and no-store, because a draft
has no business in a search index or in a shared cache.

There is no way to write anything with one, and no page served this way shows
anything a published page would not.
"""

from __future__ import annotations

from django.core import signing

# Separate from every other signed value in the project, so a token from
# somewhere else cannot be read as a preview and a preview cannot be read as
# anything else.
SALT = "website.preview"

# A day. Long enough to send to somebody and have them look at it after
# lunch or in the morning; short enough that a link forwarded on and
# forgotten about stops working.
MAX_AGE = 60 * 60 * 24

PARAM = "preview"


def token_for(obj) -> str:
    """The signed token naming one record."""
    return signing.dumps(
        [obj._meta.label_lower, obj.pk], salt=SALT, compress=True,
    )


def url_for(obj) -> str:
    """That record's own page, with the token on it."""
    return f"{obj.get_absolute_url()}?{PARAM}={token_for(obj)}"


def named(request) -> tuple[str, int] | None:
    """
    What this request's preview token names, or None.

    None covers all the ways there is nothing to show: no token, a token
    somebody has edited, a token for another salt, and a token that has run
    out of time. The caller does not need to tell those apart -- every one of
    them means "serve the page as the public sees it".
    """
    token = request.GET.get(PARAM)
    if not token:
        return None
    try:
        label, pk = signing.loads(token, salt=SALT, max_age=MAX_AGE)
    except (signing.BadSignature, signing.SignatureExpired, ValueError, TypeError):
        return None
    return str(label), pk


def draft(request, model, **lookup):
    """
    The unpublished record a valid token in this request names, or None.

    The lookup is the one the URL already did -- the slug -- so the token has
    to name the record whose address is being asked for. Published state is
    the one thing it does not filter on, which is the whole point of it.
    """
    wanted = named(request)
    if wanted is None:
        return None
    label, pk = wanted
    if label != model._meta.label_lower:
        return None
    return model.objects.filter(pk=pk, **lookup).first()


def seal(response):
    """Keep a draft out of search engines and out of shared caches."""
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    return response
