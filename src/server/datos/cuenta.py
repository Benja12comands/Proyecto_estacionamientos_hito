from enum import  IntEnum
from pydantic import BaseModel
# Enumeración para facilitar legibilidad y organización de codigo
class Rol(IntEnum):
    OTRO = 1
    ADMIN = 2
    PROPIETARIO = 3
    

# Una cuenta de administrador/propietario
class Cuenta(BaseModel):
    id: str
    password: str
    correo: str | None
    rol: Rol
    est_corresponde: int | None
    habilitado: bool = True
    
    # Antigua función, se termino verificando en el momento necesario con comparación donde se necesitara.
    def verificar(self, password: str) -> bool:
        if self.password == password:
            return True
        return False