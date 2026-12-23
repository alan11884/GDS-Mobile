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

