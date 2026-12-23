# Guía de Despliegue en Producción - GDS

Esta guía describe el procedimiento paso a paso para desplegar **GDS** en un servidor Linux (Ubuntu 22.04 / 24.04 LTS o Debian 12).

---

## 1. Actualizar el servidor e instalar dependencias

Conéctate vía SSH a tu servidor y ejecuta:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv git nginx mariadb-server \
                    libmysqlclient-dev pkg-config build-essential
```

---

## 2. Configurar la Base de Datos MariaDB

Inicia y asegura MariaDB:

```bash
sudo mysql_secure_installation
```

Entra a la consola de MariaDB:

```bash
sudo mysql -u root -p
```

Crea la base de datos y un usuario dedicado con codificación `utf8mb4`:

```sql
CREATE DATABASE gds_django CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'gds_user'@'localhost' IDENTIFIED BY 'TuPasswordMuySegura123!';
GRANT ALL PRIVILEGES ON gds_django.* TO 'gds_user'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

---

## 3. Descargar el código en `/var/www/gds`

```bash
sudo mkdir -p /var/www/gds
sudo chown -R $USER:$USER /var/www/gds
git clone <URL_DE_TU_REPOSITORIO> /var/www/gds
cd /var/www/gds
```

---

## 4. Crear el Entorno Virtual e Instalar Dependencias

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 5. Configurar las Variables de Entorno (`.env`)

Copia la plantilla y edita con tus datos de producción:

```bash
cp .env.example .env
nano .env
```

Asegúrate de configurar:
* `DEBUG=False`
* `SECRET_KEY=GeneraUnaClaveUnica`
* `ALLOWED_HOSTS=tudominio.com,www.tudominio.com`
* `CSRF_TRUSTED_ORIGINS=https://tudominio.com,https://www.tudominio.com`
* `DB_NAME=gds_django`
* `DB_USER=gds_user`
* `DB_PASSWORD=TuPasswordMuySegura123!`
* `DB_HOST=127.0.0.1`

---

## 6. Ejecutar Migraciones, Estáticos y Superusuario

Con el entorno virtual activado (`source .venv/bin/activate`):

```bash
# 1. Aplicar las migraciones a MariaDB
python manage.py migrate

# 2. Recopilar todos los archivos estáticos en /staticfiles/
python manage.py collectstatic --noinput

# 3. Crear el usuario Administrador del sistema
python manage.py createsuperuser
```

---

## 7. Configurar Permisos y Carpetas de Sistema

Crea los directorios necesarios y asigna permisos al usuario de Nginx (`www-data`):

```bash
# Directorio para logs
sudo mkdir -p /var/log/gds
sudo chown -R www-data:www-data /var/log/gds

# Carpetas de subidas y estáticos
sudo mkdir -p /var/www/gds/media /var/www/gds/staticfiles
sudo chown -R www-data:www-data /var/www/gds/media /var/www/gds/staticfiles
sudo chmod -R 775 /var/www/gds/media
```

---

## 8. Configurar Gunicorn como Servicio de Sistema (`systemd`)

Copia el archivo de servicio incluido:

```bash
sudo cp /var/www/gds/deploy/gds.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start gds
sudo systemctl enable gds
```

Verifica que el servicio esté corriendo:

```bash
sudo systemctl status gds
```

---

## 9. Configurar el Servidor Web Nginx

Copia la plantilla de Nginx y edita el nombre de tu dominio:

```bash
sudo cp /var/www/gds/deploy/nginx.conf /etc/nginx/sites-available/gds
sudo nano /etc/nginx/sites-available/gds
```
*(Cambia `midominio.com` por tu dominio o IP)*

Habilita el sitio y reinicia Nginx:

```bash
sudo ln -s /etc/nginx/sites-available/gds /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

---

## 10. Activar Certificado SSL Gratuito (HTTPS) con Certbot

Es obligatorio para habilitar la cámara, geolocalización GPS y Service Worker en dispositivos móviles de los técnicos:

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d tudominio.com -d www.tudominio.com
```

Certbot renovará automáticamente tus certificados antes de que expiren.

---

## Comandos Útiles de Mantenimiento

* **Ver logs de la aplicación:**
  ```bash
  sudo tail -f /var/log/gds/error.log
  sudo journalctl -u gds -f
  ```
* **Reiniciar el sistema tras cambios en el código:**
  ```bash
  cd /var/www/gds
  git pull
  source .venv/bin/activate
  python manage.py migrate
  python manage.py collectstatic --noinput
  sudo systemctl restart gds
  ```

