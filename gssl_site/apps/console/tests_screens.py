"""
Every console screen opens, for every module.

The registry tests check that a module *could* build its URLs and that it does
not expose every field on its model. Nothing checked that the page it produces
actually renders -- which matters more with every module added, and Phase 5
added thirteen of them, including six page singletons whose forms are grouped
into fieldsets and one list whose columns are model properties rather than
fields.

So: sign in as an administrator, open every list, every create form and the
edit form of a real row, and insist on 200 with no exception. A column that
cannot be read, a fieldset naming a field that is not on the form, a list
ordering by a lookup that does not exist -- all of those are a 500 here and a
green test suite otherwise.
"""

import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from . import roles
from .registry import registry

User = get_user_model()
CONSOLE = "/" + settings.CONSOLE_URL


class EveryScreenTests(TestCase):
    """An administrator can open every screen the console offers."""

    @classmethod
    def setUpTestData(cls):
        cls.password = "Pw-console-7781"
        cls.admin = User.objects.create_superuser(
            username="screens", email="screens@example.test", password=cls.password,
        )

    def setUp(self):
        self.client.force_login(self.admin)

    def test_the_dashboard_opens(self):
        self.assertEqual(
            self.client.get(reverse("console:dashboard")).status_code, 200,
        )

    def test_every_list_opens(self):
        for module in registry.all():
            with self.subTest(module=module.slug):
                response = self.client.get(module.url())
                # A singleton's "list" is its form, which redirects to the row.
                self.assertIn(response.status_code, (200, 302), module.slug)
                if response.status_code == 302:
                    self.assertEqual(
                        self.client.get(response["Location"]).status_code, 200,
                    )

    def test_every_create_form_opens(self):
        for module in registry.all():
            if module.readonly or not module.can_create:
                continue
            with self.subTest(module=module.slug):
                self.assertEqual(
                    self.client.get(module.create_url()).status_code, 200, module.slug,
                )

    def test_every_edit_form_opens_on_a_real_row(self):
        for module in registry.all():
            row = module.model.objects.first()
            if row is None:
                # Nothing shipped in this table; the create form above covers it.
                continue
            with self.subTest(module=module.slug):
                self.assertEqual(
                    self.client.get(module.edit_url(row.pk)).status_code, 200, module.slug,
                )

    def test_every_list_can_be_searched_sorted_and_filtered(self):
        for module in registry.all():
            with self.subTest(module=module.slug):
                url = module.url()
                if module.search_fields:
                    self.assertIn(
                        self.client.get(url, {"q": "green"}).status_code, (200, 302),
                    )
                for column in module.columns:
                    if not column.sortable:
                        continue
                    self.assertIn(
                        self.client.get(
                            url, {"sort": column.sort_key, "dir": "desc"}
                        ).status_code,
                        (200, 302),
                        f"{module.slug} sorted by {column.name}",
                    )
                for filt in module.filters:
                    for value, _label in filt.options():
                        self.assertIn(
                            self.client.get(url, {filt.name: value}).status_code,
                            (200, 302),
                            f"{module.slug} filtered by {filt.name}={value}",
                        )

    def test_every_column_can_be_read_off_a_real_row(self):
        for module in registry.all():
            row = module.model.objects.first()
            if row is None:
                continue
            with self.subTest(module=module.slug):
                cells = module.row(row)
                self.assertEqual(len(cells), len(module.columns), module.slug)
                for cell in cells:
                    self.assertIsInstance(cell.text, str)


class EditorRankTests(TestCase):
    """An editor sees what an editor should see, and no more."""

    @classmethod
    def setUpTestData(cls):
        from django.contrib.auth.models import Group

        cls.password = "Pw-console-7781"
        cls.editor = User.objects.create_user(
            username="ed", email="ed@example.test", password=cls.password,
        )
        cls.editor.is_staff = True
        cls.editor.save()
        group, _ = Group.objects.get_or_create(name=roles.EDITOR_GROUP)
        cls.editor.groups.add(group)

    def setUp(self):
        self.client.force_login(self.editor)

    def test_an_editor_can_read_the_policy_but_not_change_it(self):
        """
        A privacy policy is a legal statement about what Green Spark does with
        people's information, so it ranks with the impact figures: a publisher
        changes it, an editor only reads it.

        Until Phase 9 the form answered 403 -- an editor clicking a row in a
        list they are allowed to see got a refusal rather than a view of it,
        which read as a fault in the console. They get the record now, and
        no form to change it with.
        """
        module = registry.get("policy-sections")
        row = module.model.objects.first()
        self.assertEqual(self.client.get(module.url()).status_code, 200)

        response = self.client.get(module.edit_url(row.pk))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], module.view_url(row.pk))

        read_only = self.client.get(module.view_url(row.pk))
        self.assertEqual(read_only.status_code, 200)
        self.assertFalse(read_only.context["may_edit"])

    def test_the_impact_figures_behave_the_same_way(self):
        module = registry.get("counters")
        row = module.model.objects.first()
        self.assertEqual(self.client.get(module.url()).status_code, 200)
        response = self.client.get(module.edit_url(row.pk))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get(response["Location"]).status_code, 200)

    def test_somebody_with_no_rank_at_all_is_still_refused(self):
        """The read-only view is for people allowed to read it."""
        nobody = User.objects.create_user(
            username="nobody-at-all", password=self.password, is_staff=True,
        )
        self.client.force_login(nobody)
        module = registry.get("staff")
        self.assertEqual(self.client.get(module.url()).status_code, 403)

    def test_an_editor_can_open_an_ordinary_content_form(self):
        module = registry.get("faq-topics")
        row = module.model.objects.first()
        response = self.client.get(module.edit_url(row.pk))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["may_edit"])


