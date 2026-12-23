import json
import os
from http.client import HTTPConnection

client = HTTPConnection('127.0.0.1', 8000, timeout=5)
client.request('GET', '/api/mobile/v1/health/', headers={
    'Host': os.environ['GDS_HOST'], 'X-Forwarded-Proto': 'https',
})
response = client.getresponse()
if response.status != 200 or json.load(response).get('status') != 'ok':
    raise SystemExit(1)
