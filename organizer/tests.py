from django.test import TestCase, LiveServerTestCase
import urllib.request


class FrontendServingTests(TestCase):
    def test_homepage_serves_html(self):
        response = self.client.get('/', HTTP_HOST='127.0.0.1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get('Content-Type'), 'text/html')

    def test_css_assets_serve_successfully(self):
        response = self.client.get('/css/variables.css', HTTP_HOST='127.0.0.1')
        self.assertEqual(response.status_code, 200)

    def test_js_assets_serve_successfully(self):
        response = self.client.get('/js/app.js', HTTP_HOST='127.0.0.1')
        self.assertEqual(response.status_code, 200)


class FrontendLiveServerTests(LiveServerTestCase):
    def test_real_http_request(self):
        with urllib.request.urlopen(self.live_server_url + '/') as response:
            self.assertEqual(response.status, 200)
            content = response.read().decode('utf-8')
            self.assertIn('<title>DigitalVault - Personal Digital Content Organizer</title>', content)
