# GESTION DE ESTACIONAMIENTOS

Sistema para arrendar por bloques de tiempo los estacionamientos de los
residentes de un edificio, para dar un ingreso extra a los propietarios y
ofrecer una opción mas accesible a los conductores. Proyecto universitario
(USS), segunda entrega: Implementación del Sistema.

El README cubre dos partes del proyecto: server.zip (servidor: capa de datos +
API REST con Flask) Almacenamiento.py (historial de operaciones en CSV)

ESTADO: en desarrollo. El servidor tiene implementada la capa de datos (cuentas,
días, estacionamientos, reservas, cancelaciones, bans y persistencia en JSON) y
una API REST con Flask. El aviso por correo existe, pero esta desactivado en las
reservas. La carpeta client/ no forma parte de este zip.

## 1. ESTRUCTURA

server.zip pyproject.toml Proyecto uv: Python >= 3.13, flask, pydantic uv.lock
Versiones fijadas de las dependencias .python-version 3.13 .gitignore main.py
(vacío) README.md (vacío) data.json Respaldo de datos de una versión antigua (el
servidor no lo usa) src/server/ **init**.py main(): arranque del servidor api/
root.py API REST (Flask) y modelos de las peticiones datos/ base.py BaseDeDatos:
logica principal y persistencia dia.py Dia, Estacionamiento, Horario y Estado
cuenta.py Cuenta y Rol bans.py Ban (patentes bloqueadas) correo.py Aviso por
correo al propietario

Se crea al ejecutar (en la carpeta desde donde se corre el servidor): archivado/
dias.json, cuentas.json, bans.json

## 2. COMO EJECUTAR

