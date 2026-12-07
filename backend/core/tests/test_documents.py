import shutil
import tempfile
from io import StringIO

from django.core.management import call_command
from django.test import Client, TestCase, override_settings

from core.models import AuditLog, Document, Section, User
from core.tests.helpers import sign_in

# Uploaded files from any test go to a throwaway folder, never backend/media.
TEST_MEDIA = tempfile.mkdtemp(prefix="compartment-test-media-")


@override_settings(MEDIA_ROOT=TEST_MEDIA)
class DemoWorldTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            call_command("seed", stdout=StringIO())
        cls.users = {u.username: u for u in User.objects.all()}

    def doc(self, title):
        return Document.objects.get(title=title)

    def section(self, project, name):
        return Section.objects.get(project__code=project, name=name)

    def as_user(self, username):
        sign_in(self.client, self.users[username])
        return self.client

    def get(self, username, url):
        return self.as_user(username).get(url)

    def send(self, username, method, url, data=None):
        return getattr(self.as_user(username), method)(url, data or {}, content_type="application/json")


class LibraryTests(DemoWorldTestCase):
    def ids(self, username, query=""):
        response = self.get(username, f"/api/documents/{query}")
        self.assertEqual(response.status_code, 200, response.content)
        return {row["id"] for row in response.json()}

    def test_list_is_exactly_the_policy_set(self):
        for username, user in self.users.items():
            with self.subTest(username=username):
                expected = set(Document.objects.visible_to(user).values_list("id", flat=True))
                self.assertEqual(self.ids(username), expected)
        self.assertEqual(len(self.ids("officer")), 7)  # Security Officer: L0 only

    def test_anonymous_gets_nothing(self):
        self.assertEqual(Client().get("/api/documents/").status_code, 401)

    def test_search_matches_title_number_and_body_within_policy(self):
        loop = self.doc("Sensor Framework Overview")
        self.assertEqual(self.ids("eng_sw", "?q=framework overview"), {loop.id})
        self.assertIn(loop.id, self.ids("eng_sw", f"?q={loop.number.lower()}"))
        self.assertIn(loop.id, self.ids("eng_sw", "?q=modular sensor framework"))
        # An L3 title is not findable by someone who can't see it.
        self.assertEqual(self.ids("eng_sw", "?q=Bus Recovery"), set())
        self.assertEqual(self.get("eng_sw", "/api/documents/?q=" + "x" * 101).status_code, 400)

    def test_filters(self):
        lead = self.users["lead_ars"]
        visible = Document.objects.visible_to(lead)
        integration = self.section("ARS", "Integration")
        cases = {
            "?project=ars": visible.filter(project__code="ARS"),
            "?level=2": visible.filter(classification=2),
            "?type=ICD": visible.filter(doc_type="ICD"),
            "?status=draft": visible.filter(status="draft"),
            f"?section={integration.id}": visible.filter(section=integration),
            "?type=SPEC&status=released&level=1": visible.filter(doc_type="SPEC", status="released", classification=1),
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                self.assertEqual(self.ids("lead_ars", query), set(expected.values_list("id", flat=True)))
        for query in ("?level=9", "?type=MEMO", "?status=lost", "?section=abc"):
            with self.subTest(query=query):
                self.assertEqual(self.get("lead_ars", f"/api/documents/{query}").status_code, 400)

    def test_filters_never_widen_the_policy_set(self):
        hidden = self.doc("RS485 Packet Parser Spec")  # ARC; eng_sw has no ARC read-in
        self.assertNotIn(hidden.id, self.ids("eng_sw", f"?project=ARC&section={hidden.section_id}&level=2"))


class DocumentDetailTests(DemoWorldTestCase):
    def test_hidden_and_missing_documents_are_the_same_404(self):
        hidden = self.doc("I2C Bus Recovery Spec")
        hidden_response = self.get("eng_sw", f"/api/documents/{hidden.id}/")
        missing_response = self.get("eng_sw", "/api/documents/99999/")
        self.assertEqual(hidden_response.status_code, 404)
        self.assertEqual(hidden_response.json(), missing_response.json())
        entry = AuditLog.objects.get(action="doc.view", allowed=False, target_id=str(hidden.id))
        self.assertEqual((entry.target_type, entry.actor), ("Document", self.users["eng_sw"]))

    def test_view_returns_sanitized_body_and_permission_flags(self):
        doc = self.doc("Arsenal Public Overview")  # L0, ARS Integration, by lead_ars
        data = self.get("newhire", f"/api/documents/{doc.id}/").json()
        self.assertIn("<table>", data["body_html"])
        self.assertEqual((data["can_edit"], data["can_archive"]), (False, False))
        data = self.get("eng_sw", f"/api/documents/{doc.id}/").json()
        self.assertEqual((data["can_edit"], data["can_archive"]), (True, False))
        data = self.get("lead_ars", f"/api/documents/{doc.id}/").json()
        self.assertEqual((data["can_edit"], data["can_archive"]), (True, True))
        self.assertTrue(AuditLog.objects.filter(action="doc.view", allowed=True, target_id=str(doc.id)).exists())

    def test_projects_lists_read_ins_and_accessible_sections(self):
        self.assertEqual(
            self.get("eng_sw", "/api/projects/").json(),
            [{"code": "ARS", "name": "Arsenal V2", "sections": [
                {"id": self.section("ARS", "Firmware").id, "name": "Firmware"},
                {"id": self.section("ARS", "Integration").id, "name": "Integration"},
            ]}],
        )
        self.assertEqual(len(self.get("lead_ars", "/api/projects/").json()[0]["sections"]), 4)
        self.assertEqual(self.get("officer", "/api/projects/").json(), [])


class CreateDocumentTests(DemoWorldTestCase):
    def payload(self, section, **overrides):
        return {
            "title": "Telemetry Downlink Spec",
            "section": section.id,
            "classification": 2,
            "doc_type": "SPEC",
            "status": "draft",
            "body_md": "# Downlink\n\n<script>alert(1)</script>[x](javascript:alert(1))",
            **overrides,
        }

    def test_create_numbers_document_and_sanitizes(self):
        response = self.send("eng_sw", "post", "/api/documents/", self.payload(self.section("ARS", "Firmware")))
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertRegex(data["number"], r"^ARS-SPEC-\d{4}$")
        self.assertEqual((data["author"], data["revision_count"], data["project"]), ("eng_sw", 1, "ARS"))
        self.assertNotIn("<script", data["body_html"])
        self.assertNotIn("javascript:", data["body_html"])
        self.assertTrue(AuditLog.objects.filter(action="doc.create", allowed=True).exists())

    def test_create_refusals(self):
        flight = self.section("ARS", "Firmware")
        cases = [
            ("eng_sw", self.payload(flight, classification=3), "classification"),  # write-up past L2
            ("eng_sw", self.payload(self.section("ARC", "Firmware")), "section"),  # on ARC-SW, no ARC read-in
            ("eng_sw", self.payload(self.section("ARS", "Mechanical")), "section"),  # read in, wrong team
            ("eng_sw", {**self.payload(flight), "section": 99999}, "section"),
            ("newhire", self.payload(self.section("ARS", "Integration"), classification=0), "section"),
            ("officer", self.payload(flight), "section"),  # managing access is not need-to-know
            ("eng_sw", self.payload(flight, title=""), "title"),
            ("eng_sw", self.payload(flight, doc_type="MEMO"), "doc_type"),
            ("eng_sw", self.payload(flight, body_md="x" * 50_001), "body_md"),
        ]
        before = Document.objects.count()
        for username, data, field in cases:
            with self.subTest(username=username, field=field, data=data["section"]):
                response = self.send(username, "post", "/api/documents/", data)
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
        self.assertEqual(Document.objects.count(), before)
        self.assertEqual(AuditLog.objects.filter(action="doc.create", allowed=False).count(), 6)


class EditArchiveRevisionTests(DemoWorldTestCase):
    def setUp(self):
        self.loop = self.doc("Sensor Framework Overview")  # ARS Flight Software, L1, by eng_sw
        self.public = self.doc("Arsenal Public Overview")  # ARS Integration, L0, by lead_ars
        self.hidden = self.doc("I2C Bus Recovery Spec")  # L3

    def url(self, doc, suffix=""):
        return f"/api/documents/{doc.id}/{suffix}"

    def test_edit_saves_a_new_revision_with_its_change_note(self):
        count = self.loop.revisions.count()
        data = {"body_md": "# New body", "status": "review", "change_note": "Rewrite"}
        response = self.send("eng_sw", "patch", self.url(self.loop), data)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], "review")
        latest = self.loop.revisions.first()
        self.assertEqual((latest.number, latest.change_note, latest.body_md), (count + 1, "Rewrite", "# New body"))
        self.assertTrue(AuditLog.objects.filter(action="doc.edit", allowed=True).exists())

    def test_edit_needs_a_change_note(self):
        response = self.send("eng_sw", "patch", self.url(self.loop), {"title": "Renamed"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("change_note", response.json())

    def test_edit_refusals(self):
        airframe = self.section("ARS", "Mechanical")
        arc = self.section("ARC", "Integration")
        note = {"change_note": "x"}
        cases = [
            ("newhire", self.public, {"title": "Hacked", **note}, 403),  # sees L0, no section access
            ("officer", self.public, {"title": "Hacked", **note}, 403),
            ("eng_sw", self.hidden, {"title": "Hacked", **note}, 404),
            ("eng_sw", self.loop, {"classification": 3, **note}, 400),
            ("eng_sw", self.loop, {"section": airframe.id, **note}, 400),
            ("lead_ars", self.loop, {"section": arc.id, **note}, 400),  # no moving between projects
        ]
        for username, doc, data, code in cases:
            with self.subTest(username=username, data=data):
                self.assertEqual(self.send(username, "patch", self.url(doc), data).status_code, code)
        self.loop.refresh_from_db()
        self.assertEqual((self.loop.classification, self.loop.section.name), (1, "Firmware"))

    def test_edit_can_move_within_accessible_sections(self):
        integration = self.section("ARS", "Integration")
        response = self.send("eng_sw", "patch", self.url(self.loop), {"section": integration.id, "change_note": "Move"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["section"], "Integration")

    def test_archive_is_author_or_lead_and_hides_the_document(self):
        self.assertEqual(self.send("eng_sw", "delete", self.url(self.public)).status_code, 403)
        self.assertEqual(self.send("eng_sw", "delete", self.url(self.loop)).status_code, 204)
        self.assertEqual(self.get("eng_sw", self.url(self.loop)).status_code, 404)
        self.assertEqual(self.get("lead_ars", self.url(self.loop)).status_code, 404)
        self.assertTrue(Document.objects.filter(pk=self.loop.pk, archived=True).exists())
        self.assertEqual(self.send("lead_ars", "delete", self.url(self.public)).status_code, 204)
        self.assertEqual(AuditLog.objects.filter(action="doc.archive", allowed=False).count(), 1)

    def test_revision_history_view_and_restore(self):
        first = self.loop.revisions.last()
        self.send("eng_sw", "patch", self.url(self.loop), {"body_md": "# Changed", "change_note": "Change"})
        history = self.get("eng_sw", self.url(self.loop, "revisions/")).json()
        self.assertEqual([r["number"] for r in history], sorted([r["number"] for r in history], reverse=True))
        old = self.get("eng_sw", self.url(self.loop, f"revisions/{first.number}/")).json()
        self.assertEqual(old["body_md"], first.body_md)

        response = self.send("eng_sw", "post", self.url(self.loop, f"revisions/{first.number}/restore/"))
        self.assertEqual(response.status_code, 200)
        latest = self.loop.revisions.first()
        self.assertEqual(latest.number, len(history) + 1)
        self.assertEqual((latest.body_md, latest.change_note), (first.body_md, f"Restored revision {first.number}"))

    def test_revision_access(self):
        self.assertEqual(self.get("eng_sw", self.url(self.hidden, "revisions/")).status_code, 404)
        self.assertEqual(self.get("eng_sw", self.url(self.hidden, "revisions/1/")).status_code, 404)
        self.assertEqual(self.get("eng_sw", self.url(self.loop, "revisions/99/")).status_code, 404)
        self.assertEqual(self.send("newhire", "post", self.url(self.public, "revisions/1/restore/")).status_code, 403)
        self.assertEqual(self.send("eng_sw", "post", self.url(self.hidden, "revisions/1/restore/")).status_code, 404)
