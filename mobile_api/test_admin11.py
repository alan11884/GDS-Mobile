import uuid
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase,override_settings
from django.urls import reverse
from django.utils import timezone
from dashboard.models import Report, ReporteVisita, ReportExpense
from .models import AdminActionReceipt11

@override_settings(MOBILE_API_ALLOW_INSECURE_DEV=False,ALLOWED_HOSTS=['testserver'])
class Admin11Tests(TestCase):
    def setUp(self):
        cache.clear();U=get_user_model();self.tokens={}
        self.admin=U.objects.create_user(email='admin11@test.invalid',username='admin11',name='Admin Once',role='admin',password='test-password-123')
        self.tech=U.objects.create_user(email='tech11@test.invalid',username='tech11',name='Técnico Once',role='tecnicos',password='test-password-123')
        self.r=Report.objects.create(cliente='Prueba',status='asignado',tecnicos=self.tech.name,created_by=self.admin)
    def headers(self,u):
        if u.pk not in self.tokens:
            response=self.client.post(reverse('mobile_api:login'),{'username':u.username,'password':'test-password-123'},content_type='application/json',secure=True)
            self.assertEqual(response.status_code,200,response.content);self.tokens[u.pk]=response.json()['access_token']
        return {'HTTP_AUTHORIZATION':'Bearer '+self.tokens[u.pk]}
    def menu(self,u,module,pk):return self.client.get(reverse('mobile_api:operations09_menu',args=[module,pk]),secure=True,**self.headers(u))
    def execute(self,u,module,pk,key,fields,event=None,version=None):
        if version is None:version=self.menu(u,module,pk).json()['version']
        return self.client.post(reverse('mobile_api:operations09_execute',args=[module,pk]),{'action':key,'fields':fields,'version':version,'event_id':event or str(uuid.uuid4())},content_type='application/json',secure=True,**self.headers(u))
    def test_account_create_and_replay(self):
        event=str(uuid.uuid4());fields=dict(name='Usuario Nuevo',username='new11',email='new11@test.invalid',role='proyectistas',password='strong-test-pass-923')
        a=self.execute(self.admin,'usuarios',0,'a11_user_create',fields,event);self.assertEqual(a.status_code,200,a.content)
        b=self.execute(self.admin,'usuarios',0,'a11_user_create',fields,event);self.assertEqual(a.json(),b.json());self.assertEqual(AdminActionReceipt11.objects.count(),1)
        self.assertTrue(get_user_model().objects.get(username='new11').check_password(fields['password']))
    def test_no_privilege_escalation(self):
        self.assertEqual(self.execute(self.tech,'usuarios',0,'a11_user_create',{},version='').status_code,403)
        self.assertEqual(self.execute(self.admin,'usuarios',0,'a11_user_create',dict(role='admin',email='a@test.invalid',name='New admin',username='newadmin',password='strong-test-pass-923')).status_code,400)
    def test_no_cancel_active(self):
        self.r.status='en_progreso';self.r.save()
        self.assertEqual(self.execute(self.admin,'reportes',self.r.pk,'a11_cancel',{'confirm':'CANCELAR'}).status_code,403)
    def test_cancel_requires_confirmation(self):
        self.assertEqual(self.execute(self.admin,'reportes',self.r.pk,'a11_cancel',{'confirm':'no'}).status_code,400)
        a=self.execute(self.admin,'reportes',self.r.pk,'a11_cancel',{'confirm':'CANCELAR'});self.assertEqual(a.status_code,200,a.content)
        self.r.refresh_from_db();self.assertEqual(self.r.status,'cancelado')
    def test_expenses_and_access(self):
        p=dict(category='alimentos',concept='Comida',amount='150.50',expense_date=str(timezone.localdate()),recipient='',notes='')
        a=self.execute(self.admin,'reportes',self.r.pk,'a11_expense_add',p);self.assertEqual(a.status_code,200,a.content)
        self.assertEqual(ReportExpense.objects.filter(report=self.r).count(),1)
        for u,code in ((self.admin,200),(self.tech,403)):
            r=self.client.get(reverse('mobile_api:admin11_expenses',args=[self.r.pk]),secure=True,**self.headers(u));self.assertEqual(r.status_code,code)
    def test_stale_version(self):
        old=self.menu(self.admin,'reportes',self.r.pk).json()['version'];self.r.save()
        self.assertEqual(self.execute(self.admin,'reportes',self.r.pk,'a11_cancel',{'confirm':'CANCELAR'},version=old).status_code,409)
    def test_admin_cannot_reset_own_password_here(self):
        self.assertEqual(self.execute(self.admin,'usuarios',self.admin.pk,'a11_user_password',{'password':'new-password-1234'}).status_code,403)
    def test_reprogram_preserves_history(self):
        v=ReporteVisita.objects.create(reporte=self.r,estado_documentacion='finalizada',personal=self.tech.name)
        self.assertEqual(self.execute(self.admin,'reportes',self.r.pk,'a11_visit_edit_'+str(v.pk),{}).status_code,403)