Requisitos: Python 3.13 o superior y [uv](https://docs.astral.sh/uv/). uv sync
uv run server

El comando "server" corresponde a main() de src/server/**init**.py, que hace, en
orden:

1. inicializar() crea archivado/ solo si no existe
2. importar_todo() carga dias, bans y cuentas desde archivado/
3. crear_api() arma la aplicacion Flask
4. popular_dos_semanas() crea los días que falten (hoy + 13 días)
5. app.run() levanta el servidor (Flask, puerto 5000)

Primera ejecución: inicializar() crea las cuentas por defecto (admin/admin y E00
a E45, con usuario = contraseña), 14 días y guarda todo en archivado/. Si la
carpeta ya existe, no se vuelve a inicializar.

Nota: las rutas de guardado usan "\" (formato Windows).

## 3. COMO FUNCIONA EL TIEMPO

Cada día se divide en 48 bloques de 30 minutos (00:00 a 24:00). Las reservas y
los horarios se expresan como un rango de bloques [inicio, fin): el bloque
"inicio" se incluye y el bloque "fin" no.

La función bloque_a_hora() traduce un numero de bloque a una hora legible
(HH:MM): 0 -> 00:00, 16 -> 08:00, 48 -> 24:00.

Las fechas se escriben como texto "dd-mm-aaaa" (por ejemplo 10-12-2026).

Reglas de negocio que aplica la API:

- No se puede marcar ni reservar un rango que parta antes de las 06:00 (bloque
  12).
- No se puede marcar ni reservar un rango que parta en el pasado.

## 4. MODELO DE DATOS (modelos pydantic)

Estado (dia.py) BLOQUEADO (1), LIBRE (2) o RESERVADO (3).

Horario (dia.py) Un bloque de tiempo. Guarda su estado y "reservado_por" (con el
formato "patente|correo|nombre"). Parte en BLOQUEADO.

Estacionamiento (dia.py) Un estacionamiento (id "E01", ...) con sus 48 horarios.
Métodos: marcar_estado() cambia el estado de un rango revisar_estado() verifica
que todo un rango tenga un estado verificar_reserva() verifica que un rango este
reservado por esa patente, correo y nombre retornar_reservas() reservas
presentes en un rango contar_bloques_reservados() total de bloques RESERVADO

Dia (dia.py) Un día con 45 estacionamientos (E01 a E45). Se busca por índice
(get_estacionamiento_indice, desde 0) o por id (get_estacionamiento_de_id).
cuenta_total() suma los bloques reservados de todo el día.

Rol (cuenta.py) OTRO (1), ADMIN (2) o PROPIETARIO (3).

Cuenta (cuenta.py) id (usuario), password, correo, rol, est_corresponde (índice
del estacionamiento) y habilitado. verificar(password) compara la clave.

Ban (bans.py) razón, fecha y activo. Los bans se guardan por patente.

BaseDeDatos (base.py) Guarda dias (por fecha), bans (por patente) y cuentas (por
usuario), y expone las operaciones del sistema.

## 5. OPERACIONES PRINCIPALES (BaseDeDatos)

crear_cuenta(usuario, contraseña, rol, correo=None, est_corresponde=None)
Registra una cuenta.

get_cuenta(usuario, password) Devuelve la cuenta si usuario y contraseña
coinciden, o None.

crear_dia(fecha) / fecha_existe(fecha) / popular_dos_semanas() Crea un día nuevo
(todos los bloques parten bloqueados), consulta si existe y crea los próximos 14
días que falten.

marcar_estacionamiento_propietario(usuario, password, estacionamiento, fecha,
inicio, fin, estado) El propietario (o un admin) marca bloques como libres o
bloqueados. Valida usuario, contraseña y que el estacionamiento le corresponda.
Devuelve (exito, reservas_previas): las reservas que estaban en ese rango (los
usuarios desplazados).

retornar_estacionamientos_fecha(fecha) Devuelve los estacionamientos de un día.

reservar_estacionamientos_cliente(nombre, patente, correo, estacionamiento,
fecha, inicio, fin) Reserva un rango si la patente no esta baneada y todos los
bloques están LIBRE.

cancelar_reserva_cliente(nombre, patente, correo, estacionamiento, fecha,
inicio, fin) Libera un rango, solo si esta reservado por esa misma patente,
correo y nombre.

guardar_todo() / importar_todo() Guardan y cargan dias, bans y cuentas en
archivado/_.json (tambien hay guardar_dias, guardar_bans, guardar_cuentas y sus
equivalentes importar__).

Flujo de una reserva:

1. El propietario marca sus bloques disponibles como LIBRE.
2. El cliente pide un estacionamiento, una fecha y un rango de bloques.
3. El sistema verifica que la patente no este en bans, que el día y el
   estacionamiento existan y que todo el rango este libre.
4. Los bloques pasan a RESERVADO, guardando "patente|correo|nombre".

## 6. API REST (src/server/api/root.py)

Los estacionamientos se identifican en la URL por su índice (desde 0). Las
peticiones con cuerpo usan JSON. Respuestas de error comunes: 400 (formato o
regla invalida), 403 (sin permiso) y 404 (no existe).

Consulta GET /estacionamientos Estacionamientos de hoy. GET
/estacionamientos/<fecha> Estacionamientos de un día. GET
/estacionamientos/<fecha>/<id> Un estacionamiento en un día.

Cuenta POST /me Cuerpo: {"usuario", "password"} Devuelve id, correo, rol y
estacionamiento de la cuenta.

Propietario POST /estacionamientos/<fecha>/<id>/marcar Cuerpo: {"login":
{"usuario", "password"}, "inicio", "fin", "estado"} Marca el rango como LIBRE o
BLOQUEADO. Solo el propietario de ese estacionamiento o un admin. No acepta
RESERVADO. GET /ingresos/<id> Cuerpo: {"usuario", "password"} Total de bloques
reservados en días pasados de ese estacionamiento.

Cliente POST /estacionamientos/<fecha>/<id>/reservar Cuerpo: {"reservador":
{"nombre", "patente", "email"}, "inicio", "fin"} DELETE
/estacionamientos/<fecha>/<id>/reservar Mismo cuerpo. Cancela la reserva si los
datos coinciden.

Admin GET /admin/ban Cuerpo: {"login": {...}, "patente"} Agrega la patente a la
lista de bans. GET /admin/cambioinfo Cuerpo: {"login": {...}, "usuario",
"password", "habilitado"} Cambia la contraseña y el estado habilitado de una
cuenta.

Después de marcar, reservar y cancelar, la API guarda los dias en
archivado/dias.json.

## 8. AVISO POR CORREO (correo.py)

Envía el aviso de nueva reserva con Gmail (SMTP SSL, puerto 465) en un hilo
aparte, para que la reserva no espere al servidor de correo. Si el envió falla,
la reserva NO se anula. El aviso va al propietario del estacionamiento o, si no
tiene correo, al primer admin con correo.

La contraseña de aplicación de Google se lee desde la variable de entorno
GMAIL_APP_PASSWORD; no va escrita en el código. Windows (PowerShell):
$env:GMAIL_APP_PASSWORD = "tu-contraseña-de-aplicacion"
