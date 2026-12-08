import os
from io import StringIO
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError
from django.test import TestCase, override_settings

from core import demo
from core.models import AppendOnlyError, AuditLog, Document, Project, ReadIn, Revision, Section, User


class AuditLogTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a", password="x")
        self.entry = AuditLog.record(self.user, "doc-view", self.user, allowed=False)

    def test_record_stores_denied_attempt(self):
        self.assertFalse(self.entry.allowed)
        self.assertEqual(self.entry.target_type, "User")
        self.assertEqual(self.entry.target_id, str(self.user.pk))

    def test_rows_cannot_be_changed_or_deleted(self):
        self.entry.action = "edited"
        with self.assertRaises(AppendOnlyError):
            self.entry.save()
        with self.assertRaises(AppendOnlyError):
            self.entry.delete()
        with self.assertRaises(AppendOnlyError):
            AuditLog.objects.filter(pk=self.entry.pk).update(allowed=True)
        with self.assertRaises(AppendOnlyError):
            AuditLog.objects.all().delete()
        self.assertEqual(AuditLog.objects.get().action, "doc-view")


class ModelRuleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("a", password="x", clearance=3)
        self.p = Project.objects.create(code="PPP", name="P")
        self.q = Project.objects.create(code="QQQ", name="Q")
        self.sec = Section.objects.create(project=self.p, name="S")

    def test_one_open_read_in_per_user_and_project(self):
        ReadIn.objects.create(user=self.user, project=self.p, requested_by=self.user)
        with self.assertRaises(IntegrityError):
            ReadIn.objects.create(user=self.user, project=self.p, requested_by=self.user, status="active")

    def test_revoked_read_ins_do_not_block_a_new_request(self):
        ReadIn.objects.create(user=self.user, project=self.p, requested_by=self.user, status="revoked")
        ReadIn.objects.create(user=self.user, project=self.p, requested_by=self.user)
        self.assertEqual(ReadIn.objects.count(), 2)

    def new_doc(self, **kw):
        fields = dict(
            title="T", project=self.p, section=self.sec, classification=1,
            doc_type="SPEC", author=self.user, body_md="# Hi\n\n<script>x()</script>",
        )
        return Document(**{**fields, **kw})

    def test_save_revision_numbers_documents_and_revisions(self):
        doc = self.new_doc()
        doc.save_revision(self.user, "first")
        doc.body_md = "changed"
        doc.save_revision(self.user, "second")
        other = self.new_doc()
        other.save_revision(self.user, "first")
        self.assertEqual((doc.number, other.number), ("PPP-SPEC-0001", "PPP-SPEC-0002"))
        self.assertEqual(list(doc.revisions.values_list("number", flat=True)), [2, 1])
        self.assertEqual(Revision.objects.get(document=doc, number=1).body_md, "# Hi\n\n<script>x()</script>")

    def test_body_html_is_sanitized(self):
        doc = self.new_doc()
        doc.save_revision(self.user, "first")
        self.assertIn("<h1>Hi</h1>", doc.body_html)
        self.assertNotIn("<script", doc.body_html)

    def test_section_must_belong_to_project(self):
        with self.assertRaises(ValidationError):
            self.new_doc(project=self.q).save_revision(self.user, "first")


@override_settings(DEBUG=True)
class SeedTests(TestCase):
    def test_seed_builds_the_demo_world_and_reset_is_repeatable(self):
        call_command("seed", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("seed")
        call_command("seed", reset=True, stdout=StringIO())
        self.assertEqual(User.objects.count(), len(demo.USERS))
        self.assertEqual(Document.objects.count(), len(demo.DOCUMENTS))
        self.assertEqual(ReadIn.objects.filter(status="requested").count(), len(demo.PENDING_READ_INS))
        self.assertTrue(User.objects.get(username="eng_sw").check_password("Demo-Eng-2"))

    def test_if_empty_seeds_once_then_skips(self):
        call_command("seed", if_empty=True, stdout=StringIO())
        out = StringIO()
        call_command("seed", if_empty=True, stdout=out)
        self.assertIn("skipped", out.getvalue())
        self.assertEqual(User.objects.count(), len(demo.USERS))

    def test_demo_script_visibility(self):
        call_command("seed", stdout=StringIO())
        visible = {u.username: Document.objects.visible_to(u).count() for u in User.objects.all()}
        self.assertEqual(
            visible,
            {
                "officer": 7, "chief": 7, "lead_ars": 23, "lead_arc": 24, "lead_all": 40,
                "eng_sw": 14, "eng_ee": 11, "newhire": 7,
            },
        )
        # eng_sw is already on ARC-SW; approving the pending ARC read-in is what opens ARC.
        eng_sw = User.objects.get(username="eng_sw")
        before = Document.objects.visible_to(eng_sw).filter(project__code="ARC").count()
        ReadIn.objects.filter(user=eng_sw, project__code="ARC").update(status="active")
        after = Document.objects.visible_to(eng_sw).filter(project__code="ARC").count()
        self.assertEqual((before, after), (3, 8))


@override_settings(DEBUG=False)
class SeedProductionTests(TestCase):
    def test_refuses_reset_without_debug(self):
        with self.assertRaises(CommandError):
            call_command("seed", reset=True)

    def test_readme_passwords_except_chief(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CHIEF_PASSWORD", None)
            with self.assertRaises(CommandError):
                call_command("seed", stdout=StringIO())  # no CHIEF_PASSWORD
            with patch.dict(os.environ, {"CHIEF_PASSWORD": "Demo-Chief-1"}):
                with self.assertRaises(CommandError):
                    call_command("seed", stdout=StringIO())  # chief's README password
            with patch.dict(os.environ, {"CHIEF_PASSWORD": "Another-Strong-Pass-91"}):
                call_command("seed", stdout=StringIO())
        chief = User.objects.get(username="chief")
        self.assertTrue(chief.check_password("Another-Strong-Pass-91"))
        self.assertFalse(chief.check_password("Demo-Chief-1"))
        for name, (password, *_) in demo.USERS.items():
            if name != "chief":
                self.assertTrue(User.objects.get(username=name).check_password(password), name)
