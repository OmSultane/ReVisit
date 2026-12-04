from django.test import TestCase, LiveServerTestCase
from django.test.client import MULTIPART_CONTENT
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.authtoken.models import Token
from organizer.models import Content, Category, Tag, UserProfile, Task
from datetime import date, timedelta
import urllib.request
import json
import io
from PIL import Image


class FrontendServingTests(TestCase):
    def test_homepage_serves_html(self):
        response = self.client.get('/', HTTP_HOST='127.0.0.1')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get('Content-Type'), 'text/html')
        content = b''.join(response.streaming_content).decode('utf-8') if response.streaming else response.content.decode('utf-8')
        self.assertIn('id="loginView"', content)
        self.assertIn('id="signupView"', content)
        self.assertIn('id="loginForm"', content)
        self.assertIn('id="signupForm"', content)

    def test_css_assets_serve_successfully(self):
        response = self.client.get('/css/variables.css', HTTP_HOST='127.0.0.1')
        self.assertEqual(response.status_code, 200)
        response_comp = self.client.get('/css/components.css', HTTP_HOST='127.0.0.1')
        self.assertEqual(response_comp.status_code, 200)

    def test_js_assets_serve_successfully(self):
        response_data_js = self.client.get('/js/data.js', HTTP_HOST='127.0.0.1')
        self.assertEqual(response_data_js.status_code, 200)
        response_app_js = self.client.get('/js/app.js', HTTP_HOST='127.0.0.1')
        self.assertEqual(response_app_js.status_code, 200)

    def test_csrf_endpoint(self):
        response = self.client.get('/api/auth/csrf/', HTTP_HOST='127.0.0.1')
        self.assertEqual(response.status_code, 200)
        self.assertIn('csrfToken', response.json())

    def test_admin_static_assets_serve_successfully(self):
        login_res = self.client.get('/admin/login/', HTTP_HOST='127.0.0.1')
        self.assertEqual(login_res.status_code, 200)
        css_res = self.client.get('/static/admin/css/base.css', HTTP_HOST='127.0.0.1')
        self.assertEqual(css_res.status_code, 200)
        dark_res = self.client.get('/static/admin/css/dark_mode.css', HTTP_HOST='127.0.0.1')
        self.assertEqual(dark_res.status_code, 200)
        js_res = self.client.get('/static/admin/js/theme.js', HTTP_HOST='127.0.0.1')
        self.assertEqual(js_res.status_code, 200)


class DatabaseAndAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='testom', email='testom@example.com', password='password123')
        self.token = Token.objects.create(user=self.user)
        self.auth_headers = {'HTTP_AUTHORIZATION': f'Token {self.token.key}', 'HTTP_HOST': '127.0.0.1'}

    def test_session_endpoint_ensures_user_and_categories(self):
        # Authenticated session request
        response = self.client.get('/api/auth/session/', **self.auth_headers)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('token', data)
        self.assertTrue(Category.objects.filter(user=self.user).exists())

        # Unauthenticated session request should return 401
        unauth_res = self.client.get('/api/auth/session/', HTTP_HOST='127.0.0.1')
        self.assertEqual(unauth_res.status_code, 401)


