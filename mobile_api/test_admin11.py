import uuid
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase,override_settings
from django.urls import reverse
from django.utils import timezone
from dashboard.models import Report, ReporteVisita, ReportExpense, Vehicle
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
    def test_optional_transport_create(self):
        car = Vehicle.objects.create(nombre='Unidad', placas='ABC123')
        fields = dict(cliente='Prueba', vehicle_id=str(car.pk))
        response = self.execute(self.admin, 'reportes', 0, 'crear', fields)
        self.assertEqual(response.status_code, 201, response.content)
        report = Report.objects.get(pk=response.json()['id'])
        self.assertEqual(report.vehicle_id, car.pk)
        self.assertFalse(report.visitas.exists())
        fields.update(conductor_id=str(self.tech.pk), tecnico=str(self.tech.pk),
                      fecha=str(timezone.localdate()), inicio='09:00', fin='10:00')
        response = self.execute(self.admin, 'reportes', 0, 'crear', fields)
        self.assertEqual(response.status_code, 201, response.content)
        report = Report.objects.get(pk=response.json()['id'])
        self.assertEqual(report.visitas.get().conductor_id, self.tech.pk)
        self.assertEqual(report.vehicle_id, car.pk)

    def test_driver_when_scheduling_and_rescheduling(self):
        fields = dict(tecnico=str(self.tech.pk), fecha=str(timezone.localdate()),
                      inicio='08:00', fin='10:00', conductor_id=str(self.admin.pk))
        result = self.execute(self.admin, 'reportes', self.r.pk, 'visita', fields)
        self.assertEqual(result.status_code, 200, result.content)
        visit = self.r.visitas.get()
        self.assertEqual(visit.conductor_id, self.admin.pk)
        fields['conductor_id'] = str(self.tech.pk)
        result = self.execute(self.admin, 'reportes', self.r.pk, f'a11_visit_edit_{visit.pk}', fields)
        self.assertEqual(result.status_code, 200, result.content)
        visit.refresh_from_db()
        self.assertEqual(visit.conductor_id, self.tech.pk)

    def test_transport_permissions_and_validation(self):
        fields = dict(cliente='Prueba', conductor_id=str(self.tech.pk))
        self.assertEqual(self.execute(self.tech, 'reportes', 0, 'crear', fields).status_code, 403)
        self.tech.is_active = False
        self.tech.save()
        for invalid in (fields, dict(cliente='Prueba', vehicle_id='9999999999999999999')):
            self.assertEqual(self.execute(self.admin, 'reportes', 0, 'crear', invalid).status_code, 400)
        self.assertEqual(Report.objects.count(), 1)

    def test_transport_edit_by_visit_and_legacy_client(self):
        car = Vehicle.objects.create(nombre='Unidad')
        self.r.vehicle = car
        self.r.save()
        first, second = [ReporteVisita.objects.create(reporte=self.r, conductor=self.tech)
                         for _ in range(2)]
        action = next(a for a in self.menu(self.admin, 'reportes', self.r.pk).json()['actions']
                      if a['key'] == 'a11_report_edit')
        fields = {f['key']: f['value'] for f in action['fields']}
        key = f'conductor_id_{first.pk}'
        self.assertEqual(fields.pop('vehicle_id'), str(car.pk))
        self.assertEqual(fields.pop(key), str(self.tech.pk))
        fields.pop(f'conductor_id_{second.pk}')
        def edit(**extra):
            return self.execute(self.admin, 'reportes', self.r.pk, action['key'], {**fields, **extra})
        self.assertEqual(edit().status_code, 200)
        self.r.refresh_from_db()
        first.refresh_from_db()
        self.assertEqual(self.r.vehicle_id, car.pk)
        self.assertEqual(first.conductor_id, self.tech.pk)
        self.assertEqual(edit(**{key: '', 'conductor_id_99999': '1'}).status_code, 400)
        first.refresh_from_db()
        self.assertEqual(first.conductor_id, self.tech.pk)
        self.assertEqual(edit(vehicle_id='', **{key: ''}).status_code, 200)
        self.r.refresh_from_db()
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertIsNone(self.r.vehicle_id)
        self.assertIsNone(first.conductor_id)
        self.assertEqual(second.conductor_id, self.tech.pk)

    def test_parque_preview_read_only(self):
        from unittest.mock import patch
        from reportes.external_expenses import ExternalExpensesError
        url = reverse('mobile_api:parque_preview', args=[self.r.pk])
        def get(actor, cursor='0'):
            return self.client.get(url, {'despues_de': cursor}, secure=True, **self.headers(actor))
        with patch('reportes.external_expenses.fetch_external_expenses') as fetch:
            self.assertEqual(get(self.tech).status_code, 403)
            self.assertEqual(get(self.admin, '-1').status_code, 400)
            fetch.assert_not_called()
            fetch.return_value = dict(trips=[dict(id=7, trip_id=12)], next_cursor='7',
                                      items=[dict(receipt_id=7, amount='69.00', imported_report_id=42,
                                                  signature='private', notes='private')])
            response = get(self.admin)
            self.assertIn('no-store', response['Cache-Control'])
            row = response.json()['trips'][0]['expenses'][0]
            self.assertEqual(row['amount'], '69.00')
            self.assertEqual(row['imported_report_id'], 42)
            self.assertNotContains(response, 'private')
            fetch.return_value = dict(trips=[], items=[], next_cursor=None)
            self.assertEqual(get(self.admin, response.json()['next_cursor']).json()['trips'], [])
            fetch.assert_called_with(filters={'limite': 5, 'despues_de': 7})
            fetch.side_effect = ExternalExpensesError('private')
            self.assertNotContains(get(self.admin), 'private', status_code=502)
            self.assertFalse(ReportExpense.objects.exists())

    def test_parque_import_signed_selection(self):
        from unittest.mock import patch
        from reportes.external_expenses import _trip_preview
        trips, items = _trip_preview([dict(
            id=7, viaje_id=12, fondos_entregados=dict(efectivo='200', transferencia='0'),
            gasto_total='138', saldo='62', gastos=[
                dict(id=n, origen='gasto', categoria='CASETA', fecha='2026-01-01',
                     concepto='Peaje', monto='69.00') for n in (1, 2)
            ])])
        for item in items:
            item['imported_report_id'] = None
        def submit(actor, body, report=None):
            url = reverse('mobile_api:parque_import', args=[(report or self.r).pk])
            return self.client.post(url, body, content_type='application/json',
                                    secure=True, **self.headers(actor))
        with patch('reportes.external_expenses.fetch_external_expenses',
                   return_value=dict(trips=trips, items=items, next_cursor=None)):
            url = reverse('mobile_api:parque_preview', args=[self.r.pk])
            preview = self.client.get(url, secure=True, **self.headers(self.admin))
            rows = preview.json()['trips'][0]['expenses']
            row = rows[0]
            body = dict(receipt=7, selection={row['external_id']: row['signature']})
            self.assertEqual(submit(self.tech, body).status_code, 403)
            self.assertEqual(submit(self.admin, body, Report.objects.create(cliente='Otro')).status_code, 400)
            self.assertEqual(submit(self.admin, dict(receipt=7, selection={})).status_code, 400)
            self.assertEqual(submit(self.admin, dict(body, amount='100')).status_code, 400)
            items[0]['concept'] = 'Modificado'
            self.assertEqual(submit(self.admin, body).status_code, 400)
            items[0]['concept'] = row['concept']
            self.assertFalse(ReportExpense.objects.exists())
            self.assertEqual(submit(self.admin, body).json()['created_count'], 1)
            self.assertEqual(submit(self.admin, body).json()['skipped_count'], 1)
            expense = ReportExpense.objects.get()
            self.assertEqual(expense.report, self.r)
            self.assertEqual(expense.created_by, self.admin)
            self.assertEqual(expense.amount, 69)
            self.assertEqual(expense.external_id, row['external_id'])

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
