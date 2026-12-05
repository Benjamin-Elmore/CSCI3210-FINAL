import csv
import io
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from core.models import AuditLog, Clearance, Document, ReadIn, Role, Team
from core.tests.test_documents import DemoWorldTestCase


class RoleGateTests(DemoWorldTestCase):
    ADMIN_ROUTES = [
        "/api/admin/users/",
        "/api/admin/teams/",
        "/api/admin/stats/",
        "/api/admin/audit/",
        "/api/admin/audit/export.csv",
    ]

    def test_engineers_cannot_reach_access_or_admin_routes(self):
        for url in ["/api/read-ins/", "/api/people/", *self.ADMIN_ROUTES]:
            with self.subTest(url=url):
                self.assertEqual(self.get("eng_sw", url).status_code, 403)
        response = self.send("eng_sw", "post", "/api/read-ins/", {"username": "newhire", "project": "ARS"})
        self.assertEqual(response.status_code, 403)

    def test_leads_cannot_reach_admin_routes_or_approve(self):
        for url in self.ADMIN_ROUTES:
            with self.subTest(url=url):
                self.assertEqual(self.get("lead_ars", url).status_code, 403)
        pending = ReadIn.objects.get(user__username="newhire", project__code="ARS")
        response = self.send("lead_ars", "patch", f"/api/read-ins/{pending.id}/", {"action": "approve"})
        self.assertEqual(response.status_code, 403)

    def test_role_denials_are_audited(self):
        self.get("eng_sw", "/api/admin/audit/")
        entry = AuditLog.objects.filter(action="role.denied").first()
        self.assertEqual(entry.actor, self.users["eng_sw"])
        self.assertFalse(entry.allowed)
        self.assertEqual(entry.target_id, "/api/admin/audit/")

    def test_anonymous_gets_403(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/read-ins/").status_code, 403)
        self.assertFalse(AuditLog.objects.filter(action="role.denied").exists())


class ReadInRequestTests(DemoWorldTestCase):
    def request_read_in(self, username, person, project):
        return self.send(username, "post", "/api/read-ins/", {"username": person, "project": project})

    def test_lead_requests_for_own_project(self):
        response = self.request_read_in("lead_arc", "NEWHIRE", "arc")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["status"], "requested")
        self.assertEqual(response.json()["user"], "newhire")
        self.assertTrue(AuditLog.objects.filter(action="readin.request", allowed=True).exists())

    def test_lead_cannot_request_for_a_project_they_dont_lead(self):
        response = self.request_read_in("lead_ars", "newhire", "ARC")
        self.assertEqual(response.status_code, 400)
        self.assertIn("project", response.json())

    def test_rejects_unknown_self_and_duplicate(self):
        self.assertIn("username", self.request_read_in("lead_ars", "nobody", "ARS").json())
        self.assertIn("username", self.request_read_in("lead_ars", "lead_ars", "ARS").json())
        # eng_sw is already active on ARS; newhire already has a pending ARS request.
        self.assertIn("already", self.request_read_in("lead_ars", "eng_sw", "ARS").json()["username"][0])
        self.assertIn("already", self.request_read_in("lead_ars", "newhire", "ARS").json()["username"][0])

    def test_officer_cannot_request(self):
        self.assertEqual(self.request_read_in("officer", "newhire", "ARC").status_code, 403)

    def test_lead_sees_only_their_projects(self):
        rows = self.get("lead_ars", "/api/read-ins/").json()
        self.assertTrue(rows)
        self.assertEqual({r["project"] for r in rows}, {"ARS"})
        self.assertEqual(len(self.get("officer", "/api/read-ins/").json()), ReadIn.objects.count())
        requested = self.get("officer", "/api/read-ins/?status=requested").json()
        self.assertEqual({r["status"] for r in requested}, {"requested"})
        self.assertEqual(self.get("officer", "/api/read-ins/?status=bogus").status_code, 400)

    def test_lead_cannot_patch_through_another_projects_id(self):
        other = ReadIn.objects.get(user__username="eng_sw", project__code="ARC")
        response = self.send("lead_ars", "patch", f"/api/read-ins/{other.id}/", {"action": "revoke"})
        self.assertEqual(response.status_code, 403)


