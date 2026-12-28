"""INT-05. Simulador local de Parque Vehicular, sin credenciales ni redes externas."""
import copy
import json
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
from datetime import date, time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from unittest import skipUnless
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import django
from django.template.context import BaseContext
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from dashboard.models import Report, ReportExpense, ReporteVisita, Vehicle


class ParqueHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != '/api/v1/comprobaciones-viaje/':
            return self.send_error(404)
        if self.headers.get('Authorization') != 'Bearer simulated-expenses':
            return self.send_error(401)
        if self.server.unavailable:
            return self.send_error(503)
        params = parse_qs(url.query)
        cursor = int(params.get('despues_de', [0])[0])
        limit = int(params.get('limite', [20])[0])
        self.server.queries.append((cursor, limit))
        rows = [r for r in self.server.rows if r['id'] > cursor]
        body = json.dumps({
            'moneda': 'MXN', 'comprobaciones': rows[:limit],
            'siguiente_despues_de': rows[limit - 1]['id'] if len(rows) > limit else None,
        }).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@skipUnless(shutil.which('openssl'), 'INT-05 requiere openssl en PATH')
@override_settings(
    GDS_EXTERNAL_API_TOKEN='simulated-general',
    GDS_PARQUE_SERVICES_TOKEN='simulated-services',
    EXTERNAL_EXPENSES_API_TOKEN='simulated-expenses',
    EXTERNAL_EXPENSES_API_BASE_URL='https://parque-api-interna',
    EXTERNAL_EXPENSES_API_PATH='/api/v1/comprobaciones-viaje/',
    EXTERNAL_EXPENSES_API_TIMEOUT=3,
)
class BidirectionalTests(TestCase):
    def setUp(self):
        # Django 4.2 no puede copiar Context en Python 3.14 al registrar plantillas.
        # Limitar la adaptación al cliente de pruebas y a esta combinación de versiones.
        if sys.version_info >= (3, 14) and django.VERSION[:2] == (4, 2):
            def copy_context(value):
                if not isinstance(value, BaseContext):
                    return copy.copy(value)
                snapshot = object.__new__(type(value))
                snapshot.__dict__.update(vars(value))
                snapshot.dicts = value.dicts[:]
                return snapshot

            capture = patch('django.test.client.copy', copy_context)
            capture.start()
            self.addCleanup(capture.stop)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cert = Path(tmp.name) / 'test.pem'
        key = Path(tmp.name) / 'key.pem'
        subprocess.run([
            'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
            '-subj', '/CN=parque-api-interna', '-addext', 'subjectAltName=DNS:parque-api-interna',
            '-keyout', str(key), '-out', str(cert),
        ], check=True, capture_output=True)
        server = self.server = HTTPServer(('127.0.0.1', 0), ParqueHandler)
        self.addCleanup(server.server_close)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        server.rows, server.queries, server.unavailable = [], [], False
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

        # Conservar el nombre TLS y la validación de certificados. Solo cambia el destino TCP.
        connect = socket.create_connection
        make_context = ssl.create_default_context
        self.trust = True

        def local_connect(address, *args, **kwargs):
            self.assertEqual(address, ('parque-api-interna', 443))
            return connect(server.server_address, *args, **kwargs)

        def local_context(*, cafile):
            self.assertEqual(cafile, '/etc/gds-tls/parque-api.crt')
            return make_context(cafile=str(cert)) if self.trust else ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

        for target, replacement in [('socket.create_connection', local_connect),
                                    ('ssl.create_default_context', local_context)]:
            guard = patch(target, replacement)
            guard.start()
            self.addCleanup(guard.stop)

        admin = get_user_model().objects.create_user(
            email='admin@example.test', username='sim-admin', name='Admin', role='admin')
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(admin)
        self.report = Report.objects.create(
            cliente='Ejemplo', status=Report.STATUS_ASIGNADO,
            vehicle=Vehicle.objects.create(nombre='Demo', placas='SIM-001'))
        self.visit = ReporteVisita.objects.create(
            reporte=self.report, fecha=date(2026, 12, 16), hora_inicio=time(8), hora_fin=time(12))
        self.preview = reverse('reportes.admin_expenses_external_preview', args=[self.report.pk])
        self.save_url = reverse('reportes.admin_expenses_external_import', args=[self.report.pk])
        self.panel = reverse('reportes.admin_expenses', args=[self.report.pk])
        self.services = '/api/v1/servicios-pendientes/'
        self.parque = Client()

    def services_data(self):
        response = self.parque.get(self.services, secure=True,
                                   HTTP_AUTHORIZATION='Bearer simulated-services')
        self.assertEqual(response.status_code, 200)
        return response.json()['data']

    def selection(self):
        service, = self.services_data()
        self.assertEqual(service['service_id'], self.report.pk)
        self.assertEqual(service['visit_id'], self.visit.pk)
        receipt = {
            'id': 8, 'viaje_id': 101, 'placas': service['vehicle']['plates'],
            'estado_viaje': 'FINALIZADO', 'gasto_total': '268.99', 'saldo': '300.01',
            'fondos_entregados': {'efectivo': '569.00', 'transferencia': '0.00'},
            'gastos': [
                {'id': 1, 'origen': source, 'categoria': category, 'concepto': category,
                 'fecha': service['schedule']['date'], 'forma_pago': pay, 'monto': amount}
                for source, category, pay, amount in [
                    ('recarga', 'GASOLINA', 'EFECTIVO', '199.99'),
                    ('gasto', 'CASETA', 'TAG', '69.00'),
                ]
            ],
        }
        self.server.rows = [dict(receipt, id=4, viaje_id=100, gastos=[], gasto_total='0.00'), receipt]
        first = self.client.get(self.preview, {'limite': 1}, secure=True).json()
        self.assertEqual(first['next_cursor'], '4')
        page = self.client.get(self.preview, {'despues_de': first['next_cursor'], 'limite': 1},
                               secure=True).json()
        self.assertEqual(page['trips'][0]['difference'], '0.00')
        self.assertEqual(page['count'], 2)
        return {'receipt': 8, 'selection': {i['external_id']: i['signature'] for i in page['items']}}

    def submit(self, payload):
        self.client.get(self.panel, secure=True)
        return self.client.post(self.save_url, payload, content_type='application/json',
                                secure=True, HTTP_ORIGIN='https://testserver',
                                HTTP_X_CSRFTOKEN=self.client.cookies['csrftoken'].value)

    def test_service_to_expenses_and_close(self):
        self.assertEqual(self.client.get(self.preview, secure=True).json()['items'], [])
        payload = self.selection()
        self.assertEqual(self.client.post(self.save_url, payload, content_type='application/json',
                                          secure=True).status_code, 403)
        self.assertEqual(self.submit(payload).json()['created_count'], 2)
        self.assertEqual(self.server.queries[-1], (7, 1))
        self.assertEqual(self.submit(payload).json()['skipped_count'], 2)
        self.assertEqual(self.client.get(self.panel, secure=True).context['expenses_total'], Decimal('268.99'))
        rows = self.client.get(self.preview, secure=True).json()['items']
        self.assertTrue(all(r['already_imported'] and 'signature' not in r for r in rows))
        self.visit.estado_documentacion = ReporteVisita.ESTADO_FINALIZADA
        self.visit.save()
        self.assertEqual(self.services_data(), [])
        self.assertEqual(self.report.admin_expenses.count(), 2)

    def test_failed_revalidation_and_recovery(self):
        payload = self.selection()
        self.server.unavailable = True
        self.assertEqual(self.submit(payload).status_code, 400)
        self.assertEqual(len(self.services_data()), 1)
        self.server.unavailable = False
        self.trust = False
        self.assertIn('HTTPS', self.submit(payload).json()['error'])
        self.assertFalse(ReportExpense.objects.exists())
        self.trust = True
        self.assertEqual(self.submit(payload).json()['created_count'], 2)

    def test_tokens_cannot_be_interchanged(self):
        result = self.parque.get(self.services, secure=True, HTTP_AUTHORIZATION='Bearer simulated-expenses')
        self.assertEqual(result.status_code, 401)
        with self.settings(EXTERNAL_EXPENSES_API_TOKEN='simulated-services'):
            response = self.client.get(self.preview, secure=True)
            self.assertIn('401', response.json()['error'])
            self.assertNotContains(response, 'simulated-services', status_code=400)
        self.assertFalse(ReportExpense.objects.exists())
