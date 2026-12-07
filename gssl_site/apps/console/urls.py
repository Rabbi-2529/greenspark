"""
Console URLs.

Six generic routes cover every registered module, so adding a content model in
a later phase adds no URL. ``<slug>`` is matched against the registry and a
slug that is not registered answers 404.
"""

from django.urls import path

from . import views

app_name = "console"

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),

    # Signing in and out.
    path("sign-in/", views.ConsoleLoginView.as_view(), name="login"),
    path("sign-out/", views.ConsoleLogoutView.as_view(), name="logout"),
    # What lets a new client, survey or sale be saved as a draft offline.
    path("office-worker.js", views.OfficeWorkerView.as_view(), name="worker"),
    path("password/", views.ConsolePasswordChangeView.as_view(), name="password_change"),
    path("staff/<int:pk>/password/", views.StaffPasswordView.as_view(), name="staff_password"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("staff/<int:pk>/photo.jpg", views.StaffPhotoView.as_view(), name="staff_photo"),
    # A forgotten password: an emailed link, then a new password.
    path("password/forgot/", views.ConsolePasswordResetView.as_view(), name="password_reset"),
    path("password/forgot/sent/", views.ConsolePasswordResetDoneView.as_view(),
         name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", views.ConsolePasswordResetConfirmView.as_view(),
         name="password_reset_confirm"),
    path("password/reset/done/", views.ConsolePasswordResetCompleteView.as_view(),
         name="password_reset_complete"),

    # One page of the website and everything on it. Above the module
    # routes on purpose: "web" would otherwise be read as a module slug.
    path("web/<slug:name>/", views.PageDetailView.as_view(), name="page"),

    # What has been deleted, and the way back. Above the module routes for
    # the same reason.
    path("trash/", views.TrashView.as_view(), name="trash"),
    path("trash/<int:revision>/restore/", views.TrashRestoreView.as_view(),
         name="trash_restore"),
    path("trash/empty/", views.TrashEmptyView.as_view(), name="trash_empty"),

    # Every place the programme works, on one page: divisions, districts,
    # upazilas and regions together. The address is the regions list's own,
    # so every link to that list arrives here.
    path("regions/", views.RegionsView.as_view(), {"slug": "regions"}, name="regions"),
    # The website's words: a list of pages, then one form per page.
    path("page-text/", views.PageTextView.as_view(), {"slug": "page-text"}, name="page_text"),
    path("page-text/page/<slug:scope>/", views.PageTextEditView.as_view(), {"slug": "page-text"},
         name="page_text_edit"),

    # A map of the clients, the surveys or the sales, as the old panel had.
    path("map/<slug:slug>/", views.MapView.as_view(), name="map"),

    # Every module, through the same six views.
    path("<slug:slug>/", views.ModuleListView.as_view(), name="list"),
    path("<slug:slug>/data/", views.ModuleDataView.as_view(), name="data"),
    path("<slug:slug>/export.csv", views.ModuleExportView.as_view(), name="export"),
    path("<slug:slug>/new/", views.ModuleEditView.as_view(), name="create"),
    path("<slug:slug>/reorder/", views.ModuleReorderView.as_view(), name="reorder"),
    path("<slug:slug>/<int:pk>/", views.ModuleDetailView.as_view(), name="detail"),
    path("<slug:slug>/<int:pk>/edit/", views.ModuleEditView.as_view(), name="edit"),
    path("<slug:slug>/<int:pk>/delete/", views.ModuleDeleteView.as_view(), name="delete"),
    path("<slug:slug>/<int:pk>/publish/", views.ModulePublishView.as_view(), name="publish"),
    path("<slug:slug>/<int:pk>/file/<slug:field>/", views.ModuleFileView.as_view(), name="file"),
    path("<slug:slug>/<int:pk>/rows/<int:row>/file/", views.ModuleRowFileView.as_view(),
         name="row_file"),
    path("<slug:slug>/<int:pk>/photo/<slug:field>.jpg", views.ModulePhotoView.as_view(),
         name="photo"),
    path("<slug:slug>/<int:pk>/rows/<int:row>/photo.jpg", views.ModulePhotoView.as_view(),
         name="row_photo"),
    path("<slug:slug>/<int:pk>/note/", views.ModuleNoteView.as_view(), name="note"),
    path("<slug:slug>/<int:pk>/restore/<int:revision>/",
         views.ModuleRestoreView.as_view(), name="restore"),
]
