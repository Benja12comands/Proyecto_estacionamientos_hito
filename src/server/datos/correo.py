from email.mime.image import MIMEImage
import io
import os
import smtplib
import threading
from email.message import EmailMessage

CORREO_EMISOR = "estacionamientos61@gmail.com"
CLAVE_APP = os.environ.get("GMAIL_APP_PASSWORD", "")  # contraseña de aplicación de Google


def bloque_a_hora(bloque: int) -> str:
    """Cada bloque dura 30 min: 0 -> 00:00, 1 -> 00:30, 16 -> 08:00, 48 -> 24:00"""
    return f"{bloque // 2:02d}:{(bloque % 2) * 30:02d}"


def _enviar(destinatario: str, asunto: str, cuerpo: str) -> None:
    try:
        msg = EmailMessage()
        msg["From"] = CORREO_EMISOR
        msg["To"] = destinatario
        msg["Subject"] = asunto
        msg.set_content(cuerpo)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as servidor:
            servidor.login(CORREO_EMISOR, CLAVE_APP)
            servidor.send_message(msg)
    except Exception as e:
        print(f"No se pudo enviar el correo a {destinatario}: {e}")


def enviar_correo(destinatario: str, asunto: str, cuerpo: str) -> None:
    # En un hilo aparte para que la reserva no se quede esperando a Gmail
    threading.Thread(target=_enviar, args=(destinatario, asunto, cuerpo)).start()


def avisar_reserva(destinatario: str, nombre: str, patente: str, correo_cliente: str,
                   estacionamiento: str, fecha: str, inicio: int, fin: int) -> None:
    asunto = f"Nueva reserva - {estacionamiento} - {patente}"
    cuerpo = (
        f"Hola,\n\n"
        f"Se reservó tu estacionamiento {estacionamiento}.\n\n"
        f"Cliente: {nombre}\n"
        f"Patente: {patente}\n"
        f"Correo del cliente: {correo_cliente}\n"
        f"Fecha: {fecha}\n"
        f"Horario: {bloque_a_hora(inicio)} a {bloque_a_hora(fin)}\n"
    )
    enviar_correo(destinatario, asunto, cuerpo)

def avisar_a_reservador(destinatario: str, nombre: str, patente: str,
                   estacionamiento: str, fecha: str, inicio: int, fin: int, codigo: str, qr_imagen) -> None:
    asunto = f"Nueva reserva - {estacionamiento} - {patente}"
    cuerpo = (
        f"Hola,\n\n"
        f"Se reservó el estacionamiento {estacionamiento}.\n\n"
        f"Cliente: {nombre}\n"
        f"Patente: {patente}\n"
        f"Fecha: {fecha}\n"
        f"Codigo: {codigo}\n"
        f'<img src="cid:codigo_qr" alt="Codigo QR estacionamiento" style="width:200px; height:200px;"/>\n'
        f"Horario: {bloque_a_hora(inicio)} a {bloque_a_hora(fin)}\n"
    )
    enviar_correo_reservador(destinatario, asunto, cuerpo, qr_imagen)
    
def _enviar_reservador(destinatario: str, asunto: str, cuerpo: str, qr) -> None:
    try:
        imagen_byte_arr = io.BytesIO()
        qr.save(imagen_byte_arr, format='PNG')
        qr_bytes = imagen_byte_arr.getvalue()
        
        msg = EmailMessage()
        msg["From"] = CORREO_EMISOR
        msg["To"] = destinatario
        msg["Subject"] = asunto
        msg.set_content(cuerpo)
        msg_image = MIMEImage(qr_bytes)
        msg_image.add_header('Content-ID', '<codigo_qr>')
        msg_image.add_header('Content-Disposition', 'inline', filename='codigo_qr.png')
        msg.add_attachment(msg_image)
        
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as servidor: #protocolo de correo (SMTP)
            servidor.login(CORREO_EMISOR, CLAVE_APP)
            servidor.send_message(msg)
    except Exception as e:
        print(f"No se pudo enviar el correo a {destinatario}: {e}")
        

def enviar_correo_reservador(destinatario: str, asunto: str, cuerpo: str, qr) -> None:
    # En un hilo aparte para que la reserva no se quede esperando a Gmail
    threading.Thread(target=_enviar_reservador, args=(destinatario, asunto, cuerpo, qr)).start()
