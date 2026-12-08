"""
Signing in and out of the console, and passwords.

The sign-in form is rate-limited the same way the public enquiry form is: a
hashed counter in the cache, so a flood of guesses stops being answered without
ever storing a visitor's address. Failures are logged with the address that was
tried, which is what makes a password-spraying attempt visible afterwards.
"""

from __future__ import annotations

import hashlib
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.views import (
    LoginView, LogoutView, PasswordChangeView, PasswordResetCompleteView,
    PasswordResetConfirmView, PasswordResetDoneView, PasswordResetView,
)
from django.core.cache import cache
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.shortcuts import redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import FormView

from .. import audit, roles
from ..forms import (
    ConsoleAuthenticationForm, ConsolePasswordChangeForm, ConsolePasswordResetForm,
    ConsoleSetPasswordForm, PrivateFileInput, ProfileForm, StaffProfileForm,
)
from ..mixins import REMEMBER_KEY, SEEN_KEY, ConsoleAccessMixin
from ..models import AuditEntry, StaffProfile
from ..registry import registry

User = get_user_model()


def _attempt_key(request, username: str) -> str:
    """A hashed key per visitor and address. The raw address is never stored."""
    ip = request.META.get("REMOTE_ADDR", "")
    if settings.BEHIND_PROXY:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            ip = forwarded.split(",")[-1].strip()
    seed = f"{ip}:{username.strip().lower()}".encode()
    return "console-login:" + hashlib.sha256(seed).hexdigest()[:32]


def _locked_out(request, username: str) -> bool:
    key = _attempt_key(request, username)
    return (cache.get(key) or 0) >= settings.CONSOLE_LOGIN_MAX_ATTEMPTS


def _count_failure(request, username: str) -> None:
    key = _attempt_key(request, username)
    window = settings.CONSOLE_LOGIN_LOCKOUT_SECONDS
    if cache.add(key, 1, timeout=window):
        return
    try:
        cache.incr(key)
    except ValueError:  # expired between add() and incr()
        cache.add(key, 1, timeout=window)


def _clear_failures(request, username: str) -> None:
    cache.delete(_attempt_key(request, username))


class ConsoleLoginView(LoginView):
    template_name = "console/login.html"
    authentication_form = ConsoleAuthenticationForm
    redirect_authenticated_user = False

    def dispatch(self, request, *args, **kwargs):
        if roles.may_sign_in(request.user):
            return redirect(self.get_success_url())
        return super().dispatch(request, *args, **kwargs)

    def get_default_redirect_url(self):
        return reverse("console:dashboard")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["timed_out"] = self.request.GET.get("timeout") == "1"
        context["locked_out"] = getattr(self, "locked_out", False)
        return context

    def post(self, request, *args, **kwargs):
        username = request.POST.get("username", "")
        if _locked_out(request, username):
            self.locked_out = True
            form = self.get_form()
            context = self.get_context_data(form=form)
            return self.render_to_response(context, status=429)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        _clear_failures(self.request, form.cleaned_data.get("username", ""))
        # Start the idle clock the moment the session begins.
        self.request.session[SEEN_KEY] = int(time.time())
        # Remembered: a cookie that outlives the browser, renewed by every
        # visit (the idle clock above rewrites the session at most once a
        # minute). Not remembered: gone when the browser closes.
        if form.cleaned_data.get("remember"):
            self.request.session[REMEMBER_KEY] = True
            self.request.session.set_expiry(settings.CONSOLE_REMEMBER_SECONDS)
        else:
            self.request.session.set_expiry(0)
        audit.record(self.request, AuditEntry.LOGIN)
        return response

    def form_invalid(self, form):
        username = form.data.get("username", "")
        _count_failure(self.request, username)
        audit.record(
            self.request,
            AuditEntry.LOGIN_FAILED,
            note=f"tried {username[:60]}" if username else "no address given",
        )
        return super().form_invalid(form)


