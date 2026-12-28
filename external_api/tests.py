from datetime import date, time

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from dashboard.models import Report, ReporteVisita, Vehicle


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
