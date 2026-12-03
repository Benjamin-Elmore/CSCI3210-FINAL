from django.test import TestCase, override_settings


class SpaShellTests(TestCase):
    def test_root_serves_spa_with_csrf_cookie(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<div id="root"></div>', html=False)
        self.assertIn("csrftoken", response.cookies)

    def test_client_routes_serve_spa(self):
        response = self.client.get("/documents/42")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="root"')

    def test_security_headers(self):
        response = self.client.get("/")
        csp = response.headers["Content-Security-Policy"]
        self.assertIn("default-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")

    def test_no_analytics_script_without_website_id(self):
        self.assertNotContains(self.client.get("/"), "umami")

    @override_settings(UMAMI_WEBSITE_ID="abc-123", UMAMI_SCRIPT_URL="https://cloud.umami.is/script.js")
    def test_umami_script_added_when_configured(self):
        self.assertContains(
            self.client.get("/"),
            '<script defer src="https://cloud.umami.is/script.js" data-website-id="abc-123"></script>',
        )


class ApiRoutingTests(TestCase):
    def test_health(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_unknown_api_path_is_json_404_not_spa(self):
        response = self.client.get("/api/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Content-Type"], "application/json")
