from django.test import SimpleTestCase, override_settings


class DeploymentRouteTests(SimpleTestCase):
    @override_settings(FITPASS_COMPONENT="accounts")
    def test_accounts_does_not_execute_feature_routes(self):
        for component in ("attendance", "reports", "issues"):
            with self.subTest(component=component):
                path = f"/workspace/{component}/"
                self.assertEqual(self.client.get(path).status_code, 404)
                self.assertEqual(self.client.post(path).status_code, 404)

    @override_settings(FITPASS_COMPONENT="attendance")
    def test_attendance_exposes_its_routes_and_rejects_other_workspaces(self):
        self.assertEqual(self.client.get("/healthz").status_code, 200)
        self.assertEqual(self.client.get("/workspace/reports/").status_code, 404)
        self.assertEqual(self.client.get("/workspace/attendance/occupancy/").status_code, 401)
