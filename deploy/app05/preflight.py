"""Verificación de solo lectura en Linux. Sin creación ni reinicio de servicios."""
import hashlib
import json
from pathlib import Path
import ssl
import subprocess

ROOT = Path(__file__).resolve().parent
IMAGE = "sha256:cf00ec92297022c9591d2b9631c17de0e59035ed0f7df549179b9d82a52df839"
TAG = "gds-mobile-prod-web:int05-c0956cc"
CA = "57e8779abdba44e2d2f0cc5d8fbd2d165c5cf0abfcc4ce4878b460737b3a5277"


def check(ok, label):
    if not ok:
        raise SystemExit("DETENER. " + label)
    print("OK", label)


def read(*args):
    return subprocess.check_output(args, text=True).strip()


def verify_files():
    for line in (ROOT / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split()
        check(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name)


def main():
    verify_files()
    for service in ("web", "db", "nginx"):
        name = "gds-mobile-prod-" + service + "-1"
        health = read("docker", "inspect", "-f", "{{.State.Health.Status}}", name)
        check(health == "healthy", name)
    web = "gds-mobile-prod-web-1"
    check(read("docker", "inspect", "-f", "{{.Image}}", web) == IMAGE, "Imagen activa INT-05")
    check(read("docker", "image", "inspect", "-f", "{{.Id}}", TAG) == IMAGE, "Imagen de retorno")
    mounts = json.loads(read("docker", "inspect", "-f", "{{json .Mounts}}", web))
    paths = {m["Destination"] for m in mounts}
    check(not any(p in ("/", "/app", "/app/mobile_api") or p.startswith("/app/mobile_api/")
                  for p in paths), "Código de la imagen sin montajes superpuestos")
    check("/app/private_apks" in paths, "Almacenamiento de actualizaciones")
    ca = Path("/etc/gds-tls/reportes/gds-ca.crt")
    check(hashlib.sha256(ssl.PEM_cert_to_DER_cert(ca.read_text())).hexdigest() == CA, "CA de Android")
    cert = "/etc/gds-tls/reportes/reportes.crt"
    subprocess.run(["openssl", "verify", "-CAfile", str(ca), "-verify_ip", "10.255.100.34", cert], check=True)
    subprocess.run(["openssl", "x509", "-in", cert, "-noout", "-checkend", "2592000"], check=True)
    print("Revisión terminada. Ningún servicio actualizado.")


if __name__ == "__main__":
    main()
