"""
A map of one kind of record -- clients, surveys or sales -- every one with a
location as a pin, the way the old panel's map views showed them. See
apps/console/maps.py for what goes on a pin.
"""

from __future__ import annotations

from django.http import Http404
from django.views.generic import TemplateView

from ..maps import layer
from .crud import ModuleMixin


class MapView(ModuleMixin, TemplateView):
    template_name = "console/map.html"
    action = "view"

    def check_access(self, request):
        refused = super().check_access(request)
        if refused is None and not self.module.extra.get("map"):
            raise Http404("This list has no map.")
        return refused

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        drawn = layer(self.module)
        context.update(
            map_label=self.module.extra["map"]["label"],
            layers=[drawn],
            pinned=len(drawn["points"]),
            total=self.module.model._default_manager.count(),
        )
        return context

    def breadcrumbs(self):
        home = self.module.home
        return [(home.label_plural, home.url()), ("Map view", "")]
