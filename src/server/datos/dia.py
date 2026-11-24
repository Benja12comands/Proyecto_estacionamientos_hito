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
    
    
class Estacionamiento(BaseModel):
    id: str
    horarios: list[Horario] =  Field(default_factory=list)
    
    def __repr__(self) -> str:
        return str(self.horarios)
     
    # Rellenar con horarios
    @model_validator(mode='after')
    def popular_horarios(self) -> 'Estacionamiento':
        for _ in range(48):
            self.horarios.append(Horario())
        return self
            
    # Marcar el estado de inicio a fin, y marcarlo por quien si aplica.
    def marcar_estado(self, inicio: int, fin: int, estado: Estado, reservado_por: str | None = None):
        if fin > len(self.horarios) or inicio < 0:
            return None;
        
        for i in range(inicio, fin + 1):
            self.horarios[i].estado = estado
            if reservado_por != None:
                self.horarios[i].reservado_por = reservado_por;
                
    # Revisar si una seria contigua tiene ciertos estados
    def revisar_estado(self, inicio: int, fin: int, estado: Estado) -> bool:
        if fin > len(self.horarios) or inicio < 0:
            return False;
        estados = True
        for i in range(inicio, fin):
                
                if self.horarios[i].estado != estado: 
                    print(self.horarios[i])
                    estados = False
                    break
        return estados
    
    # Verifica si una reserva fue toda hecha por un usuario
    def verificar_reserva(self, patente: str, correo: str, nombre: str, inicio: int, fin: int) -> bool:
        string_comparacion = f"{patente}|{correo}|{nombre}"
        
        if fin > len(self.horarios) or inicio < 0:
            return False;
        estados = True
        for i in range(inicio, fin):
                if self.horarios[i].reservado_por != string_comparacion: 
                    estados = False
                    break
        return estados
            
    # Retorna cuales fueron reservados
    def retornar_reservas(self, inicio:int, fin: int) -> set[str]:
        reservas = set()
        for i in range(inicio, fin):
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
            if indice < 0 or indice > 49:
                        return None
                    
            return self.estacionamientos[indice];
        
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
        
        for i in range(45):
            self.estacionamientos.append(Estacionamiento(id=format(f"E{str(i + 1) if i >= 9 else "0" + str(i + 1)}")))
        return self
        