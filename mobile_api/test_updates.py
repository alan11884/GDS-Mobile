from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .authentication import credential_digest, digest
from .models import AppRelease, MobileSession


@override_settings(ALLOWED_HOSTS=['testserver'], MOBILE_API_ALLOW_INSECURE_DEV=False)
class UpdatesTest(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user(email='update@example.test', username='update',
            name='Ana', role='tecnicos', password='example-only')
        expiry = timezone.now() + timedelta(hours=1)
        MobileSession.objects.create(user=user, credential_hash=credential_digest(user),
            access_hash=digest('access'), refresh_hash=digest('refresh'),
            access_expires_at=expiry, refresh_expires_at=expiry)
        self.url = reverse('mobile_api:updates')
        self.headers = dict(secure=True, HTTP_AUTHORIZATION='Bearer access')

    def release(self, code, mandatory=False, published=True):
        return AppRelease.objects.create(code=code, version=str(code), published=published,
            mandatory=mandatory, size=4, sha256='a'*64, apk='fixture')

    def test_permissions(self):
        for url in (self.url, reverse('mobile_api:update_download', args=[15])):
            self.assertEqual(self.client.get(url, secure=True).status_code, 401)
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_policy(self):
        self.release(18, True, False)
        self.assertEqual(self.client.get(self.url, **self.headers).json(), {'code': 0})
        self.release(14, True)
        self.release(15, True)
        self.release(16)
        info = self.client.get(self.url, **self.headers).json()
        self.assertEqual((info['code'], info['minimum']), (16, 15))
        AppRelease.objects.update(mandatory=False)
        self.assertEqual(self.client.get(self.url, **self.headers).json()['minimum'], 0)

    def test_download(self):
        self.release(14)
        self.release(15)
        self.release(16, published=False)
        for code in (14, 16):
            url = reverse('mobile_api:update_download', args=[code])
            self.assertEqual(self.client.get(url, **self.headers).status_code, 404)
        storage = AppRelease._meta.get_field('apk').storage
        with patch.object(storage, 'open', return_value=ContentFile(b'test')):
            response = self.client.get(reverse('mobile_api:update_download', args=[15]), **self.headers)
            self.assertEqual(b''.join(response.streaming_content), b'test')
            response.close()

    def test_invalid_upload(self):
        with self.assertRaises(ValidationError):
            AppRelease(apk=SimpleUploadedFile('invalid.apk', b'invalid')).clean()

    def test_management(self):
        user = get_user_model().objects.get(username='update')
        self.client.force_login(user)
        url = reverse('manage_updates')
        release = self.release(15)
        data = {'release_id': release.pk, 'mandatory': 'on', 'published': 'on'}
        self.assertEqual(self.client.post(url, data).status_code, 302)
        release.refresh_from_db()
        self.assertFalse(release.mandatory)
        user.role = 'admin'
        user.save()
        from django.test import RequestFactory
        from .admin import manage_updates
        req = RequestFactory().get(url)
        req.user = user
        req.session = self.client.session
        self.assertContains(manage_updates(req), 'Guardar versión')
        self.assertEqual(self.client.post(url, data).status_code, 302)
        release.refresh_from_db()
        self.assertTrue(release.mandatory)

