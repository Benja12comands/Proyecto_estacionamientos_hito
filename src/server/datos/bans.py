import datetime

from pydantic import BaseModel, Field

# Un ban (Bloqueo) de una patente, incluye información extra
class Ban(BaseModel):
    razon: str = "Sin razon indicada"
    fecha: datetime.datetime = Field(default_factory=datetime.datetime.now)  # ahora es la fecha real del bloqueo, en vez de una singular instancia
    activo: bool = True
    
        
