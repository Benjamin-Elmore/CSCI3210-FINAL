from datetime import timedelta
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from core.models import AuditLog, Clearance, Project, ReadIn, Role, Team, User
from core.permissions import IsLead, IsLeadOrSecurityOfficer, IsSecurityOfficer

GOOD_PASSWORD = "Tangent-Orbit-42"


class AuthTestCase(TestCase):
    def setUp(self):
        cache.clear()  # throttle counters live in the cache

    def post(self, url, data, client=None):
        return (client or self.client).post(url, data, content_type="application/json")


class RegisterTests(AuthTestCase):
    def test_register_creates_l0_engineer_and_logs_in(self):
        response = self.post("/api/auth/register/", {"username": "new_eng", "password": GOOD_PASSWORD})
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(username="new_eng")
        self.assertEqual((user.role, user.clearance), (Role.ENGINEER, Clearance.L0))
        self.assertNotEqual(user.password, GOOD_PASSWORD)
        self.assertTrue(user.check_password(GOOD_PASSWORD))
        self.assertEqual(response.json()["read_ins"], [])
        self.assertEqual(self.client.get("/api/me/").json()["username"], "new_eng")
        self.assertTrue(AuditLog.objects.filter(action="auth.register", actor=user).exists())

    def test_register_ignores_role_and_clearance_in_the_request(self):
        self.post(
            "/api/auth/register/",
            {"username": "sneaky", "password": GOOD_PASSWORD, "role": "security_officer", "clearance": 3},
        )
        user = User.objects.get(username="sneaky")
        self.assertEqual((user.role, user.clearance), (Role.ENGINEER, Clearance.L0))

    def test_register_validation(self):
        User.objects.create_user("taken", password=GOOD_PASSWORD)
        cases = [
            ({"username": "TAKEN", "password": GOOD_PASSWORD}, "username"),
            ({"username": "a", "password": GOOD_PASSWORD}, "username"),
            ({"username": "has space", "password": GOOD_PASSWORD}, "username"),
            ({"username": "okname", "password": "password"}, "password"),
            ({"username": "okname", "password": "12345678901"}, "password"),
            ({"username": "okname", "password": "short"}, "password"),
            ({"username": "okname"}, "password"),
        ]
        for data, field in cases:
            with self.subTest(data=data):
                cache.clear()
                response = self.post("/api/auth/register/", data)
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
        self.assertFalse(User.objects.filter(username="okname").exists())

    @override_settings(DEBUG=False)
    def test_demo_passwords_cannot_be_chosen_in_production(self):
        response = self.post("/api/auth/register/", {"username": "copycat", "password": "Demo-Eng-2"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.json())


class LoginLogoutTests(AuthTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("eng", password=GOOD_PASSWORD)

    def test_login_sets_httponly_lax_session_cookie(self):
        response = self.post("/api/auth/login/", {"username": "eng", "password": GOOD_PASSWORD})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "eng")
        cookie = response.cookies["sessionid"]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertTrue(AuditLog.objects.filter(action="auth.login", actor=self.user, allowed=True).exists())

    def test_failed_logins_share_one_generic_message_and_are_audited(self):
        self.user.is_active = False
        self.user.save()
        User.objects.create_user("other", password=GOOD_PASSWORD)
        attempts = [("eng", GOOD_PASSWORD), ("other", "wrong-password"), ("nobody", GOOD_PASSWORD)]
        bodies = []
        for username, password in attempts:
            response = self.post("/api/auth/login/", {"username": username, "password": password})
            self.assertEqual(response.status_code, 400)
            bodies.append(response.json())
        self.assertEqual(bodies, [{"detail": "Invalid username or password."}] * 3)
        self.assertEqual(AuditLog.objects.filter(action="auth.login", allowed=False).count(), 3)

    def test_demo_passwords_only_work_with_debug_on(self):
        User.objects.create_user("demo", password="Demo-Eng-2")
        with override_settings(DEBUG=False):
            response = self.post("/api/auth/login/", {"username": "demo", "password": "Demo-Eng-2"})
            self.assertEqual(response.status_code, 400)
        with override_settings(DEBUG=True):
            response = self.post("/api/auth/login/", {"username": "demo", "password": "Demo-Eng-2"})
            self.assertEqual(response.status_code, 200)

    def test_login_is_throttled_to_five_a_minute(self):
        codes = [self.post("/api/auth/login/", {"username": "eng", "password": "nope"}).status_code for _ in range(6)]
        self.assertEqual(codes, [400] * 5 + [429])

    def test_a_forged_forwarded_for_header_does_not_reset_the_limit(self):
        codes = [
            self.client.post(
                "/api/auth/login/", {"username": "eng", "password": "nope"}, content_type="application/json",
                HTTP_X_FORWARDED_FOR=f"10.0.0.{i}",
            ).status_code
            for i in range(6)
        ]
        self.assertEqual(codes[-1], 429)

    def test_audit_ip_is_the_last_proxy_hop_when_one_proxy_is_trusted(self):
        rf = dict(REST_FRAMEWORK={**settings.REST_FRAMEWORK, "NUM_PROXIES": 1})
        with override_settings(**rf):
            self.client.post(
                "/api/auth/login/", {"username": "eng", "password": "nope"}, content_type="application/json",
                HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.9",
            )
        self.assertEqual(AuditLog.objects.get(action="auth.login").ip, "203.0.113.9")

    def test_logout_flushes_session_and_clears_cookie(self):
        self.post("/api/auth/login/", {"username": "eng", "password": GOOD_PASSWORD})
        response = self.client.post("/api/auth/logout/")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.cookies["sessionid"].value, "")
        self.assertEqual(self.client.get("/api/me/").status_code, 403)
        logout_entry = AuditLog.objects.get(action="auth.logout", actor=self.user)
        self.assertEqual(logout_entry.target_type, "User")

    def test_login_and_logout_need_a_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        data = {"username": "eng", "password": GOOD_PASSWORD}
        self.assertEqual(self.post("/api/auth/login/", data, client).status_code, 403)
        self.assertEqual(client.get("/api/auth/session/").json(), {"user": None})
        token = client.cookies["csrftoken"].value
        response = client.post("/api/auth/login/", data, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.post("/api/auth/logout/", {}, client).status_code, 403)
        token = client.cookies["csrftoken"].value  # rotated on login
        response = client.post("/api/auth/logout/", {}, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 204)


