from datetime import timedelta
import uuid
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from dashboard.models import Report, ReporteVisita

@override_settings(MOBILE_API_ALLOW_INSECURE_DEV=False, ALLOWED_HOSTS=['testserver'])
class Deadline071Tests(TestCase):
    def test_completed_document_deadline(self):
        user=get_user_model().objects.create_user(email='deadline@example.test',username='deadline',name='Tecnico Plazo',password='test-password-123',role='tecnicos')
        now=timezone.localtime(); t=now.time().replace(tzinfo=None,microsecond=0)
        r=Report.objects.create(created_by=user,tecnicos=user.name,status=Report.STATUS_COMPLETADO,fecha_limite_entrega=now+timedelta(hours=1))
        v=ReporteVisita.objects.create(reporte=r,personal=user.name,fecha_real=now.date(),hora_inicio_real=t,hora_fin_real=t,fecha_salida_oficina=now.date(),hora_salida_oficina=t,fecha_regreso_oficina=now.date(),hora_regreso_oficina=t,estado_documentacion=ReporteVisita.ESTADO_FINALIZADA,finalizada_at=now,resumen_diario={})
        login=self.client.post(reverse('mobile_api:login'),{'username':user.username,'password':'test-password-123'},content_type='application/json',secure=True)
        headers={'HTTP_AUTHORIZATION':'Bearer '+login.json()['access_token']}
        url=reverse('mobile_api:service_form',args=[r.pk]); save=reverse('mobile_api:service_save',args=[r.pk])
        def snapshot(): return self.client.get(url,secure=True,**headers).json()
        def submit(f):
            payload={'event_id':str(uuid.uuid4()),'visit_id':v.pk,'base_version':f['base_version'],'fields':{**f['fields'],'inst_descripcion':'Informe en oficina'},'materials':[], 'fecha_real':f['fecha_real'],'hora_inicio_real':f['hora_inicio_real'],'hora_fin_real':f['hora_fin_real']}
            return self.client.post(save,payload,content_type='application/json',secure=True,**headers)
        f=snapshot();self.assertTrue(f['editable']);self.assertEqual(submit(f).status_code,200)
        r.refresh_from_db();self.assertEqual(r.status,Report.STATUS_COMPLETADO)
        r.fecha_limite_entrega=now-timedelta(minutes=1);r.save()
        f=snapshot();self.assertFalse(f['editable']);self.assertEqual(f['visit_id'],v.pk);self.assertEqual(submit(f).status_code,403)
        r.fecha_limite_entrega=now+timedelta(hours=2);r.save()
        f=snapshot();self.assertTrue(f['editable']);self.assertEqual(submit(f).status_code,200)
        v.refresh_from_db();self.assertEqual(v.hora_regreso_oficina,t)
