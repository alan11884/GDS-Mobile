from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from dashboard.models import SiteSurvey

@override_settings(MOBILE_API_ALLOW_INSECURE_DEV=False, ALLOWED_HOSTS=['testserver'])
class Survey121Tests(TestCase):
    def setUp(self):
        cache.clear()
        U=get_user_model()
        self.project=U.objects.create_user(email='survey121@test.invalid',username='survey121',name='Project 121',role='proyectistas',password='test-password-123')
        self.other=U.objects.create_user(email='other121@test.invalid',username='other121',name='Other 121',role='proyectistas',password='test-password-123')
        self.tech=U.objects.create_user(email='tech121@test.invalid',username='tech121',name='Tech 121',role='tecnicos',password='test-password-123')
        self.s=SiteSurvey.objects.create(titulo_proyecto='Prueba',cliente_nombre='Cliente',proyectista=self.project.name,fecha='2026-12-17')
    def post(self,user,pk,mode='analyze',text='Red de prueba'):
        r=self.client.post(reverse('mobile_api:login'),{'username':user.username,'password':'test-password-123'},content_type='application/json',secure=True)
        self.assertEqual(r.status_code,200,r.content)
        return self.client.post(reverse('mobile_api:survey121_ai',args=[pk]),{'mode':mode,'text':text},content_type='application/json',secure=True,HTTP_AUTHORIZATION='Bearer '+r.json()['access_token'])
    @patch('ai_assistant.views._gemini_url',return_value=('',False))
    def test_analysis_fallback(self,mock):
        r=self.post(self.project,self.s.pk);self.assertEqual(r.status_code,200,r.content)
        self.assertEqual(set(r.json()['data']),{'descripcion','materiales','servicios'});self.assertTrue(r.json()['warning'])
        self.s.refresh_from_db();self.assertFalse(self.s.descripcion)
    @patch('ai_assistant.views._gemini_url',return_value=('',False))
    def test_refine(self,mock):
        r=self.post(self.project,0,'refine');self.assertEqual(r.status_code,200,r.content);self.assertTrue(r.json()['data']['refined_text'])
    def test_scope(self):
        self.assertEqual(self.post(self.other,self.s.pk).status_code,404)
        self.assertEqual(self.post(self.tech,0).status_code,403)
    def test_invalid(self):
        self.assertEqual(self.post(self.project,0,'bad').status_code,400)
        self.assertEqual(self.post(self.project,0,text='').status_code,400)
    def test_locked(self):
        self.s.status='revision';self.s.save();self.assertEqual(self.post(self.project,self.s.pk).status_code,403)