class UserAuthenticationAndDataIsolationTests(TestCase):
    def setUp(self):
        self.user_a_data = {
            'full_name': 'Alice UserA',
            'username': 'alice',
            'email': 'alice@example.com',
            'password': 'SecurePassword123!',
            'confirm_password': 'SecurePassword123!'
        }
        self.user_b_data = {
            'full_name': 'Bob UserB',
            'username': 'bob',
            'email': 'bob@example.com',
            'password': 'AnotherPassword456!',
            'confirm_password': 'AnotherPassword456!'
        }

    def test_complete_authentication_and_data_isolation_flow(self):
        """
        End-to-end multi-user test:
        1. Register User A
        2. Verify passwords are encrypted & never returned
        3. Log in as User A with session & cookie
        4. User A creates content & category
        5. Verify User A sees User A data
        6. User A logs out -> unauthenticated requests rejected
        7. Register and log in User B
        8. Verify User B sees 0 of User A's content
        9. User B creates content
        10. User B attempts unauthorized access to User A's item (GET, PATCH, DELETE) -> 404
        11. User B logs out
        12. User A logs back in -> User A records remain untouched
        """
        # --- Step 1: Register User A ---
        res_reg_a = self.client.post(
            '/api/auth/register/',
            data=json.dumps(self.user_a_data),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_reg_a.status_code, 201)
        data_a = res_reg_a.json()
        self.assertEqual(data_a['username'], 'alice')
        self.assertEqual(data_a['email'], 'alice@example.com')
        self.assertNotIn('password', data_a)
        self.assertNotIn('password', data_a.get('user', {}))

        # Verify password is not plaintext in database
        alice_user = User.objects.get(username='alice')
        self.assertTrue(alice_user.check_password('SecurePassword123!'))
        self.assertNotEqual(alice_user.password, 'SecurePassword123!')
        self.assertTrue(alice_user.password.startswith('pbkdf2_'))

        # Verify session is established on registration
        self.assertEqual(int(self.client.session['_auth_user_id']), alice_user.id)

        # --- Step 2: Log in as User A via email as identifier ---
        self.client.logout()
        res_login_email = self.client.post(
            '/api/auth/login/',
            data=json.dumps({'identifier': 'alice@example.com', 'password': 'SecurePassword123!'}),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_login_email.status_code, 200)
        self.assertEqual(int(self.client.session['_auth_user_id']), alice_user.id)

        # Verify GET /api/auth/me/ works with session
        res_me_a = self.client.get('/api/auth/me/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_me_a.status_code, 200)
        self.assertEqual(res_me_a.json()['username'], 'alice')

        # --- Step 3: User A creates category and two content items ---
        res_cat = self.client.post(
            '/api/categories/',
            data=json.dumps({
                'name': 'Alice Private Category',
                'description': 'Private notes for Alice'
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_cat.status_code, 201)
        alice_cat_id = res_cat.json()['id']

        # Add item 1 with uploaded PDF
        alice_pdf = SimpleUploadedFile("alice_secret.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF", content_type="application/pdf")
        res_item1 = self.client.post(
            '/api/content/',
            data={
                'title': 'Alice First Secret Document',
                'type': 'document',
                'category': 'Alice Private Category',
                'category_id': alice_cat_id,
                'description': 'Top secret document of Alice',
                'is_favorite': 'true',
                'file': alice_pdf
            },
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_item1.status_code, 201)
        alice_item1_id = res_item1.json()['id']

        # Add item 2
        res_item2 = self.client.post(
            '/api/content/',
            data=json.dumps({
                'title': 'Alice Second Note',
                'type': 'note',
                'note_body': 'Important personal thoughts',
                'is_favorite': False
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_item2.status_code, 201)
        alice_item2_id = res_item2.json()['id']

        # Verify User A sees 2 items
        res_a_items = self.client.get('/api/content/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_a_items.status_code, 200)
        self.assertEqual(len(res_a_items.json()), 2)

        # Verify User A dashboard
        res_dash_a = self.client.get('/api/dashboard/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_dash_a.status_code, 200)
        self.assertEqual(res_dash_a.json()['total'], 2)
        self.assertEqual(res_dash_a.json()['favorites'], 1)

        # --- Step 4: Logout User A ---
        res_logout_a = self.client.post('/api/auth/logout/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_logout_a.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

        # Verify protected endpoints reject unauthenticated requests
        res_unauth_content = self.client.get('/api/content/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_unauth_content.status_code, 401)

        res_unauth_me = self.client.get('/api/auth/me/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_unauth_me.status_code, 401)

        # --- Step 5: Register and Log in as User B ---
        res_reg_b = self.client.post(
            '/api/auth/register/',
            data=json.dumps(self.user_b_data),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_reg_b.status_code, 201)
        bob_user = User.objects.get(username='bob')
        self.assertEqual(int(self.client.session['_auth_user_id']), bob_user.id)

        # --- Step 6: Verify User B cannot see User A's private content, categories, or favorites ---
        res_b_items = self.client.get('/api/content/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_b_items.status_code, 200)
        self.assertEqual(len(res_b_items.json()), 0, "User B must not see any of User A's items")

        res_b_cats = self.client.get('/api/categories/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_b_cats.status_code, 200)
        bob_cat_names = [c['name'] for c in res_b_cats.json()]
        self.assertNotIn('Alice Private Category', bob_cat_names, "User B must not see User A's custom category")

        res_b_dash = self.client.get('/api/dashboard/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_b_dash.status_code, 200)
        self.assertEqual(res_b_dash.json()['total'], 0)
        self.assertEqual(res_b_dash.json()['favorites'], 0)

        # --- Step 7: User B adds content ---
        res_b_create = self.client.post(
            '/api/content/',
            data=json.dumps({
                'title': "Bob's Public Reference",
                'type': 'link',
                'url': 'https://docs.djangoproject.com',
                'description': 'Django official docs'
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_b_create.status_code, 201)
        bob_item_id = res_b_create.json()['id']

        # User B content list has exactly 1 item
        res_b_items_after = self.client.get('/api/content/', HTTP_HOST='127.0.0.1')
        self.assertEqual(len(res_b_items_after.json()), 1)
        self.assertEqual(res_b_items_after.json()[0]['id'], bob_item_id)

        # --- Step 8: User B attempts to access, update, or delete User A's item ---
        # GET Alice item by ID
        res_steal_get = self.client.get(f'/api/content/{alice_item1_id}/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_steal_get.status_code, 404, "Accessing another user's item must return 404")

        # PATCH Alice item by ID
        res_steal_patch = self.client.patch(
            f'/api/content/{alice_item1_id}/',
            data=json.dumps({'title': 'Hacked Title'}),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_steal_patch.status_code, 404, "Modifying another user's item must return 404")

        # DELETE Alice item by ID
        res_steal_delete = self.client.delete(f'/api/content/{alice_item1_id}/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_steal_delete.status_code, 404, "Deleting another user's item must return 404")

        # GET Alice protected file and download
        res_steal_file = self.client.get(f'/api/content/{alice_item1_id}/file/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_steal_file.status_code, 404, "Accessing another user's file must return 404")
        res_steal_download = self.client.get(f'/api/content/{alice_item1_id}/download/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_steal_download.status_code, 404, "Downloading another user's file must return 404")

        # --- Step 9: User B logs out ---
        self.client.post('/api/auth/logout/', HTTP_HOST='127.0.0.1')

        # --- Step 10: Log back in as User A and verify Alice's items are intact ---
        res_login_a = self.client.post(
            '/api/auth/login/',
            data=json.dumps({'identifier': 'alice', 'password': 'SecurePassword123!'}),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_login_a.status_code, 200)

        res_a_verify = self.client.get('/api/content/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_a_verify.status_code, 200)
        alice_items = res_a_verify.json()
        self.assertEqual(len(alice_items), 2)
        alice_titles = [i['title'] for i in alice_items]
        self.assertIn('Alice First Secret Document', alice_titles)
        self.assertIn('Alice Second Note', alice_titles)
        self.assertNotIn("Bob's Public Reference", alice_titles)

    def test_registration_validation_errors(self):
        # 1. Existing user
        User.objects.create_user(username='existinguser', email='exists@example.com', password='Password123!')

        # Duplicate username
        res1 = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'username': 'existinguser',
                'email': 'different@example.com',
                'password': 'Password123!',
                'confirm_password': 'Password123!'
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res1.status_code, 400)
        self.assertIn('username', res1.json())

        # Duplicate email
        res2 = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'username': 'differentuser',
                'email': 'exists@example.com',
                'password': 'Password123!',
                'confirm_password': 'Password123!'
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res2.status_code, 400)
        self.assertIn('email', res2.json())

        # Password mismatch
        res3 = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'username': 'mismatchuser',
                'email': 'mismatch@example.com',
                'password': 'Password123!',
                'confirm_password': 'DifferentPassword456!'
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res3.status_code, 400)
        self.assertIn('confirm_password', res3.json())

        # Short password (<8 characters)
        res4 = self.client.post(
            '/api/auth/register/',
            data=json.dumps({
                'username': 'shortpassuser',
                'email': 'short@example.com',
                'password': 'short',
                'confirm_password': 'short'
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res4.status_code, 400)
        self.assertIn('password', res4.json())

    def test_login_invalid_credentials_rejected_without_account_leak(self):
        res = self.client.post(
            '/api/auth/login/',
            data=json.dumps({'identifier': 'nonexistent_user', 'password': 'WrongPassword123!'}),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json()['error'], 'Invalid username/email or password.')


class FileUploadAndManagementTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='tester', email='tester@example.com', password='Password123!')
        self.token = Token.objects.create(user=self.user)
        self.client.login(username='tester', password='Password123!')
        self.category = Category.objects.create(user=self.user, name='Design', slug='design')

    def _create_sample_png(self, name='test_image.png'):
        buf = io.BytesIO()
        img = Image.new('RGB', (100, 100), color=(73, 109, 137))
        img.save(buf, format='PNG')
        buf.seek(0)
        return SimpleUploadedFile(name, buf.read(), content_type='image/png')

    def _create_sample_pdf(self, name='test_doc.pdf'):
        pdf_content = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
        return SimpleUploadedFile(name, pdf_content, content_type='application/pdf')

    def _create_sample_mp4(self, name='test_video.mp4'):
        mp4_content = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00isommp42\x00\x00\x00\x08free"
        return SimpleUploadedFile(name, mp4_content, content_type='video/mp4')

    def test_upload_image_success_and_inline_serving(self):
        png = self._create_sample_png('diagram.png')
        res = self.client.post(
            '/api/content/',
            data={
                'title': 'System Architecture Diagram',
                'type': 'image',
                'category': 'Design',
                'description': 'High-level cloud diagram',
                'tags': 'architecture,diagram,cloud',
                'file': png
            },
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data['title'], 'System Architecture Diagram')
        self.assertEqual(data['type'], 'image')
        self.assertEqual(data['file_type'], 'image/png')
        self.assertTrue(data['file_size'] > 0)
        self.assertIn('/api/content/', data['file_url'])
        self.assertIn('/file/', data['file_url'])

        item_id = data['id']
        # View inline file
        res_file = self.client.get(f'/api/content/{item_id}/file/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_file.status_code, 200)
        self.assertEqual(res_file.headers.get('Content-Type'), 'image/png')
        self.assertIn('inline', res_file.headers.get('Content-Disposition', ''))

        # Download attachment file
        res_dl = self.client.get(f'/api/content/{item_id}/download/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_dl.status_code, 200)
        self.assertIn('attachment', res_dl.headers.get('Content-Disposition', ''))

    def test_upload_document_success(self):
        pdf = self._create_sample_pdf('specification.pdf')
        res = self.client.post(
            '/api/content/',
            data={
                'title': 'Project Specification',
                'type': 'document',
                'category': 'Design',
                'file': pdf
            },
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data['file_type'], 'application/pdf')
        self.assertEqual(data['fileData']['name'], 'specification.pdf')

    def test_upload_video_with_partial_content_range(self):
        mp4 = self._create_sample_mp4('demo.mp4')
        res = self.client.post(
            '/api/content/',
            data={
                'title': 'Demo Walkthrough',
                'type': 'video',
                'category': 'Design',
                'file': mp4
            },
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 201)
        item_id = res.json()['id']

        # Normal view file
        res_view = self.client.get(f'/api/content/{item_id}/file/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_view.status_code, 200)
        self.assertEqual(res_view.headers.get('Accept-Ranges'), 'bytes')

        # Byte range request for HTML5 video seeking
        res_range = self.client.get(
            f'/api/content/{item_id}/file/',
            HTTP_RANGE='bytes=0-15',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_range.status_code, 206)
        self.assertIn('bytes 0-15/', res_range.headers.get('Content-Range', ''))

    def test_create_note_without_file(self):
        res = self.client.post(
            '/api/content/',
            data=json.dumps({
                'title': 'Meeting Notes',
                'type': 'note',
                'category': 'Design',
                'note_body': 'Action items from sprint planning.'
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertIsNone(data.get('file'))
        self.assertIsNone(data.get('file_url'))

    def test_create_link_without_file(self):
        res = self.client.post(
            '/api/content/',
            data=json.dumps({
                'title': 'Django Documentation',
                'type': 'link',
                'category': 'Design',
                'url': 'https://docs.djangoproject.com/en/stable/'
            }),
            content_type='application/json',
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data['url'], 'https://docs.djangoproject.com/en/stable/')

    def test_invalid_file_extension_rejected(self):
        fake_exe = SimpleUploadedFile('malicious.exe', b'MZ\x90\x00This is a binary executable', content_type='application/x-dosexec')
        res = self.client.post(
            '/api/content/',
            data={
                'title': 'Bad File',
                'type': 'document',
                'category': 'Design',
                'file': fake_exe
            },
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn('file', res.json())

    def test_fake_image_magic_bytes_rejected(self):
        fake_png = SimpleUploadedFile('corrupt.png', b'This is plain text pretending to be png', content_type='image/png')
        res = self.client.post(
            '/api/content/',
            data={
                'title': 'Spoofed PNG',
                'type': 'image',
                'category': 'Design',
                'file': fake_png
            },
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 400)
        self.assertIn('file', res.json())

    def test_token_query_param_authentication(self):
        png = self._create_sample_png('icon.png')
        res = self.client.post(
            '/api/content/',
            data={'title': 'App Icon', 'type': 'image', 'category': 'Design', 'file': png},
            HTTP_HOST='127.0.0.1'
        )
        item_id = res.json()['id']

        # Logout session
        self.client.logout()

        # Unauthenticated request without token should be 401
        res_no_auth = self.client.get(f'/api/content/{item_id}/file/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_no_auth.status_code, 401)

        # Authenticated with ?token= query param
        res_token_auth = self.client.get(f'/api/content/{item_id}/file/?token={self.token.key}', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_token_auth.status_code, 200)
        self.assertEqual(res_token_auth.headers.get('Content-Type'), 'image/png')

    def test_file_replacement_and_safe_cleanup(self):
        # 1. Create with PDF
        doc1 = self._create_sample_pdf('initial.pdf')
        res = self.client.post(
            '/api/content/',
            data={'title': 'Draft v1', 'type': 'document', 'category': 'Design', 'file': doc1},
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res.status_code, 201)
        item_id = res.json()['id']

        item = Content.objects.get(id=item_id)
        original_file_path = item.file.path
        import os
        self.assertTrue(os.path.exists(original_file_path))

        # 2. Replace with updated document
        doc2 = self._create_sample_pdf('revised.pdf')
        data = self.client._encode_data({'file': doc2}, MULTIPART_CONTENT)
        res_patch = self.client.patch(
            f'/api/content/{item_id}/',
            data=data,
            content_type=MULTIPART_CONTENT,
            HTTP_HOST='127.0.0.1'
        )
        self.assertEqual(res_patch.status_code, 200)

        item.refresh_from_db()
        new_file_path = item.file.path
        self.assertNotEqual(original_file_path, new_file_path)
        self.assertTrue(os.path.exists(new_file_path))
        # Old file was safely cleaned up
        self.assertFalse(os.path.exists(original_file_path))

        # 3. Delete content item
        res_del = self.client.delete(f'/api/content/{item_id}/', HTTP_HOST='127.0.0.1')
        self.assertEqual(res_del.status_code, 204)
        # Deleted item's file was removed from storage
        self.assertFalse(os.path.exists(new_file_path))


class TaskManagementAndIsolationTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(username='alice_task', email='alice@task.com', password='Password123!')
        self.token_a = Token.objects.create(user=self.user_a)
        self.headers_a = {'HTTP_AUTHORIZATION': f'Token {self.token_a.key}', 'HTTP_HOST': '127.0.0.1'}

        self.user_b = User.objects.create_user(username='bob_task', email='bob@task.com', password='Password456!')
        self.token_b = Token.objects.create(user=self.user_b)
        self.headers_b = {'HTTP_AUTHORIZATION': f'Token {self.token_b.key}', 'HTTP_HOST': '127.0.0.1'}

    def test_create_task_with_required_fields_only(self):
        """Task creation with only required title defaults priority=medium, is_completed=False."""
        payload = {'title': 'Research Django Models'}
        response = self.client.post(
            '/api/tasks/',
            data=json.dumps(payload),
            content_type='application/json',
            **self.headers_a
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['title'], 'Research Django Models')
        self.assertEqual(data['priority'], 'medium')
        self.assertEqual(data['priority_label'], 'Medium Priority')
        self.assertFalse(data['is_completed'])
        self.assertIsNone(data['due_date'])
        self.assertEqual(data['description'], '')

        task = Task.objects.get(id=data['id'])
        self.assertEqual(task.user, self.user_a)
        self.assertEqual(task.title, 'Research Django Models')
        self.assertFalse(task.is_completed)

    def test_create_task_with_all_fields(self):
        """Create task with description, priority, and due date."""
        due = date.today() + timedelta(days=3)
        payload = {
            'title': 'Prepare presentation deck',
            'description': 'Finalize slide outline and speaker notes for Monday meeting',
            'due_date': str(due),
            'priority': 'high',
            'is_completed': False
        }
        response = self.client.post(
            '/api/tasks/',
            data=json.dumps(payload),
            content_type='application/json',
            **self.headers_a
        )
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['title'], payload['title'])
        self.assertEqual(data['description'], payload['description'])
        self.assertEqual(data['due_date'], str(due))
        self.assertEqual(data['priority'], 'high')
        self.assertEqual(data['priority_label'], 'High Priority')
        self.assertFalse(data['is_completed'])
        self.assertFalse(data['is_overdue'])

    def test_create_task_validation(self):
        """Title is required and priority must be valid choice."""
        # 1. Empty title should fail
        res_empty_title = self.client.post(
            '/api/tasks/',
            data=json.dumps({'title': '   '}),
            content_type='application/json',
            **self.headers_a
        )
        self.assertEqual(res_empty_title.status_code, 400)
        self.assertIn('title', res_empty_title.json())

        # 2. Invalid priority choice should fail
        res_bad_priority = self.client.post(
            '/api/tasks/',
            data=json.dumps({'title': 'Valid Title', 'priority': 'urgent'}),
            content_type='application/json',
            **self.headers_a
        )
        self.assertEqual(res_bad_priority.status_code, 400)
        self.assertIn('priority', res_bad_priority.json())

    def test_update_task(self):
        """Update task title, description, priority, and due date."""
        task = Task.objects.create(
            user=self.user_a,
            title='Initial Title',
            description='Initial Description',
            priority='low'
        )

        new_due = date.today() + timedelta(days=7)
        updates = {
            'title': 'Updated Title',
            'description': 'Updated Description',
            'priority': 'high',
            'due_date': str(new_due)
        }
        response = self.client.patch(
            f'/api/tasks/{task.id}/',
            data=json.dumps(updates),
            content_type='application/json',
            **self.headers_a
        )
        self.assertEqual(response.status_code, 200)

        task.refresh_from_db()
        self.assertEqual(task.title, 'Updated Title')
        self.assertEqual(task.description, 'Updated Description')
        self.assertEqual(task.priority, 'high')
        self.assertEqual(task.due_date, new_due)

    def test_toggle_task_completion(self):
        """Toggle completion status via dedicated endpoint and direct PATCH."""
        task = Task.objects.create(user=self.user_a, title='Complete me', is_completed=False)

        # 1. Toggle to True
        res_toggle1 = self.client.post(
            f'/api/tasks/{task.id}/toggle-complete/',
            **self.headers_a
        )
        self.assertEqual(res_toggle1.status_code, 200)
        self.assertTrue(res_toggle1.json()['is_completed'])
        task.refresh_from_db()
        self.assertTrue(task.is_completed)

        # 2. Toggle back to False
        res_toggle2 = self.client.post(
            f'/api/tasks/{task.id}/toggle-complete/',
            **self.headers_a
        )
        self.assertEqual(res_toggle2.status_code, 200)
        self.assertFalse(res_toggle2.json()['is_completed'])
        task.refresh_from_db()
        self.assertFalse(task.is_completed)

        # 3. Direct PATCH is_completed
        res_patch = self.client.patch(
            f'/api/tasks/{task.id}/',
            data=json.dumps({'is_completed': True}),
            content_type='application/json',
            **self.headers_a
        )
        self.assertEqual(res_patch.status_code, 200)
        task.refresh_from_db()
        self.assertTrue(task.is_completed)

    def test_delete_task(self):
        """Task deletion removes record from database."""
        task = Task.objects.create(user=self.user_a, title='Delete me')
        task_id = task.id

        response = self.client.delete(f'/api/tasks/{task_id}/', **self.headers_a)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Task.objects.filter(id=task_id).exists())

    def test_filter_and_sort_tasks(self):
        """Test task filtering by status, priority, search, and sorting."""
        today = date.today()
        # Task 1: pending, high, due today
        t1 = Task.objects.create(user=self.user_a, title='Alpha Urgent Report', priority='high', is_completed=False, due_date=today)
        # Task 2: pending, low, due tomorrow
        t2 = Task.objects.create(user=self.user_a, title='Beta Documentation', priority='low', is_completed=False, due_date=today + timedelta(days=1))
        # Task 3: completed, medium, no due date
        t3 = Task.objects.create(user=self.user_a, title='Gamma Setup Script', priority='medium', is_completed=True, due_date=None)
        # Task 4: pending, high, overdue yesterday
        t4 = Task.objects.create(user=self.user_a, title='Delta Bug Fix', priority='high', is_completed=False, due_date=today - timedelta(days=1))

        # Filter: Pending only
        res_pending = self.client.get('/api/tasks/?status=pending', **self.headers_a)
        self.assertEqual(res_pending.status_code, 200)
        pending_ids = [t['id'] for t in res_pending.json()]
        self.assertEqual(len(pending_ids), 3)
        self.assertNotIn(t3.id, pending_ids)

        # Filter: Completed only
        res_completed = self.client.get('/api/tasks/?status=completed', **self.headers_a)
        self.assertEqual(res_completed.status_code, 200)
        completed_ids = [t['id'] for t in res_completed.json()]
        self.assertEqual(completed_ids, [t3.id])

        # Filter: High Priority only
        res_high = self.client.get('/api/tasks/?priority=high', **self.headers_a)
        self.assertEqual(res_high.status_code, 200)
        high_ids = [t['id'] for t in res_high.json()]
        self.assertEqual(len(high_ids), 2)
        self.assertIn(t1.id, high_ids)
        self.assertIn(t4.id, high_ids)

        # Search keyword
        res_search = self.client.get('/api/tasks/?search=Bug', **self.headers_a)
        self.assertEqual(res_search.status_code, 200)
        search_ids = [t['id'] for t in res_search.json()]
        self.assertEqual(search_ids, [t4.id])

        # Sort: priority (High > Medium > Low)
        res_sort_prio = self.client.get('/api/tasks/?sort=priority', **self.headers_a)
        self.assertEqual(res_sort_prio.status_code, 200)
        prio_results = res_sort_prio.json()
        priorities = [t['priority'] for t in prio_results]
        self.assertEqual(priorities[0], 'high')
        self.assertEqual(priorities[1], 'high')
        self.assertEqual(priorities[2], 'medium')
        self.assertEqual(priorities[3], 'low')

    def test_strict_user_data_isolation(self):
        """User B cannot view, edit, toggle, or delete User A's tasks."""
        task_a = Task.objects.create(user=self.user_a, title="Alice's Private Task", priority='high')

        # 1. User B lists tasks -> 0 results
        res_list_b = self.client.get('/api/tasks/', **self.headers_b)
        self.assertEqual(res_list_b.status_code, 200)
        self.assertEqual(len(res_list_b.json()), 0)

        # 2. User B tries GET User A's task -> 404
        res_get_b = self.client.get(f'/api/tasks/{task_a.id}/', **self.headers_b)
        self.assertEqual(res_get_b.status_code, 404)

        # 3. User B tries PATCH User A's task -> 404
        res_patch_b = self.client.patch(
            f'/api/tasks/{task_a.id}/',
            data=json.dumps({'title': 'Hacked Title'}),
            content_type='application/json',
            **self.headers_b
        )
        self.assertEqual(res_patch_b.status_code, 404)

        # 4. User B tries toggle completion on User A's task -> 404
        res_toggle_b = self.client.post(
            f'/api/tasks/{task_a.id}/toggle-complete/',
            **self.headers_b
        )
        self.assertEqual(res_toggle_b.status_code, 404)

        # 5. User B tries DELETE User A's task -> 404
        res_del_b = self.client.delete(f'/api/tasks/{task_a.id}/', **self.headers_b)
        self.assertEqual(res_del_b.status_code, 404)

        # Verify User A's task is completely untouched
        task_a.refresh_from_db()
        self.assertEqual(task_a.title, "Alice's Private Task")
        self.assertFalse(task_a.is_completed)

    def test_dashboard_endpoint_includes_task_metrics_and_upcoming(self):
        """Verify dashboard API integrates task counts and upcoming items."""
        today = date.today()
        # 2 pending tasks, 1 completed task
        Task.objects.create(user=self.user_a, title='Upcoming Today', priority='high', is_completed=False, due_date=today)
        Task.objects.create(user=self.user_a, title='Upcoming Tomorrow', priority='medium', is_completed=False, due_date=today + timedelta(days=1))
        Task.objects.create(user=self.user_a, title='Already Done', priority='low', is_completed=True, due_date=today - timedelta(days=2))

        response = self.client.get('/api/dashboard/', **self.headers_a)
        self.assertEqual(response.status_code, 200)
        data = response.json()

        # Task metrics
        self.assertIn('tasks_total', data)
        self.assertIn('tasks_pending', data)
        self.assertIn('tasks_completed', data)
        self.assertEqual(data['tasks_total'], 3)
        self.assertEqual(data['tasks_pending'], 2)
        self.assertEqual(data['tasks_completed'], 1)

        # Upcoming tasks list
        self.assertIn('upcoming_tasks', data)
        upcoming = data['upcoming_tasks']
        self.assertEqual(len(upcoming), 2)
        self.assertEqual(upcoming[0]['title'], 'Upcoming Today')
        self.assertEqual(upcoming[1]['title'], 'Upcoming Tomorrow')


