from datetime import datetime, timedelta
import json
from pathlib import Path
from typing import Optional

from pydantic import TypeAdapter

from server.datos import cuenta, dia as diam
from server.datos import bans as bansm, correo as correom, cuenta as cuentam

CARPETA = Path("archivado")  # Rutas arregladas

# Reglas de negocio (modelo de negocio, sección III del informe)
TARIFA_BLOQUE = 600          # $20 por minuto x 30 minutos
TOPE_DIARIO = 10_000         # tope por estacionamiento y día
MARGEN_BLOQUES = 2           # 1 hora libre antes y después de cada reserva
DURACION_MINIMA_BLOQUES = 2  # reserva mínima de 1 hora


class BaseDeDatos:
    dias: dict[str, diam.Dia] # ["10-12-2026"; dia"]
    bans: dict[str, bansm.Ban] # [Patente, ban]
    cuentas: dict[str, cuentam.Cuenta]
    codigos: dict[str, cuentam.CodigoReserva]
    
    def __init__(self):
        self.dias = dict()
        self.bans = dict()
        self.cuentas = dict()
        self.codigos = dict()
    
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
        file_path = CARPETA
        if file_path.is_dir():
            return
        file_path.mkdir()
        
        self._inicializar_cuentas()
        self.popular_dos_semanas()
        self.guardar_todo()
        
    # Crea las cuentas por defecto
    def _inicializar_cuentas(self):
        self.crear_cuenta("admin", "admin", rol=cuenta.Rol.ADMIN)
        # Ahora la cuenta E01 es dueña del estacionamiento E01 (índice 0).
        # Antes se creaban E00 a E45 (46 cuentas para 45 estacionamientos, desfasadas en uno).
        for i in range(diam.ESTACIONAMIENTOS_POR_DIA):
            nombre = f"E{i + 1:02d}"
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
        if not cuenta.habilitado:
            # Checkeo mas facil directamente, una cuenta deshabilitada por el admin ya no puede operar
            return None
        
        return cuenta
        
    
    # Marca el estacionamiento como admin o propietario
    def marcar_estacionamiento_propietario(self, usuario: str, password: str, estacionamiento: int, fecha: str, inicio: int, fin: int, estado: diam.Estado) -> tuple[bool, set[str] | None]:
        # Revisar si el usuario corresponde
        cuenta_usuario = self.cuentas.get(usuario)
        if not cuenta_usuario or not cuenta_usuario.verificar(password) or not cuenta_usuario.habilitado:
            return False, None
        
        # Revisar si corresponde el estacionamiento
        if cuenta_usuario.est_corresponde != estacionamiento and not cuenta_usuario.rol == cuentam.Rol.ADMIN:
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
    # Devuelve (exito, motivo) para que el cliente muestre por qué se rechazó
    def reservar_estacionamientos_cliente(self, nombre: str, patente: str, correo: str,
                                          estacionamiento: int, fecha: str, inicio: int, fin: int) -> tuple[bool, str]:

        # Verificaciones de ser correctas
        if patente in self.bans and self.bans[patente].activo:
            return False, "Patente bloqueada por la administración."

        dia = self.dias.get(fecha)
        if not dia:
            return False, "Fecha no existe."

        estacionamiento_tomado = dia.get_estacionamiento_indice(estacionamiento)
        if not estacionamiento_tomado:
            return False, "Estacionamiento no existe."

        if fin - inicio + 1 < DURACION_MINIMA_BLOQUES:
            return False, "La reserva mínima es de 1 hora."

        # Disponibilidad y no superposición: todos los bloques pedidos deben estar LIBRE
        ventana = estacionamiento_tomado.ventana_libre(inicio, fin)
        if ventana is None:
            return False, "Hay bloques ocupados o bloqueados en ese rango."

        # Regla propia: 1 hora de margen tras la salida y antes del regreso del propietario
        desde, hasta = ventana
        if inicio - desde < MARGEN_BLOQUES or hasta - fin < MARGEN_BLOQUES:
            return False, "Debe quedar 1 hora libre antes y después de la reserva (margen del propietario)."

        # Marcar como reservado
        estacionamiento_tomado.marcar_estado(inicio, fin, diam.Estado.RESERVADO,
                                             reservado_por=f"{patente}|{correo}|{nombre}")
        
        nuevo_codigo = None # Crear nuevo
        while nuevo_codigo == None or nuevo_codigo in self.codigos:
            nuevo_codigo = cuentam.generar_codigo()
        codigo = cuentam.CodigoReserva(codigo=nuevo_codigo, fecha=fecha, inicio=inicio, fin=fin)
        self.codigos[nuevo_codigo] = codigo
        # Enviar correo al propietario
        destinatario = self._correo_propietario(estacionamiento)
        if destinatario:
           correom.avisar_reserva(destinatario, nombre, patente, correo,
                                 estacionamiento_tomado.id, fecha, inicio, fin)
           
        # Enviar correo al reservador
        correom.avisar_a_reservador(correo, nombre, patente, estacionamiento_tomado.id, fecha, inicio, fin, nuevo_codigo, codigo.generar_qr())
        return True, "Reservado."

    def calcular_ingresos(self, antes_de, estacionamiento: int | None = None) -> tuple[int, int]:
        bloques_total, monto_total = 0, 0
        for fecha, dia in self.dias.items():
            if datetime.strptime(fecha, "%d-%m-%Y").date() >= antes_de:
                continue
            lista = dia.estacionamientos if estacionamiento is None else [dia.get_estacionamiento_indice(estacionamiento)]
            for est in lista:
                if est is None:
                    continue
                bloques = est.contar_bloques_reservados()
                bloques_total += bloques
                monto_total += min(bloques * TARIFA_BLOQUE, TOPE_DIARIO)
        return bloques_total, monto_total

    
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
        with open(CARPETA / "dias.json", "wb") as f:
             f.write(adapter.dump_json(self.dias))
    
    # Guarda las cuentas con un adaptador de Pydantic
    def guardar_cuentas(self):
            adapter = TypeAdapter(dict[str, cuentam.Cuenta])
            with open(CARPETA / "cuentas.json", "wb") as f:
                 f.write(adapter.dump_json(self.cuentas))
    
    # Guarda los bans con un adaptador de Pydantic
    def guardar_bans(self):
            adapter = TypeAdapter(dict[str, bansm.Ban])
            with open(CARPETA / "bans.json", "wb") as f:
                 f.write(adapter.dump_json(self.bans))
    
    def guardar_codigos(self):
        adapter = TypeAdapter(dict[str, cuentam.CodigoReserva])
        with open(CARPETA / "codigos.json", "wb") as f:
             f.write(adapter.dump_json(self.codigos))
        
    # Guarda todas las variables anteriores
    def guardar_todo(self):
        self.guardar_dias()
        self.guardar_bans()
        self.guardar_cuentas()
        self.guardar_codigos()
        
    # Funciones para cargar lo anterior, tambien utilizan modelos de Pydantic para verificar
    def importar_dias(self):
        with open(CARPETA / "dias.json", "r") as f:
            data_json = json.load(f)
        adapter = TypeAdapter(dict[str, diam.Dia])
        try:
            self.dias = adapter.validate_python(data_json)
            
        except Exception as e:
            print("Error importando información de dias", e)
    
    def importar_bans(self):
            with open(CARPETA / "bans.json", "r") as f:
                data_json = json.load(f)
            adapter = TypeAdapter(dict[str, bansm.Ban])
            try:
                self.bans = adapter.validate_python(data_json)
                
            except Exception as e:
                print("Error importando información de bans", e)
                
    def importar_cuentas(self):
            with open(CARPETA / "cuentas.json", "r") as f:
                data_json = json.load(f)
            adapter = TypeAdapter(dict[str, cuentam.Cuenta])
            try:
                self.cuentas = adapter.validate_python(data_json)
                
            except Exception as e:
                print("Error importando información de cuentas", e)

    def importar_codigos(self):
            with open(CARPETA / "codigos.json", "r") as f:
                data_json = json.load(f)
            adapter = TypeAdapter(dict[str, cuentam.CodigoReserva])
            try:
                self.codigos = adapter.validate_python(data_json)
                
            except Exception as e:
                print("Error importando codigos", e)
                
    def importar_todo(self):
        self.importar_dias()
        self.importar_bans()
        self.importar_cuentas()
        self.importar_codigos()