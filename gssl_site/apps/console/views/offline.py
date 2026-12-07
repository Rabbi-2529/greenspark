"""
The offline worker: what lets a field officer open a new client, survey or
sale form with no signal, fill it in and save it as a draft on the phone
(drafts.js), to send when the signal is back.
"""

from __future__ import annotations

import json

from django.conf import settings
from django.shortcuts import render
from django.urls import reverse
from django.views import View

from ..registry import registry


class OfficeWorkerView(View):
    """
    The service worker's script. It is served from /office/ rather than
    /static/ because a worker only looks after pages under its own folder.
    It holds nothing private: the addresses of the forms it keeps a copy of.
    """

    def get(self, request):
        pages = [module.create_url() for module in registry.all() if module.drafts]
        names = {
            "pages": pages,
            "sign_in": reverse("console:login"),
            "sign_out": reverse("console:logout"),
            "static": settings.STATIC_URL,
        }
        response = render(
            request, "console/office-worker.js",
            {name: json.dumps(value) for name, value in names.items()},
            content_type="text/javascript",
        )
        # Checked for a new version every time the console is opened.
        response["Cache-Control"] = "no-cache"
        return response
