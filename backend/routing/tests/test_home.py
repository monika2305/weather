"""The backend's main address links to the app instead of showing a 404."""
from django.test import SimpleTestCase


class HomePageTests(SimpleTestCase):
    def test_home_links_to_the_app(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'href="http://localhost:5173"')
