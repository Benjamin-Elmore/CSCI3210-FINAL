from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, override_settings

from core import policy
from core.models import Attachment, AuditLog, Clearance, Document
from core.tests.test_documents import DemoWorldTestCase

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n%fake but signed\n"


class FileTestCase(DemoWorldTestCase):
    def editable_doc(self, username):
        user = self.users[username]
        return next(d for d in Document.objects.visible_to(user) if policy.can_edit(user, d))

    def upload(self, username, doc, name, content, content_type="application/octet-stream"):
        client = self.as_user(username)
        return client.post(
            f"/api/documents/{doc.id}/files/", {"file": SimpleUploadedFile(name, content, content_type=content_type)}
        )

    def uploaded(self, username, doc, name="notes.txt", content=b"hello\n"):
        response = self.upload(username, doc, name, content)
        self.assertEqual(response.status_code, 201, response.content)
        return Attachment.objects.get(pk=response.json()["id"])


class UploadTests(FileTestCase):
    def test_upload_list_and_detail_count(self):
        doc = self.editable_doc("eng_sw")
        response = self.upload("eng_sw", doc, "bench.png", PNG)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual((response.json()["kind"], response.json()["uploaded_by"]), ("image", "eng_sw"))
        before = doc.attachments.count() - 1
        data = self.get("eng_sw", f"/api/documents/{doc.id}/files/").json()
        self.assertIn("bench.png", [f["name"] for f in data["files"]])
        self.assertEqual(len(data["files"]), before + 1)
        self.assertTrue(data["can_upload"])
        self.assertIn(".csv", data["allowed"])
        self.assertEqual(self.get("eng_sw", f"/api/documents/{doc.id}/").json()["file_count"], before + 1)
        self.assertTrue(AuditLog.objects.filter(action="file.upload", allowed=True, target_type="Attachment").exists())

    def test_stored_under_random_name_not_user_name(self):
        attachment = self.uploaded("eng_sw", self.editable_doc("eng_sw"), "../../evil name.txt")
        self.assertEqual(attachment.name, "evil name.txt")
        self.assertNotIn("evil", attachment.file.name)
        self.assertTrue(attachment.file.name.startswith("attachments/"))

    def test_duplicate_names_get_a_suffix(self):
        doc = self.editable_doc("eng_sw")
        self.uploaded("eng_sw", doc, "log.txt")
        self.assertEqual(self.uploaded("eng_sw", doc, "LOG.txt").name, "LOG (2).txt")

    def test_rejects_bad_files(self):
        doc = self.editable_doc("eng_sw")
        before = doc.attachments.count()
        cases = {
            "page.html": b"<script>alert(1)</script>",
            "drawing.svg": b"<svg onload=alert(1)>",
            "tool.exe": b"MZ\x90\x00",
            "fake.png": b"GIF89a not a png",
            "fake.pdf": b"hello",
            "binary.txt": b"abc\x00def",
            "latin1.csv": "caf\xe9".encode("latin-1"),
            "empty.txt": b"",
        }
        for name, content in cases.items():
            with self.subTest(name=name):
                response = self.upload("eng_sw", doc, name, content)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("file", response.json())
        self.assertEqual(doc.attachments.count(), before)
        self.assertTrue(AuditLog.objects.filter(action="file.upload", allowed=False).exists())

    @override_settings(ATTACHMENT_MAX_BYTES=10)
    def test_size_limit(self):
        response = self.upload("eng_sw", self.editable_doc("eng_sw"), "big.txt", b"x" * 11)
        self.assertEqual(response.status_code, 400)
        self.assertIn("MB or smaller", response.json()["file"][0])

    def test_upload_needs_edit_access(self):
        user = self.users["eng_sw"]
        read_only = next(d for d in Document.objects.visible_to(user) if not policy.can_edit(user, d))
        self.assertEqual(self.upload("eng_sw", read_only, "a.txt", b"x").status_code, 403)
        self.assertEqual(self.upload("officer", read_only, "a.txt", b"x").status_code, 403)  # L0 visible, can't edit
        hidden = Document.objects.exclude(pk__in=Document.objects.visible_to(user)).first()
        self.assertEqual(self.upload("eng_sw", hidden, "a.txt", b"x").status_code, 404)


