from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Optional

from pydantic import TypeAdapter

from server.datos import cuenta, dia as diam
from server.datos import bans as bansm, correo as correom, cuenta as cuentam

class BaseDeDatos:
    dias: dict[str, diam.Dia] # ["10-12-2026"; dia"]
    bans: dict[str, bansm.Ban] # [Patente, ban]
    cuentas: dict[str, cuentam.Cuenta]
    def __init__(self):
        self.dias = dict()
        self.bans = dict()
        self.cuentas = dict()
    
    def _correo_propietario(self, estacionamiento: int) -> str | None:
        # Primero el propietario de ese estacionamiento
        for c in self.cuentas.values():
            if c.rol == cuentam.Rol.PROPIETARIO and c.est_corresponde == estacionamiento and c.correo:
                return c.correo
        # Si no tiene, se avisa al primer admin con correo
        for c in self.cuentas.values():
            if c.rol == cuentam.Rol.ADMIN and c.correo:
                return c.correo
        return None
    # Inicializa por primera vez, popula por dos semanas, cuentas por defecto
    def inicializar(self):
        file_path = Path("./archivado")
        if file_path.is_dir():
            return
        file_path.mkdir()
        
        self._inicializar_cuentas()
        self.popular_dos_semanas()
        self.guardar_todo()
        
    # Crea las cuentas por defecto
    def _inicializar_cuentas(self):
        self.crear_cuenta("admin", "admin", rol=cuenta.Rol.ADMIN)
        for i in range(46):
            nombre = f"E{f"0{i}" if i < 10 else f"{i}"}"
            self.crear_cuenta(nombre, nombre, cuentam.Rol.PROPIETARIO, None, i)
    
    # Crea dos semanas de fechas
    def popular_dos_semanas(self):
        hoy = datetime.now()

        fechas = [(hoy + timedelta(days=i)).strftime("%d-%m-%Y") for i in range(14)]

        for fecha in fechas:
            if not self.fecha_existe(fecha):
                self.crear_dia(fecha)

    # Obitene una cuenta, solo se utiliza algunas veces
    def get_cuenta(self, usuario: str, password: str) -> Optional[cuentam.Cuenta]:
        cuenta = self.cuentas.get(usuario)
        if not cuenta:
            return None
        if cuenta.password != password:
            # Si no corresponde la contraseña retorna nada
            return None
        
        return cuenta
        
    
    # Marca el estacionamiento como admin o propietario
    def marcar_estacionamiento_propietario(self, usuario: str, password: str, estacionamiento: int, fecha: str, inicio: int, fin: int, estado: diam.Estado) -> tuple[bool, set[str] | None]:
        # Revisar si el usuario corresponde
        cuenta_usuario = self.cuentas.get(usuario)
        if not cuenta_usuario or not cuenta_usuario.verificar(password):
            return False, None
        
        # Revisar si corresponde el estacionamiento
        if cuenta_usuario.est_corresponde - 1 != estacionamiento and not cuenta_usuario.rol == cuentam.Rol.ADMIN:
            return False, None
        
        # Si no existe el dia, volver
        dia = self.dias.get(fecha);
        if not dia:
            return False, None
        
        # El estacionamiento seleccionado
        estacionamiento_tomado = dia.get_estacionamiento_indice(estacionamiento)
        if not estacionamiento_tomado:
            return False, None
        # Cualquier reserva que se sobreescribio, si existen
        reservas_previas = estacionamiento_tomado.retornar_reservas(inicio, fin)
        
        # Marcar el estado
        estacionamiento_tomado.marcar_estado(inicio, fin, estado);
        return True, reservas_previas
    
    # Devuelve una lista de los estacionamientos en una fecha
    def retornar_estacionamientos_fecha(self, fecha: str)-> list[diam.Estacionamiento] | None:
        dia_tomado = self.dias.get(fecha)
        if not dia_tomado:
            return None
        
        return dia_tomado.estacionamientos
    
    # Revisa si una fecha existe en el diccionario de dias
    def fecha_existe(self, fecha: str) -> bool:
        return fecha in self.dias
    
    
        
    # Reservar estacionamientos de la perspectiva del cliente
    def reservar_estacionamientos_cliente(self, nombre: str, patente: str, correo: str,
                                          estacionamiento: int, fecha: str, inicio: int, fin: int) -> bool:

        # Verificaciones de ser correctas
        if patente in self.bans:
            return False

        dia = self.dias.get(fecha)
        if not dia:
            return False

        estacionamiento_tomado = dia.get_estacionamiento_indice(estacionamiento)
        if not estacionamiento_tomado:
            return False

        if not estacionamiento_tomado.revisar_estado(inicio, fin, diam.Estado.LIBRE):
            return False

        # Marcar como reservado
        estacionamiento_tomado.marcar_estado(inicio, fin, diam.Estado.RESERVADO,
                                             reservado_por=f"{patente}|{correo}|{nombre}")

        # Enviar correo al propietario
        correom.avisar_reserva(correo, nombre, patente, correo,
                                 estacionamiento_tomado.id, fecha, inicio, fin)
        return True

    
    # Cancela una reserva si los datos corresponden.
    def cancelar_reserva_cliente(self, nombre: str, patente: str, correo: str,
                                estacionamiento: int, fecha: str, inicio: int, fin: int) -> bool:
        if patente in self.bans:
                return False
        dia = self.dias.get(fecha)
        if not dia:
            return False
        estacionamiento_tomado = dia.get_estacionamiento_indice(estacionamiento)
        if not estacionamiento_tomado:
            return False
        if not estacionamiento_tomado.verificar_reserva(patente, correo, nombre, inicio, fin):
            return False
        estacionamiento_tomado.marcar_estado(inicio, fin, diam.Estado.LIBRE,
                                             reservado_por=None)

        return True
    
    # Crea una cuenta y la añade al diccionario de cuentas
    def crear_cuenta(self, usuario: str, contraseña: str, rol: cuentam.Rol,
                     correo: str | None = None, est_corresponde: int | None = None):
        self.cuentas[usuario] = cuentam.Cuenta(id=usuario, 
                                               password=contraseña, 
                                               rol=rol,
                                               correo=correo,
                                               est_corresponde=est_corresponde)
    
    # Crea un día y lo añade a su diccionario
    def crear_dia(self, fecha: str):
        self.dias[fecha] = diam.Dia()
        
    # Guarda los dias con un adaptador de Pydantic
    def guardar_dias(self):
        adapter = TypeAdapter(dict[str, diam.Dia])
        with open(".\\archivado\\dias.json", "wb") as f:
             f.write(adapter.dump_json(self.dias))
    
    # Guarda las cuentas con un adaptador de Pydantic
    def guardar_cuentas(self):
            adapter = TypeAdapter(dict[str, cuentam.Cuenta])
            with open(".\\archivado\\cuentas.json", "wb") as f:
                 f.write(adapter.dump_json(self.cuentas))
    
    # Guarda los bans con un adaptador de Pydantic
    def guardar_bans(self):
            adapter = TypeAdapter(dict[str, bansm.Ban])
            with open(".\\archivado\\bans.json", "wb") as f:
                 f.write(adapter.dump_json(self.bans))
    
    # Guarda todas las variables anteriores
    def guardar_todo(self):
        self.guardar_dias()
        self.guardar_bans()
        self.guardar_cuentas()
        
    # Funciones para cargar lo anterior, tambien utilizan modelos de Pydantic para verificar
    def importar_dias(self):
        with open(".\\archivado\\dias.json", "r") as f:
            data_json = json.load(f)
        adapter = TypeAdapter(dict[str, diam.Dia])
        try:
            self.dias = adapter.validate_python(data_json)
            
        except Exception as e:
            print("Error importando información de dias", e)
    
    def importar_bans(self):
            with open(".\\archivado\\bans.json", "r") as f:
                data_json = json.load(f)
            adapter = TypeAdapter(dict[str, bansm.Ban])
            try:
                self.bans = adapter.validate_python(data_json)
                
            except Exception as e:
                print("Error importando información de bans", e)
                
    def importar_cuentas(self):
            with open(".\\archivado\\cuentas.json", "r") as f:
                data_json = json.load(f)
            adapter = TypeAdapter(dict[str, cuentam.Cuenta])
            try:
                self.cuentas = adapter.validate_python(data_json)
                
            except Exception as e:
                print("Error importando información de cuentas", e)
                
    def importar_todo(self):
        self.importar_dias()
        self.importar_bans()
        self.importar_cuentas()