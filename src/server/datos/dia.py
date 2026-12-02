from enum import IntEnum
from typing import Optional
from pydantic import BaseModel, Field, model_validator
class Estado(IntEnum):
    BLOQUEADO = 1
    LIBRE = 2
    RESERVADO = 3
    
# Un bloque singular
class Horario(BaseModel):
    estado: Estado = Estado.BLOQUEADO
    reservado_por: Optional[str] = None

    def __repr__(self) -> str:
        return f"{self.estado} por: {self.reservado_por}"
    
    
BLOQUES_POR_DIA = 48
ESTACIONAMIENTOS_POR_DIA = 45


class Estacionamiento(BaseModel):
    id: str
    # Antes un validador agregaba 48 bloques más cada vez que se cargaba dias.json.
    horarios: list[Horario] = Field(default_factory=lambda: [Horario() for _ in range(BLOQUES_POR_DIA)])

    def __repr__(self) -> str:
        return str(self.horarios)

    # Todos los rangos son [inicio, fin] con ambos extremos incluidos,
    # igual que los envía el cliente (primer y último bloque seleccionado).
    def _rango_valido(self, inicio: int, fin: int) -> bool:
        return 0 <= inicio <= fin < len(self.horarios)

    # Marcar el estado de inicio a fin, y marcarlo por quien si aplica.
    def marcar_estado(self, inicio: int, fin: int, estado: Estado, reservado_por: str | None = None):
        if not self._rango_valido(inicio, fin):
            return None

        for i in range(inicio, fin + 1):
            self.horarios[i].estado = estado
            # Si el bloque deja de estar reservado se borra quién lo tenía
            self.horarios[i].reservado_por = reservado_por if estado == Estado.RESERVADO else None

    # Revisar si una seria contigua tiene ciertos estados
    def revisar_estado(self, inicio: int, fin: int, estado: Estado) -> bool:
        if not self._rango_valido(inicio, fin):
            return False
        return all(self.horarios[i].estado == estado for i in range(inicio, fin + 1))

    # El tramo que el propietario dejó disponible (bloques no BLOQUEADOS) que contiene [inicio, fin].
    # Se usa para la regla del margen: 1 hora después de que sale y 1 hora antes de que vuelve.
    # Devuelve None si algún bloque pedido no está LIBRE.
    def ventana_libre(self, inicio: int, fin: int) -> tuple[int, int] | None:
        if not self.revisar_estado(inicio, fin, Estado.LIBRE):
            return None
        a, b = inicio, fin
        while a - 1 >= 0 and self.horarios[a - 1].estado != Estado.BLOQUEADO:
            a -= 1
        while b + 1 < len(self.horarios) and self.horarios[b + 1].estado != Estado.BLOQUEADO:
            b += 1
        return a, b

    # Verifica si una reserva fue toda hecha por un usuario
    def verificar_reserva(self, patente: str, correo: str, nombre: str, inicio: int, fin: int) -> bool:
        string_comparacion = f"{patente}|{correo}|{nombre}"
        if not self._rango_valido(inicio, fin):
            return False
        return all(self.horarios[i].reservado_por == string_comparacion for i in range(inicio, fin + 1))

    # Retorna cuales fueron reservados
    def retornar_reservas(self, inicio:int, fin: int) -> set[str]:
        reservas = set()
        if not self._rango_valido(inicio, fin):
            return reservas
        for i in range(inicio, fin + 1):
            reservado = self.horarios[i].reservado_por
            if  reservado != None:
                reservas.add(reservado)
        return reservas
    
    # Cuenta bloques reservados en el estacionamiento.
    def contar_bloques_reservados(self) -> int:
        cuenta = 0;
        for bloque in self.horarios:
            if bloque.estado == Estado.RESERVADO:
                cuenta += 1;
        return cuenta
    
class Dia(BaseModel):
    estacionamientos: list[Estacionamiento] = Field(default_factory=list)

    # Conseguir un estacionamiento a partir de indice
    def get_estacionamiento_indice(self, indice: int) -> Estacionamiento | None:
            # Hay 45 estacionamientos (índices 0 a 44)
            if indice < 0 or indice >= len(self.estacionamientos):
                        return None

            return self.estacionamientos[indice]
        
    def get_estacionamiento_de_id(self, estacionamiento: str) -> Estacionamiento | None:
        if not estacionamiento.startswith("E"):
            return None
        
        num = int(estacionamiento.replace("E", "")) - 1;
        return self.get_estacionamiento_indice(num)
    
    # Contar la cantidad de bloques reservados totales
    def cuenta_total(self) -> int:
        total = 0
        for estacionamiento in self.estacionamientos:
            total += estacionamiento.contar_bloques_reservados()
        return total
        
    # Inicializar horarios
    @model_validator(mode='after')
    def popular_lista(self) -> 'Dia':
        if not self.estacionamientos:
            for i in range(ESTACIONAMIENTOS_POR_DIA):
                self.estacionamientos.append(Estacionamiento(id=f"E{i + 1:02d}"))
        return self
        