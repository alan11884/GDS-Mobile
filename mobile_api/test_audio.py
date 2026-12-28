from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse


class MobileAudioAiTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='audio_mobile@test.invalid',
            username='audio_mobile',
            name='Audio Mobile',
            role='tecnicos',
            password='test-password-123',
        )
        res = self.client.post(
            reverse('mobile_api:login'),
            {'username': 'audio_mobile', 'password': 'test-password-123'},
            content_type='application/json',
            secure=True,
        )
        self.assertEqual(res.status_code, 200)
        self.auth = {'HTTP_AUTHORIZATION': 'Bearer ' + res.json()['access_token']}

    def test_requires_auth(self):
        res = self.client.post(reverse('mobile_api:mobile_ai_transcribe'), secure=True)
        self.assertEqual(res.status_code, 401)

    @patch('ai_assistant.views._gemini_url', return_value=('https://example.invalid', True))
    @patch('ai_assistant.views._post_gemini', return_value={
        'candidates': [{'content': {'parts': [{'text': 'Se cambió el switch de 24 puertos en rack 2.'}]}}]
    })
    def test_transcribe_audio_success(self, mock_post, mock_url):
        audio = SimpleUploadedFile('nota.m4a', b'fake-m4a-bytes', content_type='audio/mp4')
        res = self.client.post(
            reverse('mobile_api:mobile_ai_transcribe'),
            {'audio': audio},
            secure=True,
            **self.auth,
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(res.json()['transcription'], 'Se cambió el switch de 24 puertos en rack 2.')
        mock_post.assert_called_once()

    @patch('ai_assistant.views._gemini_url', return_value=('https://example.invalid', True))
    @patch('ai_assistant.views._post_gemini', return_value={
        'candidates': [{'content': {'parts': [{'text': 'Se realizó el reemplazo del switch de 24 puertos en el rack 2.'}]}}]
    })
    def test_refine_text_success(self, mock_post, mock_url):
        res = self.client.post(
            reverse('mobile_api:mobile_ai_refine'),
            {'text': 'se cambio el switch de 24 puertos en rack 2'},
            content_type='application/json',
            secure=True,
            **self.auth,
        )
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual(
            res.json()['refined_text'],
            'Se realizó el reemplazo del switch de 24 puertos en el rack 2.',
        )
        mock_post.assert_called_once()