class RichTextMarkingTests(TestCase):
    """
    The editor goes where the page renders markup, and nowhere else.

    It used to go wherever the limited-HTML validator ran, which is a much
    wider set: a dozen fields accept <strong> and are then printed escaped,
    because their template prints the text and not a rendered property. An
    editor given bold on one of those types markup and gets angle brackets on
    the website.

    The model names those fields in MARKUP_FIELDS, next to the property that
    renders them, and the console reads it. These tests hold the two ends
    together: the names have to be real fields, and a model that renders
    markup has to have said so.
    """

    def models(self):
        """Every model the console can edit, parents and inline rows."""
        out = {}
        for module in registry.all():
            out[module.model] = module
            for inline in module.inlines:
                out[inline.model] = module
        return out

    def test_a_declared_field_is_a_real_field_that_accepts_markup(self):
        from apps.content.richtext import validate as validate_inline

        for model in sorted(self.models(), key=lambda m: m.__name__):
            for name in getattr(model, "MARKUP_FIELDS", ()):
                with self.subTest(model=model.__name__, field=name):
                    field = model._meta.get_field(name)
                    self.assertTrue(
                        any(v is validate_inline for v in field.validators),
                        f"{model.__name__}.{name} is rendered as markup but does "
                        f"not run the limited-HTML validator, so the editor could "
                        f"write markup the field then refuses to save.",
                    )

    def test_a_model_that_renders_markup_has_said_which_field(self):
        """
        Add a renderer, and this fails until the model declares the field.

        A property named for the field and ending _html is how every one of
        these is written; the names do not always line up (intro_text is
        rendered by intro_html), which is exactly why the declaration exists
        rather than being guessed from the name.
        """
        for model in sorted(self.models(), key=lambda m: m.__name__):
            renderers = [
                name for name in vars(model)
                if name.endswith("_html") and isinstance(vars(model)[name], property)
            ]
            if not renderers:
                continue
            with self.subTest(model=model.__name__, renders=sorted(renderers)):
                self.assertTrue(
                    getattr(model, "MARKUP_FIELDS", ()),
                    f"{model.__name__} renders {', '.join(sorted(renderers))}, so "
                    f"whoever edits the field behind it should have the rich-text "
                    f"editor. Add MARKUP_FIELDS to the model.",
                )

    def test_the_editor_is_fetched_where_a_field_wants_it_and_not_elsewhere(self):
        """The build is a megabyte and a half; it is not on every form."""
        from apps.content.models import Album, PolicySection

        self.client.force_login(
            User.objects.create_superuser(
                username="marks", email="marks@example.test",
                password="Pw-console-7781",
            )
        )

        section = PolicySection.objects.first()
        with_editor = self.client.get(
            reverse("console:edit", args=["policy-sections", section.pk])
        ).content.decode()
        self.assertIn("ckeditor5", with_editor)
        self.assertIn('data-richtext="true"', with_editor)

        album = Album.objects.first()
        without = self.client.get(
            reverse("console:edit", args=["albums", album.pk])
        ).content.decode()
        self.assertNotIn("ckeditor5", without)
        self.assertNotIn("data-richtext", without)

    def test_it_is_fetched_when_only_an_inline_row_wants_it(self):
        """
        An FAQ topic has no rich-text field of its own; its questions do.
        Asking only the parent form left six marked textareas on a screen
        that never fetched the editor, which is a plain box full of visible
        angle brackets and no error anywhere to say so.
        """
        from apps.content.models import FaqGroup

        self.client.force_login(
            User.objects.create_superuser(
                username="inlines", email="inlines@example.test",
                password="Pw-console-7781",
            )
        )
        group = FaqGroup.objects.first()
        body = self.client.get(
            reverse("console:edit", args=["faq-topics", group.pk])
        ).content.decode()
        self.assertIn('data-richtext="true"', body)
        self.assertIn("ckeditor5", body)