class ReadInLifecycleTests(DemoWorldTestCase):
    """The grading walkthrough: approve -> documents appear -> revoke -> they disappear -> audit shows each step."""

    def arc_docs(self, username):
        return {d["project"] for d in self.get(username, "/api/documents/").json()} & {"ARC"}

    def act(self, read_in, action, **extra):
        return self.send("officer", "patch", f"/api/read-ins/{read_in.id}/", {"action": action, **extra})

    def test_approve_then_revoke_changes_what_the_engineer_sees(self):
        pending = ReadIn.objects.get(user__username="eng_sw", project__code="ARC")
        self.assertEqual(self.arc_docs("eng_sw"), {"ARC"})  # L0 overview only
        before = {d["id"] for d in self.get("eng_sw", "/api/documents/?project=ARC").json()}

        response = self.act(pending, "approve")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["approved_by"], "officer")
        after = {d["id"] for d in self.get("eng_sw", "/api/documents/?project=ARC").json()}
        self.assertGreater(len(after), len(before))
        autonomy = Document.objects.get(title="RS485 Packet Parser Spec")  # ARC Autonomy, L2
        self.assertIn(autonomy.id, after)

        self.assertEqual(self.act(pending, "revoke").status_code, 200)
        self.assertEqual({d["id"] for d in self.get("eng_sw", "/api/documents/?project=ARC").json()}, before)
        self.assertEqual(self.get("eng_sw", f"/api/documents/{autonomy.id}/").status_code, 404)

        actions = list(AuditLog.objects.filter(target_type="ReadIn").values_list("action", flat=True))
        self.assertEqual(actions, ["readin.revoke", "readin.approve"])

    def test_approve_with_expiry_and_expiry_hides_access(self):
        pending = ReadIn.objects.get(user__username="eng_sw", project__code="ARC")
        later = (timezone.now() + timedelta(days=30)).isoformat()
        self.assertEqual(self.act(pending, "approve", expires_at=later).status_code, 200)
        pending.refresh_from_db()
        self.assertIsNotNone(pending.expires_at)
        # Simulate the date passing: the policy stops honouring it with no other change.
        ReadIn.objects.filter(pk=pending.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        autonomy = Document.objects.get(title="RS485 Packet Parser Spec")
        self.assertEqual(self.get("eng_sw", f"/api/documents/{autonomy.id}/").status_code, 404)
        row = next(r for r in self.get("officer", "/api/read-ins/").json() if r["id"] == pending.id)
        self.assertTrue(row["expired"])

    def test_set_and_clear_expiry_on_active(self):
        active = ReadIn.objects.get(user__username="eng_ee", project__code="ARC")
        later = (timezone.now() + timedelta(days=7)).isoformat()
        self.assertEqual(self.act(active, "set_expiry", expires_at=later).status_code, 200)
        self.assertIsNotNone(self.act(active, "set_expiry", expires_at=later).json()["expires_at"])
        self.assertIsNone(self.act(active, "set_expiry", expires_at=None).json()["expires_at"])
        past = (timezone.now() - timedelta(days=1)).isoformat()
        self.assertIn("expires_at", self.act(active, "set_expiry", expires_at=past).json())

    def test_invalid_transitions_are_409(self):
        active = ReadIn.objects.get(user__username="eng_ee", project__code="ARC")
        pending = ReadIn.objects.get(user__username="newhire", project__code="ARS")
        self.assertEqual(self.act(active, "approve").status_code, 409)
        self.assertEqual(self.act(pending, "set_expiry", expires_at=None).status_code, 409)
        self.assertEqual(self.act(pending, "revoke").status_code, 200)  # denies the request
        self.assertEqual(self.act(pending, "revoke").status_code, 409)
        self.assertEqual(self.act(pending, "bogus").status_code, 400)

    def test_officer_cannot_act_on_own_read_in(self):
        officer = self.users["officer"]
        own = ReadIn.objects.create(
            user=officer, project=Document.objects.first().project, requested_by=self.users["lead_ars"]
        )
        response = self.act(own, "approve")
        self.assertEqual(response.status_code, 403)
        own.refresh_from_db()
        self.assertEqual(own.status, ReadIn.Status.REQUESTED)
        self.assertTrue(AuditLog.objects.filter(action="readin.approve", allowed=False).exists())

    def test_revoked_read_in_can_be_requested_again(self):
        active = ReadIn.objects.get(user__username="eng_ee", project__code="ARS")
        self.act(active, "revoke")
        response = self.send("lead_ars", "post", "/api/read-ins/", {"username": "eng_ee", "project": "ARS"})
        self.assertEqual(response.status_code, 201, response.content)


class AdminUserTests(DemoWorldTestCase):
    def test_list_shows_role_clearance_teams_and_read_ins(self):
        rows = {u["username"]: u for u in self.get("officer", "/api/admin/users/").json()}
        self.assertEqual(set(rows), set(self.users))
        self.assertEqual(rows["eng_ee"]["read_ins"], ["ARC", "ARS"])
        self.assertEqual({t["name"] for t in rows["eng_sw"]["teams"]}, {"ARS-SW", "ARC-SW"})
        self.assertNotIn("password", rows["eng_sw"])

    def test_officer_updates_role_clearance_and_teams(self):
        newhire = self.users["newhire"]
        team = Team.objects.get(project__code="ARS", discipline="ME")
        response = self.send(
            "officer", "patch", f"/api/admin/users/{newhire.id}/", {"role": "lead", "clearance": 2, "teams": [team.id]}
        )
        self.assertEqual(response.status_code, 200, response.content)
        newhire.refresh_from_db()
        self.assertEqual((newhire.role, newhire.clearance), (Role.LEAD, Clearance.L2))
        self.assertEqual(list(newhire.teams.all()), [team])
        self.assertTrue(AuditLog.objects.filter(action="user.update", target_id=str(newhire.id), allowed=True).exists())

    def test_officer_cannot_change_self(self):
        officer = self.users["officer"]
        response = self.send("officer", "patch", f"/api/admin/users/{officer.id}/", {"clearance": 3})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(AuditLog.objects.filter(action="user.update", allowed=False).exists())

    def test_validation(self):
        newhire = self.users["newhire"]
        url = f"/api/admin/users/{newhire.id}/"
        self.assertIn("clearance", self.send("officer", "patch", url, {"clearance": 9}).json())
        self.assertIn("role", self.send("officer", "patch", url, {"role": "admin"}).json())
        self.assertIn("teams", self.send("officer", "patch", url, {"teams": [99999]}).json())
        self.assertEqual(self.send("officer", "patch", "/api/admin/users/99999/", {}).status_code, 404)


class AuditLogTests(DemoWorldTestCase):
    def setUp(self):
        self.get("eng_sw", "/api/admin/users/")  # role.denied by eng_sw
        loop = Document.objects.get(title="Sensor Framework Overview")
        self.get("eng_sw", f"/api/documents/{loop.id}/")  # doc.view allowed

    def test_filters(self):
        data = self.get("chief", "/api/admin/audit/?actor=eng_sw").json()
        self.assertEqual(data["count"], 2)
        self.assertIn("doc.view", data["actions"])
        denied = self.get("chief", "/api/admin/audit/?allowed=false").json()["results"]
        self.assertTrue(denied)
        self.assertTrue(all(not r["allowed"] for r in denied))
        views = self.get("chief", "/api/admin/audit/?action=doc.view").json()["results"]
        self.assertEqual({r["action"] for r in views}, {"doc.view"})
        today = timezone.localdate().isoformat()
        dated = self.get("chief", f"/api/admin/audit/?from={today}&to={today}&actor=eng_sw").json()
        self.assertEqual(dated["count"], 2)
        self.assertEqual(self.get("chief", "/api/admin/audit/?from=2000-01-01&to=2000-01-02").json()["count"], 0)
        for bad in ("allowed=maybe", "from=12/01/2026", "page=0", "from=2026-12-02&to=2026-12-01"):
            with self.subTest(bad=bad):
                self.assertEqual(self.get("chief", f"/api/admin/audit/?{bad}").status_code, 400)

    def test_pagination(self):
        for _ in range(60):
            AuditLog.record(self.users["eng_ee"], "doc.view", target_type="Document", target_id=1)
        first = self.get("chief", "/api/admin/audit/?actor=eng_ee").json()
        self.assertEqual((first["count"], first["pages"], len(first["results"])), (60, 2, 50))
        last = self.get("chief", "/api/admin/audit/?actor=eng_ee&page=9").json()
        self.assertEqual((last["page"], len(last["results"])), (2, 10))

    def test_csv_export_matches_filters_and_escapes_formulas(self):
        AuditLog.record(None, "=HYPERLINK(1)", allowed=False, target_type="+evil", target_id="@x")
        response = self.get("chief", "/api/admin/audit/export.csv?allowed=false")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("attachment;", response["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(b"".join(response.streaming_content).decode())))
        self.assertEqual(rows[0][:3], ["time_utc", "actor", "action"])
        self.assertTrue(all(row[5] == "denied" for row in rows[1:]))
        evil = next(row for row in rows if "HYPERLINK" in row[2])
        self.assertEqual(evil[2:5], ["'=HYPERLINK(1)", "'+evil", "'@x"])
        self.assertTrue(AuditLog.objects.filter(action="audit.export", actor=self.users["chief"]).exists())


class StatsTests(DemoWorldTestCase):
    def test_account_counts(self):
        data = self.get("chief", "/api/admin/stats/").json()
        accounts = data["accounts"]
        self.assertEqual(accounts["total"], len(self.users))
        self.assertEqual(sum(r["count"] for r in accounts["by_role"]), accounts["total"])
        self.assertEqual(sum(c["count"] for c in accounts["by_clearance"]), accounts["total"])
        roles = {r["value"]: r["count"] for r in accounts["by_role"]}
        self.assertEqual(roles["security_officer"], 2)
        self.assertEqual(roles["lead"], 3)

    def test_shared_test_logins_cannot_see_metrics_or_change_chief(self):
        for path in ("/api/admin/stats/", "/api/admin/audit/", "/api/admin/audit/export.csv"):
            with self.subTest(path=path):
                self.assertEqual(self.get("officer", path).status_code, 403)
                self.assertEqual(self.get("chief", path).status_code, 200)
        self.assertFalse(self.get("officer", "/api/me/").json()["can_view_metrics"])
        self.assertTrue(self.get("chief", "/api/me/").json()["can_view_metrics"])
        chief = self.users["chief"]
        response = self.send("officer", "patch", f"/api/admin/users/{chief.id}/", {"clearance": 0})
        self.assertEqual(response.status_code, 403)
        chief.refresh_from_db()
        self.assertEqual(chief.clearance, 3)
        # The shared officer still manages everyone else.
        newhire = self.users["newhire"]
        response = self.send("officer", "patch", f"/api/admin/users/{newhire.id}/", {"clearance": 1})
        self.assertEqual(response.status_code, 200)

    def test_test_logins_are_listed_with_browser_and_failed_tries(self):
        chrome = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"
        self.client.post(
            "/api/auth/login/", {"username": "lead_all", "password": "wrong"},
            content_type="application/json", HTTP_USER_AGENT=chrome,
        )
        self.client.post(
            "/api/auth/login/", {"username": "eng_ee", "password": "wrong"}, content_type="application/json"
        )
        AuditLog.record(self.users["officer"], "auth.login", target=self.users["officer"])
        AuditLog.record(self.users["eng_sw"], "auth.login", target=self.users["eng_sw"])
        tracked = self.get("chief", "/api/admin/stats/").json()["tracked"]
        self.assertEqual(tracked["accounts"], ["officer", "lead_all"])
        rows = [(e["username"], e["allowed"]) for e in tracked["events"]]
        self.assertEqual(rows, [("officer", True), ("lead_all", False)])  # newest first; others left out
        self.assertEqual(tracked["events"][1]["browser"], "Chrome on Windows")
        self.assertEqual(tracked["events"][1]["location"], "")  # local address: no lookup
        # A failed try names the account only for test logins.
        self.assertFalse(AuditLog.objects.filter(action="auth.login", target_id="eng_ee").exists())
        audit = self.get("chief", "/api/admin/audit/?action=auth.login").json()["results"]
        self.assertEqual(sum(e["tracked"] for e in audit), 2)

    def test_sign_ins_failures_and_sign_ups_per_day(self):
        response = self.client.post(
            "/api/auth/login/", {"username": "eng_ee", "password": "wrong"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)
        AuditLog.record(self.users["eng_sw"], "auth.login", target=self.users["eng_sw"])
        AuditLog.record(self.users["eng_sw"], "auth.login", target=self.users["eng_sw"])
        AuditLog.record(self.users["newhire"], "auth.register", target=self.users["newhire"])
        data = self.get("chief", "/api/admin/stats/?days=7").json()
        activity = data["activity"]
        self.assertEqual(len(activity["daily"]), 7)
        self.assertEqual(activity["daily"][0]["date"], timezone.now().date().isoformat())  # newest first
        self.assertEqual(
            (activity["logins"], activity["failed_logins"], activity["registrations"], activity["unique_users"]),
            (2, 1, 1, 1),
        )
        self.assertEqual(activity["daily"][0]["failed"], 1)
        self.assertEqual(data["recent"][0]["username"], "newhire")

    def test_old_events_fall_outside_the_window(self):
        AuditLog.record(self.users["eng_sw"], "auth.login", target=self.users["eng_sw"])
        # Audit rows are append-only, so move the clock forward instead of backdating the row.
        with mock.patch("core.admin_views.timezone.now", return_value=timezone.now() + timedelta(days=8)):
            data = self.get("chief", "/api/admin/stats/?days=7").json()
        self.assertEqual(data["activity"]["logins"], 0)

    def test_bad_window(self):
        self.assertEqual(self.get("chief", "/api/admin/stats/?days=5").status_code, 400)
