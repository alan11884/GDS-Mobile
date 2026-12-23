import uuid
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from dashboard.models import Report, ReporteVisita, ReportOfflineEvent

@override_settings(MOBILE_API_ALLOW_INSECURE_DEV=False, ALLOWED_HOSTS=['testserver'])
class OperationalCloseTests(TestCase):
    def setUp(self):
        cache.clear()
        User=get_user_model()
        self.tech=User.objects.create_user(email='ana081@example.test',username='ana081',name='Ana081',password='test-password-123',role='tecnicos')
        self.other=User.objects.create_user(email='other081@example.test',username='other081',name='Other081',password='test-password-123',role='tecnicos')
        now=timezone.localtime(); earlier=now-timedelta(minutes=10); t=earlier.time().replace(tzinfo=None,microsecond=0)
        self.r=Report.objects.create(created_by=self.other,tecnicos=self.tech.name,status=Report.STATUS_EN_PROGRESO,fecha_limite_entrega=now-timedelta(minutes=1),bloqueado_por_retraso=True)
        self.v=ReporteVisita.objects.create(reporte=self.r,personal=self.tech.name,fecha_real=earlier.date(),hora_inicio_real=t,hora_fin_real=t,fecha_salida_oficina=earlier.date(),hora_salida_oficina=t,estado_documentacion=ReporteVisita.ESTADO_EN_PROGRESO)
        self.payload={'event_id':str(uuid.uuid4()),'visit_id':self.v.pk,'base_version':self.r.updated_at.isoformat(),'captured_at':now.isoformat()}
        self.url=reverse('mobile_api:service_close',args=[self.r.pk])
    def headers(self,user):
        response=self.client.post(reverse('mobile_api:login'),{'username':user.username,'password':'test-password-123'},content_type='application/json',secure=True)
        self.assertEqual(response.status_code,200,response.content)
        return {'HTTP_AUTHORIZATION':'Bearer '+response.json()['access_token']}
    def send(self,payload,headers):
        return self.client.post(self.url,payload,content_type='application/json',secure=True,**headers)
    def test_expired_close_and_duplicate(self):
        headers=self.headers(self.tech)
        track=self.client.post(reverse('mobile_api:tracking',args=[self.r.pk]),{'visit_id':self.v.pk,'points':[]},content_type='application/json',secure=True,**headers)
        self.assertEqual(track.status_code,200,track.content)
        response=self.send(self.payload,headers)
        self.assertEqual(response.status_code,200,response.content)
        self.r.refresh_from_db();self.v.refresh_from_db()
        self.assertEqual(self.r.status,Report.STATUS_COMPLETADO)
        self.assertTrue(self.r.bloqueado_por_retraso)
        self.assertTrue(self.r.fue_retrasado)
        self.assertIsNotNone(self.v.hora_regreso_oficina)
        self.assertEqual(self.send(self.payload,headers).status_code,200)
        self.assertEqual(ReportOfflineEvent.objects.filter(event_id=self.payload['event_id']).count(),1)
        form=self.client.get(reverse('mobile_api:service_form',args=[self.r.pk]),secure=True,**headers)
        self.assertEqual(form.status_code,200,form.content)
        self.assertFalse(form.json()['editable'])
    def test_wrong_user_visit_version_and_state(self):
        self.assertIn(self.send(self.payload,self.headers(self.other)).status_code,(403,404))
        headers=self.headers(self.tech)
        self.assertEqual(self.send(dict(self.payload,base_version='stale'),headers).status_code,409)
        self.assertEqual(self.send(dict(self.payload,visit_id=self.v.pk+10000),headers).status_code,409)
        self.r.status=Report.STATUS_CANCELADO;self.r.save()
        self.assertIn(self.send(dict(self.payload,base_version=self.r.updated_at.isoformat()),headers).status_code,(403,404,409))
        self.v.refresh_from_db();self.assertIsNone(self.v.hora_regreso_oficina)
