from django.test import TestCase, LiveServerTestCase
from django.test.client import MULTIPART_CONTENT
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.authtoken.models import Token
from organizer.models import Content, Category, Tag, UserProfile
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