class ReadAccessTests(FileTestCase):
    def setUp(self):
        self.doc = self.editable_doc("eng_sw")
        self.attachment = self.uploaded("eng_sw", self.doc, "telemetry.csv", b"t,temp\n0,27.4\n")
        self.base = f"/api/documents/{self.doc.id}/files/{self.attachment.id}"

    def test_inline_and_download(self):
        response = self.get("eng_sw", f"{self.base}/content/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"t,temp\n0,27.4\n")
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertTrue(response["Content-Disposition"].startswith("inline"))
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("X-Frame-Options", response)  # frame-ancestors decides instead
        self.assertIn("frame-ancestors 'self'", response["Content-Security-Policy"])
        download = self.get("eng_sw", f"{self.base}/content/?download=1")
        self.assertTrue(download["Content-Disposition"].startswith("attachment"))
        actions = set(AuditLog.objects.filter(target_type="Attachment").values_list("action", flat=True))
        self.assertTrue({"file.view", "file.download"} <= actions)

    def test_only_inline_pdfs_skip_csp(self):
        pdf = self.uploaded("eng_sw", self.doc, "spec.pdf", PDF)
        url = f"/api/documents/{self.doc.id}/files/{pdf.id}/content/"
        inline = self.get("eng_sw", url)
        self.assertEqual(inline["Content-Type"], "application/pdf")
        self.assertNotIn("Content-Security-Policy", inline)  # Chrome's PDF viewer can't run under one
        self.assertEqual(inline["X-Content-Type-Options"], "nosniff")
        self.assertIn("default-src", self.get("eng_sw", url + "?download=1")["Content-Security-Policy"])
        self.assertIn("default-src", self.get("eng_sw", f"{self.base}/content/")["Content-Security-Policy"])

    @override_settings(CORS_ALLOWED_ORIGINS=["https://pages.example"])
    def test_frontend_origin_may_frame_previews(self):
        response = self.get("eng_sw", f"{self.base}/content/")
        self.assertIn("frame-ancestors 'self' https://pages.example", response["Content-Security-Policy"])

    def test_text_files_are_never_served_as_html_or_script(self):
        attachment = self.uploaded("eng_sw", self.doc, "data.json", b'{"a": 1}')
        response = self.get("eng_sw", f"/api/documents/{self.doc.id}/files/{attachment.id}/content/")
        self.assertEqual(response["Content-Type"], "text/plain; charset=utf-8")

    def test_files_follow_the_document_rule(self):
        for username, user in self.users.items():
            with self.subTest(username=username):
                expected = 200 if policy.can_view(user, self.doc) else 404
                self.assertEqual(self.get(username, f"/api/documents/{self.doc.id}/files/").status_code, expected)
                self.assertEqual(self.get(username, f"{self.base}/content/").status_code, expected)

    def test_hidden_after_archive_or_clearance_drop(self):
        eng = self.users["eng_sw"]
        self.doc.classification = Clearance.L2
        self.doc.save()
        eng.clearance = Clearance.L1
        eng.save()
        self.assertEqual(self.get("eng_sw", f"{self.base}/content/").status_code, 404)
        eng.clearance = Clearance.L2
        eng.save()
        Document.objects.filter(pk=self.doc.pk).update(archived=True)
        self.assertEqual(self.get("eng_sw", f"{self.base}/content/").status_code, 404)

    def test_file_id_must_belong_to_the_url_document(self):
        other = next(d for d in Document.objects.visible_to(self.users["eng_sw"]) if d.pk != self.doc.pk)
        url = f"/api/documents/{other.id}/files/{self.attachment.id}/content/"
        self.assertEqual(self.get("eng_sw", url).status_code, 404)

    def test_anonymous(self):
        self.assertEqual(Client().get(f"{self.base}/content/").status_code, 401)

    def link(self, username, attachment_id=None):
        attachment_id = attachment_id or self.attachment.id
        data = self.get(username, f"/api/documents/{self.doc.id}/files/{attachment_id}/").json()
        return data["content_url"]

    def test_signed_link_opens_the_file_without_a_token(self):
        url = self.link("eng_sw")
        response = Client().get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"t,temp\n0,27.4\n")
        self.assertTrue(Client().get(url + "&download=1")["Content-Disposition"].startswith("attachment"))
        entry = AuditLog.objects.filter(action="file.view").latest("id")
        self.assertEqual(entry.actor.username, "eng_sw")

    def test_signed_link_is_for_one_file_and_expires(self):
        other = self.uploaded("eng_sw", self.doc, "other.txt", b"hello")
        sig = self.link("eng_sw").split("?sig=")[1]
        other_url = f"/api/documents/{self.doc.id}/files/{other.id}/content/?sig={sig}"
        self.assertEqual(Client().get(other_url).status_code, 401)
        self.assertEqual(Client().get(f"{self.base}/content/?sig={sig}x").status_code, 401)
        with override_settings(FILE_LINK_TTL_SECONDS=-1):
            self.assertEqual(Client().get(f"{self.base}/content/?sig={sig}").status_code, 401)

    def test_signed_link_stops_working_when_access_does(self):
        url = self.link("eng_sw")
        self.users["eng_sw"].clearance = Clearance.L0
        self.users["eng_sw"].save()
        self.assertEqual(Client().get(url).status_code, 404)


class DeleteTests(FileTestCase):
    def test_uploader_deletes_and_file_leaves_disk(self):
        doc = self.editable_doc("eng_sw")
        attachment = self.uploaded("eng_sw", doc)
        storage, path = attachment.file.storage, attachment.file.name
        self.assertTrue(storage.exists(path))
        response = self.send("eng_sw", "delete", f"/api/documents/{doc.id}/files/{attachment.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Attachment.objects.filter(pk=attachment.pk).exists())
        self.assertFalse(storage.exists(path))
        self.assertTrue(AuditLog.objects.filter(action="file.delete", target_id=str(attachment.pk)).exists())

    def test_other_editors_cannot_delete_unless_author_or_lead(self):
        shared = next(
            d for d in Document.objects.visible_to(self.users["eng_ee"])
            if policy.can_edit(self.users["eng_ee"], d) and policy.can_edit(self.users["eng_sw"], d)
            and d.author.username not in ("eng_sw", "eng_ee")
        )
        attachment = self.uploaded("eng_ee", shared)
        url = f"/api/documents/{shared.id}/files/{attachment.id}/"
        self.assertFalse(self.get("eng_sw", url).json()["can_delete"])
        self.assertEqual(self.send("eng_sw", "delete", url).status_code, 403)
        lead = next(u for u in self.users.values() if policy.is_lead_on(u, shared.project))
        self.assertEqual(self.send(lead.username, "delete", url).status_code, 204)


class DemoFileTests(FileTestCase):
    def test_every_demo_file_was_attached_through_the_upload_checks(self):
        from core import demo

        expected = sum(len(entry[-1]) for entry in demo.DOCUMENTS)
        self.assertEqual(Attachment.objects.count(), expected)
        self.assertEqual(set(Attachment.objects.values_list("kind", flat=True)), {"image", "pdf", "text", "csv"})
        for attachment in Attachment.objects.all():
            self.assertTrue(attachment.file.storage.exists(attachment.file.name), attachment.name)