class ConsoleLogoutView(LogoutView):
    next_page = reverse_lazy("console:login")

    def post(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            audit.record(request, AuditEntry.LOGOUT)
        return super().post(request, *args, **kwargs)


class ConsolePasswordChangeView(ConsoleAccessMixin, PasswordChangeView):
    """Changing your own password."""

    template_name = "console/password_change.html"
    form_class = ConsolePasswordChangeForm
    success_url = reverse_lazy("console:dashboard")

    def breadcrumbs(self):
        return [("Your password", "")]

    def form_valid(self, form):
        response = super().form_valid(form)
        audit.record(self.request, AuditEntry.PASSWORD, note="own password")
        messages.success(self.request, "Your password has been changed.")
        return response


class StaffPasswordView(ConsoleAccessMixin, FormView):
    """An administrator setting someone else's password."""

    template_name = "console/password_set.html"
    form_class = ConsoleSetPasswordForm
    required_rank = roles.ADMINISTRATOR

    def dispatch(self, request, *args, **kwargs):
        self.target = None
        return super().dispatch(request, *args, **kwargs)

    def check_access(self, request):
        refused = super().check_access(request)
        if refused is None and self.get_target().is_superuser:
            # Nobody sets a super admin's password for them, another super
            # admin included: they change it themselves, from their profile
            # or by the emailed link.
            return self.refuse(request, needed="the super admin themselves")
        return refused

    def get_target(self):
        if self.target is None:
            try:
                self.target = User.objects.get(pk=self.kwargs["pk"])
            except User.DoesNotExist as exc:
                raise Http404("No such account") from exc
        return self.target

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.get_target()
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["target"] = self.get_target()
        context["module"] = registry.get("staff")
        return context

    def breadcrumbs(self):
        staff = registry.get("staff")
        crumbs = []
        if staff:
            crumbs.append((staff.label_plural, staff.url()))
        crumbs.append((f"Password for {self.get_target().get_username()}", ""))
        return crumbs

    def get_success_url(self):
        staff = registry.get("staff")
        return staff.url() if staff else reverse("console:dashboard")

    def form_valid(self, form):
        form.save()
        audit.record(
            self.request, AuditEntry.PASSWORD, obj=self.get_target(), module="staff",
            note="set by an administrator",
        )
        messages.success(
            self.request,
            f"A new password is set for {self.get_target().get_username()}.",
        )
        return super().form_valid(form)


# --- A forgotten password ------------------------------------------------------
#
# The old panel emailed a one-time code. This emails a link instead, which is
# Django's own reset: the link carries a token that works once, for
# PASSWORD_RESET_TIMEOUT, and stops working as soon as the password changes.
# With no mail server set up (DJANGO_EMAIL_HOST) the page says to ask an
# administrator instead of promising an email that would never come.

class ConsolePasswordResetView(PasswordResetView):
    template_name = "console/password_reset.html"
    form_class = ConsolePasswordResetForm
    email_template_name = "console/emails/password_reset.txt"
    subject_template_name = "console/emails/password_reset_subject.txt"
    success_url = reverse_lazy("console:password_reset_done")

    @property
    def extra_email_context(self):
        return {"hours": max(1, settings.PASSWORD_RESET_TIMEOUT // 3600)}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["can_email"] = settings.ENQUIRY_EMAIL_ENABLED
        context["locked_out"] = getattr(self, "locked_out", False)
        return context

    def post(self, request, *args, **kwargs):
        if not settings.ENQUIRY_EMAIL_ENABLED:
            return self.get(request, *args, **kwargs)
        # The same counter as signing in: a flood of addresses stops being
        # answered, so the form cannot be used to send mail to anyone at will.
        email = "reset:" + request.POST.get("email", "")
        if _locked_out(request, email):
            self.locked_out = True
            return self.render_to_response(self.get_context_data(form=self.get_form()), status=429)
        _count_failure(request, email)
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        audit.record(self.request, AuditEntry.PASSWORD, note="reset link asked for")
        return super().form_valid(form)


class ConsolePasswordResetDoneView(PasswordResetDoneView):
    template_name = "console/password_reset_done.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["hours"] = max(1, settings.PASSWORD_RESET_TIMEOUT // 3600)
        return context


class ConsolePasswordResetConfirmView(PasswordResetConfirmView):
    template_name = "console/password_reset_confirm.html"
    form_class = ConsoleSetPasswordForm
    success_url = reverse_lazy("console:password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        audit.record(
            self.request, AuditEntry.PASSWORD, obj=form.user, module="staff",
            note="reset by email link",
        )
        return response


class ConsolePasswordResetCompleteView(PasswordResetCompleteView):
    template_name = "console/password_reset_complete.html"


# --- Your profile ------------------------------------------------------------

class ProfileView(ConsoleAccessMixin, View):
    """
    Your own account, as the old panel's profile page had it: name, email,
    phone and photograph, with your username and role shown, and the way to
    change your password.
    """

    template_name = "console/profile.html"

    def breadcrumbs(self):
        return [("Your profile", "")]

    def forms(self, data=None, files=None):
        user = self.request.user
        profile = StaffProfile.of(user)
        account = ProfileForm(data, instance=user, prefix="account")
        extra = StaffProfileForm(data, files, instance=profile, prefix="profile")
        widget = extra.fields["photo"].widget
        if isinstance(widget, PrivateFileInput) and profile.photo:
            widget.view_url = widget.preview_url = reverse("console:staff_photo", args=[user.pk])
        return account, extra

    def show(self, account, extra, status=200):
        context = self.console_base_context(
            account=account, extra=extra, role=roles.label_of(self.request.user),
        )
        return render(self.request, self.template_name, context, status=status)

    def get(self, request, *args, **kwargs):
        return self.show(*self.forms())

    def post(self, request, *args, **kwargs):
        account, extra = self.forms(request.POST, request.FILES)
        if not (account.is_valid() and extra.is_valid()):
            return self.show(account, extra, status=400)
        account.save()
        extra.save()
        audit.record(
            request, AuditEntry.UPDATE, obj=request.user, module="staff",
            changes=audit.changes_from_form(account), note="own profile",
        )
        messages.success(request, "Your profile is saved.")
        return redirect("console:profile")


class StaffPhotoView(ConsoleAccessMixin, View):
    """A staff account's photograph, small, for anyone signed in to the console."""

    def get(self, request, *args, **kwargs):
        from .files import small_copy

        profile = StaffProfile.objects.filter(user_id=kwargs["pk"]).first()
        if profile is None or not profile.photo:
            raise Http404("No photograph.")
        data = small_copy(profile.photo)
        if data is None:
            raise Http404("The photograph could not be read.")
        response = HttpResponse(data, content_type="image/jpeg")
        response["Cache-Control"] = "private, max-age=600"
        return response
