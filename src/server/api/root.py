from datetime import datetime
from typing import Optional

from flask import Flask, Response, jsonify, request
from pydantic import TypeAdapter, BaseModel, ValidationError

from server.datos import bans
from server.datos.base import BaseDeDatos
from server.datos.cuenta import Rol
from server.datos.dia import Estacionamiento, Estado

def bloque_a_hora(bloque):
    return f"{bloque // 2:02d}:{(bloque % 2) * 30:02d}"

class Aplicacion(Flask):
    base_data: BaseDeDatos
    

def crear_api(base: BaseDeDatos) -> Flask:
    app = Aplicacion(__name__)
    app.base_data = base
    
    # Estacionamientos retorna el mismo dia
    # Estacionamientos/fecha/ retorna un dia en particular
    # Estacionamients/fecha/estacionamiento retorna un estacionamiento en un dia en particular
    @app.get('/estacionamientos')
    @app.get('/estacionamientos/<string:fecha>')
    @app.get('/estacionamientos/<string:fecha>/<int:estacionamiento_id>')
    def get_estacionamientos(fecha: Optional[str] = None, estacionamiento_id: Optional[int] = None):
       
        
        if fecha == None:
            fecha = datetime.now().strftime("%d-%m-%Y")
        
        if not app.base_data.fecha_existe(fecha):
            return {'message': "No existe"}, 404
        
        estacionamientos = app.base_data.retornar_estacionamientos_fecha(fecha)
        
        if not estacionamientos:
            return {'message': "No existe"}, 404
        
        if estacionamiento_id and (estacionamiento_id < 0 or estacionamiento_id > 45):
            return {'message': 'ID no valida'}, 400
        if estacionamiento_id:
            json_string = estacionamientos[estacionamiento_id].model_dump_json()
            return Response(json_string, mimetype='application/json')   
        
        # Retorna como json la info de estacionamiento para enviarla
        adapter = TypeAdapter(list[Estacionamiento])
        json_string = adapter.dump_json(estacionamientos).decode("utf-8")
        return Response(json_string, mimetype='application/json')   
        
    # Funciona como autenticación, y entrega información sobre el mismo usuario
    @app.post("/me")
    def info_usuario():
        try:
            data = request.get_json()
            payload = InfoLogin.model_validate(data)  
        except ValidationError as e:
            return {"Formato Invalido": e.errors()}, 400
        except Exception:
            return {"error": "Formato Invalido"}, 400
        
        usuario = app.base_data.get_cuenta(payload.usuario, payload.password)
        if not usuario:
            return {"error": "not found"}, 404
        
        # Información del usuario
        respuesta = {
            "id": usuario.id,
            "correo": usuario.correo,
            "rol": usuario.rol,
            "estacionamiento": usuario.est_corresponde
        }
        return jsonify(respuesta), 200
    
    
    # Para administradores propietarios
    @app.post('/estacionamientos/<string:fecha>/<int:estacionamiento_id>/marcar')
    def marcar_estacionamiento(fecha: str, estacionamiento_id: int):
        try:
            data = request.get_json()
            payload = Marcar.model_validate(data)  
        except ValidationError as e:
            return {"Formato Invalido": e.errors()}, 400
        except Exception:
            return {"error": "Formato Invalido"}, 400 
        
        if not app.base_data.fecha_existe(fecha):
            return {'message': "Fecha no existe"}, 404
        
        login = payload.login
        usuario = app.base_data.get_cuenta(login.usuario, login.password)
        if not usuario:
            return {"error": "not found"}, 404
        print(usuario, estacionamiento_id)
        if usuario.rol != Rol.ADMIN and usuario.est_corresponde-1 != estacionamiento_id: # Si no es admin y es un propietario intentando acceder algo que no le corrsponde
            return {"error": "forbidden"}, 403
        
        if payload.inicio > payload.fin:
            return {'error': 'El sol debe salir antes de ocultarse.' }, 400
        
        # Convierte la fecha para asegurarse de no viajar al pasado.
        hora = bloque_a_hora(payload.inicio)
        fecha_unida = f"{fecha} {hora}"
        fecha_datetime = datetime.strptime(fecha_unida, "%d-%m-%Y %H:%M")
        
        print("ASDASDASD")
        if fecha_datetime < datetime.now():
            return {'error': 'No puedes viajar al pasado.' }, 400
        
        
        if (payload.inicio < 12):
                    return {'error': 'Hora no puede ser antes de las 06:00 por politica de negocio.' }, 400
                
        if payload.estado == Estado.RESERVADO:
            return {'error': 'No se puede reservar desde este endpoint.'}, 400        
        
        # Le pide a la base de datos marcar los estacionamientos
        exito, previas = app.base_data.marcar_estacionamiento_propietario(usuario.id,
                                                                          usuario.password,
                                                                          estacionamiento_id, fecha, 
                                                                          payload.inicio, payload.fin, 
                                                                          payload.estado)
        
        
        if not exito:
            return {"error": "forbidden"}, 403
        # Notificar a usuarios desplazados
        print("Desplazado a: ", previas)
        
        # Guarda la nueva información
        base.guardar_dias()
        
        # Formatea la respuesta a la llamada
        estado = "Liberado" if payload.estado == Estado.LIBRE else "Bloqueado"
        return Response(f"{estado} de {bloque_a_hora(payload.inicio)} a {bloque_a_hora(payload.fin)}", 200);
    
    # End point para las reservas
    @app.post('/estacionamientos/<string:fecha>/<int:estacionamiento_id>/reservar')
    def reservar_estacionamiento(fecha: str, estacionamiento_id: int):
        
        # Verifica y convierte los modelos en información
        try:
            data = request.get_json()
            payload = Reserva.model_validate(data)  
        except ValidationError as e:
            return {"Formato Invalido": e.errors()}, 400
        except Exception:
            return {"error": "Formato Invalido"}, 400 
        # Se asegura que los inputs sean validos
        if not app.base_data.fecha_existe(fecha):
            return {'message': "Fecha no existe"}, 404
        
        if payload.reservador.patente in app.base_data.bans:
            return {'error': 'No es posible reservar'}, 403
        
        if payload.inicio > payload.fin:
            return {'error': 'Inicio no puede ocurrir despues de final.' }, 400
        
        # Se asegura de no viajar al pasado, pero para reservas.
        hora = bloque_a_hora(payload.inicio)
        fecha_unida = f"{fecha} {hora}"
        fecha_datetime = datetime.strptime(fecha_unida, "%d-%m-%Y %H:%M")
        
        if fecha_datetime < datetime.now():
            return {'error': 'No puedes viajar al pasado.' }, 400
        
        
        if (payload.inicio < 12):
                    return {'error': 'Hora no puede ser antes de las 06:00 por politica de negocio.' }, 400
                    
        print(payload.fin, payload.inicio, estacionamiento_id)
        reservador = payload.reservador
        exito = app.base_data.reservar_estacionamientos_cliente(reservador.nombre, reservador.patente, reservador.email, estacionamiento_id, fecha, payload.inicio, payload.fin)
        
        
        if not exito:
            return {"error": "Reserva ocupada"}, 403

        # Guarda la nueva información
        base.guardar_dias()
        return Response(f"Reservado de {bloque_a_hora(payload.inicio)} a {bloque_a_hora(payload.fin)}, correo enviado", 200);
        
    # Elimina una reserva
    @app.delete('/estacionamientos/<string:fecha>/<int:estacionamiento_id>/reservar')
    def desreservar_estacionamiento(fecha: str, estacionamiento_id: int):
        # Verificar modelo de json
        try:
            data = request.get_json()
            payload = Reserva.model_validate(data)  
        except ValidationError as e:
            return {"Formato Invalido": e.errors()}, 400
        except Exception:
            return {"error": "Formato Invalido"}, 400 
        # Evitar inputs incorrectos
        if not app.base_data.fecha_existe(fecha):
            return {'message': "Fecha no existe"}, 404
        
        if payload.reservador in app.base_data.bans:
            return {'error': 'No es posible reservar'}, 403
        
        if payload.inicio > payload.fin:
            return {'error': 'Inicio no puede ocurrir despues de final.' }, 400
        
        
        # Viaje al pasado prohibido
        hora = bloque_a_hora(payload.inicio)
        fecha_unida = f"{fecha} {hora}"
        fecha_datetime = datetime.strptime(fecha_unida, "%d-%m-%Y %H:%M")

        
        if fecha_datetime < datetime.now():
            return {'error': 'No puedes viajar al pasado.' }, 400
        
        
        if (payload.inicio < 12):
                    return {'error': 'Hora no puede ser antes de las 06:00 por politica de negocio.' }, 400
                    
        # Funcion se asegura de comparar información antes de cancelar la reserva
        reservador = payload.reservador
        exito = app.base_data.cancelar_reserva_cliente(reservador.nombre, reservador.patente, reservador.email, estacionamiento_id, fecha, payload.inicio, payload.fin)
        
        if not exito:
            return {"error": "Información no corresponde."}, 403

        #Guardar info
        base.guardar_dias()
        return Response(f"Cancelada reserva de {bloque_a_hora(payload.inicio)} a {bloque_a_hora(payload.fin)}, correo enviado", 200);
    # Para ingresos de estacionamientos
    @app.get("/ingresos")
    @app.get("/ingresos/<int:estacionamiento_id>")
    def ingresos_estacionamiento_especifico(estacionamiento_id: Optional[int] = None):
        # Comprobar cuerpo de la request.
        try:
            data = request.get_json()
            payload = InfoLogin.model_validate(data)  
        except ValidationError as e:
            return {"Formato Invalido": e.errors()}, 400
        except Exception:
            return {"error": "Formato Invalido"}, 400 
        
        # Verificar que el usuario existe y que tiene los permisos necesarios si intenta acceder otros 
        usuario = app.base_data.get_cuenta(payload.usuario, payload.password)
        if not usuario:
            return {"error": "not found"}, 404
        
        if usuario.rol != Rol.ADMIN and usuario.est_corresponde != estacionamiento_id:
            return {"error": "forbidden"}, 403
        
        if not estacionamiento_id and usuario.rol != Rol.ADMIN:
            return {"error": "forbidden"}, 403
        
        # Obtiene la fecha actual
        fecha_actual = datetime.now().date()
        bloques_a_la_fecha = 0;
        

        # Si un propietario pide ingresos, y no es admin, y tiene asociado, y no intento ingresos de un estacionamiento especifico, automaticamente escoger el suyo
        if usuario.rol != Rol.ADMIN and usuario.est_corresponde and not estacionamiento_id:
            estacionamiento_id = usuario.est_corresponde
            
        if estacionamiento_id:
            # Suma los bloques a la fecha con una expresión de generación
            bloques_a_la_fecha = sum(
            dia.estacionamientos[estacionamiento_id].contar_bloques_reservados() for date_str, dia in app.base_data.dias.items()
                if datetime.strptime(date_str, "%d-%m-%Y").date() < fecha_actual
            )
        else:
            bloques_a_la_fecha = sum(
            dia.cuenta_total() for date_str, dia in app.base_data.dias.items()
            if datetime.strptime(date_str, "%d-%m-%Y").date() < fecha_actual
            )
        return jsonify({"bloques_totales": bloques_a_la_fecha})
    
    # Crea un nuevo ban si la cuenta comunicandose es Admin
    @app.get("/admin/ban")
    def ban():
        # Verificación
        try:
            data = request.get_json()
            payload = Ban.model_validate(data)  
        except ValidationError as e:
            return {"Formato Invalido": e.errors()}, 400
        except Exception:
            return {"error": "Formato Invalido"}, 400 
        # Verificación usuario
        login = payload.login
        usuario = app.base_data.get_cuenta(login.usuario, login.password)
        if not usuario:
            return {"error": "not found"}, 404
        
        if usuario.rol != Rol.ADMIN:
            return {"error": "forbidden"}, 403
        
        # Crear y guardar ban
        app.base_data.bans[payload.patente] = bans.Ban()
        app.base_data.guardar_bans()
        return Response()
    
    # Cambia la información de una cuenta particular
    @app.get("/admin/cambioinfo")
    def cambioinfo():
        # Verificar
        try:
            data = request.get_json()
            payload = CambioInfo.model_validate(data) 
        except ValidationError as e:
            return {"Formato Invalido": e.errors()}, 400
        except Exception:
            return {"error": "Formato Invalido"}, 400 
        
        login = payload.login
        usuario = app.base_data.get_cuenta(login.usuario, login.password)
        if not usuario:
            return {"error": "not found"}, 404
        
        if usuario.rol != Rol.ADMIN:
            return {"error": "forbidden"}, 403
        
        if payload.usuario not in app.base_data.cuentas:
            return {"error": "not found"}, 404
        
        # Cambia información y la guarda
        app.base_data.cuentas[payload.usuario].habilitado = payload.habilitado       
        app.base_data.cuentas[payload.usuario].password = payload.password       
        app.base_data.guardar_cuentas()
        return Response()
    
    
    
    
    
    
    
    
    return app

    
# Modelos para formatos esperados por varios endpoints
class InfoLogin(BaseModel):
    usuario: str
    password: str

class InfoReserva(BaseModel):
    nombre: str
    patente: str
    email: str
    

class Marcar(BaseModel):
    login: InfoLogin
    inicio: int
    fin: int 
    estado: Estado
    
class Reserva(BaseModel):
    reservador: InfoReserva
    inicio: int
    fin: int 
    
class Ban(BaseModel):
    login: InfoLogin
    patente: str
    
class CambioInfo(BaseModel):
    login: InfoLogin
    usuario: str
    password: str
    habilitado: bool