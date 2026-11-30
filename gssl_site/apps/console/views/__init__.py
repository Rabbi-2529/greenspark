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
from .trash import TrashEmptyView, TrashRestoreView, TrashView
from .files import (
    ModuleExportView, ModuleFileView, ModuleNoteView, ModuleRestoreView,
)

__all__ = [
    "PageDetailView",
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
    "ModuleDeleteView",
    "ModuleDetailView",
    "ModuleEditView",
    "ModuleListView",
    "ModulePublishView",
    "ModuleReorderView",
    "StaffPasswordView",
]
