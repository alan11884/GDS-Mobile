from datetime import date, time

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from dashboard.models import Report, ReporteVisita, SiteSurvey, Vehicle


@override_settings(GDS_EXTERNAL_API_TOKEN='integration-test-token')
class PendingServicesApiTests(TestCase):
    def setUp(self):
        self.driver = get_user_model().objects.create_user(
            email='driver@example.test',
            username='driver_api_test',
            name='Conductor de prueba',
            role='tecnicos',
            password='test-password',
        )
        self.vehicle = Vehicle.objects.create(nombre='Unidad de prueba', placas='TEST-001')
        self.report = Report.objects.create(
            status=Report.STATUS_ASIGNADO,
            cliente='Cliente de ejemplo',
            direccion='Zona industrial, edificio 2',
            ciudad='Ciudad de ejemplo',
            tipo_servicio='Servicio de prueba',
            lat='19.43260800',
            lng='-99.13320900',
            vehicle=self.vehicle,
        )
        self.pending_visit = ReporteVisita.objects.create(
            reporte=self.report,
            conductor=self.driver,
            personal=self.driver.name,
            fecha=date(2026, 12, 16),
            hora_inicio=time(8, 0),
            hora_fin=time(12, 0),
        )
        ReporteVisita.objects.create(
            reporte=self.report,
            fecha=date(2026, 12, 15),
            hora_inicio=time(8, 0),
            hora_fin=time(10, 0),
            estado_documentacion=ReporteVisita.ESTADO_FINALIZADA,
        )

    def api_get(self, query=''):
        return self.client.get(
            reverse('external_api:pending_services.list') + query,
            HTTP_AUTHORIZATION='Bearer integration-test-token',
        )

    def test_requires_api_token(self):
        response = self.client.get(reverse('external_api:pending_services.list'))
        self.assertEqual(response.status_code, 401)

    def test_returns_only_pending_visits_with_transport_contract(self):
        response = self.api_get()
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['pagination']['total_items'], 1)

        item = payload['data'][0]
        self.assertEqual(item['service_id'], self.report.id)
        self.assertEqual(item['visit_id'], self.pending_visit.id)
        self.assertEqual(item['driver'], {'id': self.driver.id})
        self.assertEqual(item['destination']['city'], 'Ciudad de ejemplo')
        self.assertEqual(item['destination']['lat'], 19.432608)
        self.assertEqual(item['vehicle']['plates'], 'TEST-001')
        self.assertNotIn('phone', item['destination'])
        self.assertNotIn('notes', item)

    def test_supports_driver_status_and_date_filters(self):
        response = self.api_get(
            f'?driver_id={self.driver.id}&status=pendiente&scheduled_from=2026-12-16&scheduled_to=2026-12-16'
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['pagination']['total_items'], 1)

        invalid = self.api_get('?status=completado')
        self.assertEqual(invalid.status_code, 400)

    @override_settings(GDS_PARQUE_SERVICES_TOKEN='parque-test-only')
    def test_scoped_parque_access(self):
        headers = {'HTTP_AUTHORIZATION': 'Bearer parque-test-only'}
        path = reverse('external_api:pending_services.list')
        for url in [path, path.rstrip('/')]:
            result = self.client.get(url, **headers)
            self.assertEqual(result.status_code, 200)
            self.assertIn('no-store', result['Cache-Control'])
            self.assertEqual(result.json(), self.api_get().json())
        for url in ['reportes/', 'site-surveys/', 'external/locations/', 'health/']:
            self.assertEqual(self.client.get('/api/v1/' + url, **headers).status_code, 401)
        for method in ['post', 'put', 'patch', 'delete']:
            self.assertEqual(getattr(self.client, method)(path, **headers).status_code, 405)

    @override_settings(GDS_PARQUE_SERVICES_TOKEN='')
    def test_optional_parque_access_disabled(self):
        path = reverse('external_api:pending_services.list')
        result = self.client.get(path, HTTP_AUTHORIZATION='Bearer parque-test-only')
        self.assertEqual(result.status_code, 401)
        self.assertEqual(self.api_get().status_code, 200)

    def test_multiple_visits_and_id_filters(self):
        other = ReporteVisita.objects.create(
            reporte=self.report, fecha=self.pending_visit.fecha,
            hora_inicio=time(14), hora_fin=time(15),
            estado_documentacion=ReporteVisita.ESTADO_EN_PROGRESO,
        )
        query = f'?service_id={self.report.pk}&limit=1'
        first = self.api_get(query).json()
        self.assertTrue(first['pagination']['has_next'])
        self.assertEqual(first['data'][0]['visit_id'], self.pending_visit.pk)
        second = self.api_get(query + '&page=2').json()
        self.assertFalse(second['pagination']['has_next'])
        self.assertEqual(second['data'][0]['visit_id'], other.pk)
        self.assertIsNone(second['data'][0]['driver'])
        self.assertEqual(self.api_get(f'?visit_id={other.pk}').json()['data'], second['data'])
        self.assertFalse(self.api_get(f'?visit_id={other.pk}&service_id={self.report.pk + 1}').json()['data'])
        other.estado_documentacion = ReporteVisita.ESTADO_FINALIZADA
        other.save()
        self.assertFalse(self.api_get(f'?visit_id={other.pk}').json()['data'])

    def test_invalid_parque_filters(self):
        for query in ('visit_id=-2', 'service_id=x', 'driver_id=99999999999999999999',
                      'scheduled_from=2026-02-30', 'scheduled_to=invalid',
                      'scheduled_from=2026-12-20&scheduled_to=2026-12-01',
                      'updated_after=2026-02-30'):
            with self.subTest(query=query):
                self.assertEqual(self.api_get('?' + query).status_code, 400)

    def test_report_change_updates_visit_sync_timestamp(self):
        from datetime import timedelta
        from urllib.parse import urlencode
        changed = self.pending_visit.updated_at + timedelta(minutes=1)
        Report.objects.filter(pk=self.report.pk).update(ciudad='Destino nuevo', updated_at=changed)
        result = self.api_get('?' + urlencode({'updated_after': changed.isoformat()}))
        item = result.json()['data'][0]
        self.assertEqual(item['destination']['city'], 'Destino nuevo')
        self.assertEqual(item['updated_at'], changed.isoformat())


