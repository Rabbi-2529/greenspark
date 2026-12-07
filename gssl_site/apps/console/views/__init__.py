"""Console views, grouped by what they are for."""

from .auth import (
    ConsoleLoginView,
    ConsoleLogoutView,
    ConsolePasswordChangeView,
    StaffPasswordView,
)
from .page import PageDetailView
from .crud import (
    ModuleDataView,
    ModuleDeleteView,
    ModuleDetailView,
    ModuleEditView,
    ModuleListView,
    ModulePublishView,
    ModuleReorderView,
)
from .dashboard import DashboardView
from .page_text import PageTextEditView, PageTextView
from .regions import RegionsView
from .trash import TrashEmptyView, TrashRestoreView, TrashView
from .files import (
    ModuleExportView, ModuleFileView, ModuleNoteView, ModuleRestoreView,
    ModuleRowFileView,
)

__all__ = [
    "PageDetailView",
    "RegionsView",
    "ConsoleLoginView",
    "ConsoleLogoutView",
    "ConsolePasswordChangeView",
    "DashboardView",
    "TrashEmptyView",
    "TrashRestoreView",
    "TrashView",
    "ModuleDataView",
    "ModuleExportView",
    "ModuleFileView",
    "ModuleNoteView",
    "ModuleRestoreView",
    "ModuleRowFileView",
    "ModuleDeleteView",
    "ModuleDetailView",
    "ModuleEditView",
    "ModuleListView",
    "ModulePublishView",
    "ModuleReorderView",
    "StaffPasswordView",
]
