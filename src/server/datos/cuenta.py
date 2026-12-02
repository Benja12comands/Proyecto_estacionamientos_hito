from enum import  IntEnum
import random
import string
from pydantic import BaseModel
import qrcode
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
    
class CodigoReserva(BaseModel):
    codigo: str 
    fecha: str
    inicio: int
    fin: int
    def generar_qr(self):
        return qrcode.make(self.codigo)
    
def generar_codigo() -> str:
    chars=string.ascii_uppercase + string.digits
    return ''.join(random.choice(chars) for _ in range(6)) + ' ' + ''.join(random.choice(chars) for _ in range(6)) 