class TheOnlyWayInTests(TestCase):
    """
    django.contrib.admin came out in Phase 10, and it stays out.

    Two ways into the same records means two sets of permissions, two audit
    trails and one of them nobody is watching. It could only come out once
    every model in the project was reachable here, which is the first test
    below -- and that test is also what catches a new model being added with
    no screen to edit it on.
    """

    def test_every_model_in_the_project_is_reachable_in_the_console(self):
        from django.apps import apps as installed

        reachable = set()
        for module in registry.all():
            reachable.add(module.model)
            for inline in module.inlines:
                reachable.add(inline.model)

        missing = [
            f"{app}.{model.__name__}"
            for app in ("content", "website", "operations")
            for model in installed.get_app_config(app).get_models()
            if model not in reachable
        ]
        self.assertEqual(
            missing, [],
            "These models have no screen in the console, and there is no "
            "Django admin to fall back on: whoever has to edit one cannot. "
            "Register a module for each, or say in CMS-PLAN.md why it needs "
            "no screen.",
        )

    def test_the_django_admin_is_not_installed(self):
        from django.apps import apps as installed

        self.assertFalse(installed.is_installed("django.contrib.admin"))

    def test_nothing_answers_at_the_old_admin_address(self):
        self.client.force_login(
            User.objects.create_superuser(
                username="nowhere", email="nowhere@example.test",
                password="Pw-console-7781",
            )
        )
        for path in ("/admin/", "/admin/login/", "/admin/website/enquiry/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    def test_no_response_anywhere_allows_inline_styles_or_scripts(self):
        """
        The admin was the one thing in the project that needed
        'unsafe-inline'. With it gone, no policy carries it.
        """
        from django.conf import settings

        for name in (
            "CONTENT_SECURITY_POLICY",
            "CONTENT_SECURITY_POLICY_CONSOLE",
        ):
            with self.subTest(policy=name):
                self.assertNotIn("unsafe-inline", getattr(settings, name))
        self.assertFalse(hasattr(settings, "CONTENT_SECURITY_POLICY_ADMIN"))


class VendoredScriptTests(TestCase):
    """
    The names the console's own JavaScript reaches for have to be the names
    the vendored bundles actually define.

    This is here because one of them did not, silently, for three phases.
    `enhance.js` looked for `window.CKEDITOR5`; the UMD build of CKEditor 44
    defines `window.CKEDITOR`. The check failed, the function returned, and
    every limited-HTML field in the console was a plain textarea showing raw
    angle brackets -- with no error anywhere, because "the library is not
    here" is a thing that function is supposed to tolerate.

    The lesson is the shape of the bug, not the name: a graceful fallback
    hides a typo forever. So the names are read out of the files.
    """

    VENDOR = settings.BASE_DIR / "static" / "console" / "vendor"
    ENHANCE = settings.BASE_DIR / "static" / "console" / "js" / "enhance.js"

    def test_the_editor_global_is_the_one_enhance_js_looks_for(self):
        bundle = next(self.VENDOR.glob("ckeditor5-*.umd.js"))
        source = bundle.read_text(encoding="utf-8", errors="replace")
        # The UMD preamble names the global it hangs everything off.
        defined = re.findall(r"global\.(CKEDITOR\d*)\s*=", source)
        self.assertTrue(defined, f"{bundle.name} defines no global at all")

        enhance = self.ENHANCE.read_text(encoding="utf-8")
        looked_for = set(re.findall(r"window\.(CKEDITOR\d*)", enhance))
        self.assertTrue(
            looked_for & set(defined),
            f"{bundle.name} defines window.{defined[0]}, and enhance.js looks "
            f"for {', '.join('window.' + n for n in sorted(looked_for))}. "
            f"Nothing errors when these disagree -- the editor simply never "
            f"appears and every field stays a textarea full of markup.",
        )

    def test_every_vendored_file_the_templates_name_is_there(self):
        """A missing bundle is a 404 in the console and nothing else."""
        named = set()
        for template in (settings.BASE_DIR / "templates" / "console").rglob("*.html"):
            named.update(re.findall(
                r"console/vendor/([A-Za-z0-9._-]+)", template.read_text(encoding="utf-8")
            ))
        self.assertTrue(named, "no vendored file is named by any template")
        for name in sorted(named):
            with self.subTest(file=name):
                self.assertTrue((self.VENDOR / name).exists(), name)