class ProfileTests(AuthTestCase):
    def setUp(self):
        super().setUp()
        self.user = User.objects.create_user("eng", password=GOOD_PASSWORD, clearance=Clearance.L2)
        self.client.force_login(self.user)

    def test_me_needs_login(self):
        self.assertEqual(Client().get("/api/me/").status_code, 403)

    def test_session_reports_the_signed_in_user(self):
        self.assertEqual(self.client.get("/api/auth/session/").json()["user"]["username"], "eng")

    def test_bio_is_editable_but_role_and_clearance_are_not(self):
        response = self.client.patch(
            "/api/me/",
            {"bio": "Avionics.", "role": "security_officer", "clearance": 3, "username": "boss"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.bio, "Avionics.")
        self.assertEqual((self.user.username, self.user.role, self.user.clearance), ("eng", Role.ENGINEER, 2))
        self.assertTrue(AuditLog.objects.filter(action="profile.update").exists())

    def test_bio_length_is_limited(self):
        response = self.client.patch("/api/me/", {"bio": "x" * 501}, content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_profile_lists_only_active_read_ins_and_teams(self):
        projects = [Project.objects.create(code=code, name=code) for code in ("AAA", "BBB", "CCC", "DDD")]
        past = timezone.now() - timedelta(days=1)
        common = dict(user=self.user, requested_by=self.user)
        ReadIn.objects.create(project=projects[0], status="active", **common)
        ReadIn.objects.create(project=projects[1], status="active", expires_at=past, **common)
        ReadIn.objects.create(project=projects[2], status="revoked", **common)
        ReadIn.objects.create(project=projects[3], status="requested", **common)
        Team.objects.create(project=projects[0], discipline="SW").members.add(self.user)
        data = self.client.get("/api/me/").json()
        self.assertEqual([r["project_code"] for r in data["read_ins"]], ["AAA"])
        self.assertEqual(data["teams"], ["AAA-SW"])
        self.assertEqual(data["clearance_label"], "L2 Restricted")


class RolePermissionTests(TestCase):
    def check(self, permission, role, authenticated=True):
        if authenticated:
            user, _ = User.objects.get_or_create(username=f"gate_{role}", defaults={"role": role})
        else:
            user = AnonymousUser()
        request = SimpleNamespace(user=user, path="/api/gate-test/", META={})
        return permission().has_permission(request, None)

    def test_role_gates(self):
        expected = {
            IsLead: {Role.ENGINEER: False, Role.LEAD: True, Role.SECURITY_OFFICER: False},
            IsSecurityOfficer: {Role.ENGINEER: False, Role.LEAD: False, Role.SECURITY_OFFICER: True},
            IsLeadOrSecurityOfficer: {Role.ENGINEER: False, Role.LEAD: True, Role.SECURITY_OFFICER: True},
        }
        for permission, by_role in expected.items():
            for role, allowed in by_role.items():
                with self.subTest(permission=permission.__name__, role=role):
                    self.assertEqual(self.check(permission, role), allowed)
                    self.assertFalse(self.check(permission, role, authenticated=False))
