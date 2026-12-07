"""Console views, grouped by what they are for."""

from .auth import (
    ConsoleLoginView,
    ConsoleLogoutView,
    ConsolePasswordChangeView,
    ConsolePasswordResetCompleteView,
    ConsolePasswordResetConfirmView,
    ConsolePasswordResetDoneView,
    ConsolePasswordResetView,
    ProfileView,
    StaffPasswordView,
    StaffPhotoView,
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
from .maps import MapView
from .offline import OfficeWorkerView
from .page_text import PageTextEditView, PageTextView
from .regions import RegionsView
from .trash import TrashEmptyView, TrashRestoreView, TrashView
from .files import (
    ModuleExportView, ModuleFileView, ModuleNoteView, ModuleRestoreView,
    ModulePhotoView,
    ModuleRowFileView,
)

__all__ = [
    "MapView",
    "OfficeWorkerView",
    "PageDetailView",
    "RegionsView",
    "ConsoleLoginView",
    "ConsoleLogoutView",
    "ConsolePasswordChangeView",
    "ConsolePasswordResetCompleteView",
    "ConsolePasswordResetConfirmView",
    "ConsolePasswordResetDoneView",
    "ConsolePasswordResetView",
    "DashboardView",
    "TrashEmptyView",
    "TrashRestoreView",
    "TrashView",
    "ModuleDataView",
    "ModuleExportView",
    "ModuleFileView",
    "ModuleNoteView",
    "ModuleRestoreView",
    "ModulePhotoView",
    "ModuleRowFileView",
    "ModuleDeleteView",
    "ModuleDetailView",
    "ModuleEditView",
    "ModuleListView",
    "ModulePublishView",
    "ModuleReorderView",
    "ProfileView",
    "StaffPasswordView",
    "StaffPhotoView",
]
