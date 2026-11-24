import datetime

from pydantic import BaseModel

# Un ban (Bloqueo) de una patente, incluye información extra
class Ban(BaseModel):
    razon: str = "Sin razon indicada"
    fecha: datetime.datetime = datetime.datetime.now()
    activo: bool = True
    
        