@override_settings(
    GDS_EXTERNAL_API_TOKEN='integration-test-token',
    GDS_PARQUE_SERVICES_TOKEN='parque-test-only',
)
class ParquePendingListApiTests(TestCase):
    def setUp(self):
        self.driver = get_user_model().objects.create_user(
            email='parque_driver@example.test',
            username='parque_driver',
            name='Carlos Chofer',
            role='tecnicos',
            password='test-password',
        )
        self.vehicle = Vehicle.objects.create(nombre='Camioneta 01', placas='GDS-101')
        self.report_with_visit = Report.objects.create(
            status=Report.STATUS_ASIGNADO,
            cliente='Cliente Reporte Visita',
            direccion='Av. Reforma 100',
            ciudad='CDMX',
            tipo_servicio='Instalación CCTV',
            tecnicos='Juan Perez',
            proyectista='Ana Proyectista',
            lat='19.43260800',
            lng='-99.13320900',
            vehicle=self.vehicle,
        )
        self.visit = ReporteVisita.objects.create(
            reporte=self.report_with_visit,
            conductor=self.driver,
            personal='Juan Perez, Luis Gomez',
            fecha=date(2026, 12, 20),
            hora_inicio=time(9, 0),
            hora_fin=time(13, 0),
            estado_documentacion=ReporteVisita.ESTADO_PENDIENTE,
        )
        self.report_no_visit = Report.objects.create(
            status=Report.STATUS_EN_PROGRESO,
            cliente='Cliente Sin Visita',
            direccion='Calle Norte 55',
            ciudad='Monterrey',
            tipo_servicio='Mantenimiento',
            tecnicos='Pedro Tecnico',
            fecha=date(2026, 12, 21),
            hora_inicio=time(10, 0),
            hora_fin=time(12, 0),
            lat='25.68661400',
            lng='-100.31611300',
        )
        Report.objects.create(
            status=Report.STATUS_COMPLETADO,
            cliente='Cliente Completado',
            fecha=date(2026, 12, 19),
        )
        self.pending_survey = SiteSurvey.objects.create(
            titulo_proyecto='Levantamiento Nave B',
            cliente_nombre='Cliente Survey',
            cliente_direccion='Parque Industrial 8',
            ciudad='Guadalajara',
            fecha=date(2026, 12, 22),
            hora_inicio=time(8, 30),
            hora_fin=time(11, 30),
            proyectista='Sofia Proyectista',
            tecnico_nombre='Mario Tecnico',
            asistentes_levantamiento='Mario Tecnico, Elena Aux',
            lat='20.6596990',
            lng='-103.3496090',
            status=SiteSurvey.STATUS_BORRADOR,
        )
        SiteSurvey.objects.create(
            titulo_proyecto='Levantamiento Validado',
            cliente_nombre='Cliente Validado',
            status=SiteSurvey.STATUS_VALIDADO,
        )

    def parque_get(self, query=''):
        return self.client.get(
            reverse('external_api:parque_pending.list') + query,
            HTTP_AUTHORIZATION='Bearer parque-test-only',
        )

    def test_requires_token_and_allows_parque_token(self):
        unauth = self.client.get(reverse('external_api:parque_pending.list'))
        self.assertEqual(unauth.status_code, 401)

        res = self.parque_get()
        self.assertEqual(res.status_code, 200)
        self.assertIn('no-store', res['Cache-Control'])
        payload = res.json()
        self.assertEqual(payload['pagination']['total_items'], 3)

        types = [item['type'] for item in payload['data']]
        self.assertEqual(types, ['report', 'report', 'site_survey'])

        first = payload['data'][0]
        self.assertEqual(first['client'], 'Cliente Reporte Visita')
        self.assertEqual(first['location']['city'], 'CDMX')
        self.assertEqual(first['location']['address'], 'Av. Reforma 100')
        self.assertEqual(first['location']['lat'], 19.432608)
        self.assertEqual(first['schedule'], {'date': '2026-12-20', 'start_time': '09:00:00', 'end_time': '13:00:00'})
        self.assertEqual(first['assigned_personnel']['technicians'], ['Juan Perez', 'Luis Gomez'])
        self.assertEqual(first['vehicle'], {'id': self.vehicle.id, 'name': 'Camioneta 01', 'plates': 'GDS-101'})
        self.assertEqual(first['driver'], {'id': self.driver.id, 'name': 'Carlos Chofer'})
        self.assertEqual(first['status']['code'], Report.STATUS_ASIGNADO)
        self.assertEqual(first['status']['visit_status'], ReporteVisita.ESTADO_PENDIENTE)

        second = payload['data'][1]
        self.assertEqual(second['client'], 'Cliente Sin Visita')
        self.assertIsNone(second['visit_id'])
        self.assertIsNone(second['vehicle'])
        self.assertIsNone(second['driver'])

        third = payload['data'][2]
        self.assertEqual(third['type'], 'site_survey')
        self.assertEqual(third['client'], 'Cliente Survey')
        self.assertEqual(third['location']['city'], 'Guadalajara')
        self.assertEqual(third['assigned_personnel']['technicians'], ['Mario Tecnico'])
        self.assertEqual(third['assigned_personnel']['project_manager'], 'Sofia Proyectista')
        self.assertIsNone(third['vehicle'])
        self.assertIsNone(third['driver'])
        self.assertEqual(third['status']['code'], SiteSurvey.STATUS_BORRADOR)

    def test_type_and_date_filters(self):
        surveys_only = self.parque_get('?type=site_survey').json()
        self.assertEqual(surveys_only['pagination']['total_items'], 1)
        self.assertEqual(surveys_only['data'][0]['id'], self.pending_survey.id)

        reports_only = self.parque_get('?type=report&scheduled_from=2026-12-21&scheduled_to=2026-12-21').json()
        self.assertEqual(reports_only['pagination']['total_items'], 1)
        self.assertEqual(reports_only['data'][0]['id'], self.report_no_visit.id)

        invalid = self.parque_get('?type=unknown')
        self.assertEqual(invalid.status_code, 400)
