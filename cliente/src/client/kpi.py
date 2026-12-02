"""
Cálculo de los 5 KPI y de las series de los 3 gráficos del dashboard.

Funciones puras: reciben los días tal como los entrega la API
(GET /estacionamientos/<fecha>) y no dependen de la interfaz, por eso
se pueden probar por separado (anexo D del informe).
"""
from dataclasses import dataclass, field
from datetime import datetime

LIBRE, RESERVADO = 2, 3
PRIMER_BLOQUE, ULTIMO_BLOQUE = 12, 47   # 06:00 a 24:00
TARIFA_BLOQUE = 600                     # $20/min x 30 min
TOPE_DIARIO = 10_000                    # por estacionamiento y día
PARTE_PROPIETARIO = 0.50
DIAS_SEMANA = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


@dataclass
class Resultado:
    ocupacion_pct: float = 0.0
    ingreso_clp: int = 0
    ingreso_por_propietario_clp: int = 0
    reservas: int = 0
    duracion_media_h: float = 0.0
    bloques_ofrecidos: int = 0
    bloques_reservados: int = 0
    propietarios_activos: int = 0
    ingreso_por_fecha: dict[str, int] = field(default_factory=dict)
    ocupacion_por_bloque: dict[int, float] = field(default_factory=dict)
    ocupacion_por_hora: dict[int, float] = field(default_factory=dict)
    ingreso_por_estacionamiento: dict[str, int] = field(default_factory=dict)


def hora_bloque(bloque: int) -> str:
    return f"{bloque // 2:02d}:{(bloque % 2) * 30:02d}"


def calcular(dias: dict[str, list[dict]], estacionamiento: str | None = None,
             dia_semana: int | None = None) -> Resultado:
    """
    dias: {"dd-mm-aaaa": [ {"id": "E01", "horarios": [{"estado": 1|2|3, "reservado_por": ...}, ...]}, ... ]}
    estacionamiento: "E01".."E45" o None (todos)
    dia_semana: 0 = lunes ... 6 = domingo, o None (todos)
    """
    r = Resultado()
    ofrecidos_bloque = {b: 0 for b in range(PRIMER_BLOQUE, ULTIMO_BLOQUE + 1)}
    reservados_bloque = dict(ofrecidos_bloque)
    activos = set()

    for fecha in sorted(dias, key=lambda f: datetime.strptime(f, "%d-%m-%Y")):
        fecha_dt = datetime.strptime(fecha, "%d-%m-%Y")
        if dia_semana is not None and fecha_dt.weekday() != dia_semana:
            continue
        ingreso_dia = 0
        for est in dias[fecha]:
            if estacionamiento and est["id"] != estacionamiento:
                continue
            ofrecidos = reservados = 0
            anterior = None
            for b in range(PRIMER_BLOQUE, min(ULTIMO_BLOQUE + 1, len(est["horarios"]))):
                h = est["horarios"][b]
                if h["estado"] in (LIBRE, RESERVADO):
                    ofrecidos += 1
                    ofrecidos_bloque[b] += 1
                if h["estado"] == RESERVADO:
                    reservados += 1
                    reservados_bloque[b] += 1
                    # una reserva = tramo continuo de bloques del mismo cliente
                    if h["reservado_por"] != anterior:
                        r.reservas += 1
                    anterior = h["reservado_por"]
                else:
                    anterior = None
            if ofrecidos:
                activos.add(est["id"])
            monto = min(reservados * TARIFA_BLOQUE, TOPE_DIARIO)
            ingreso_dia += monto
            r.ingreso_por_estacionamiento[est["id"]] = r.ingreso_por_estacionamiento.get(est["id"], 0) + monto
            r.bloques_ofrecidos += ofrecidos
            r.bloques_reservados += reservados
        r.ingreso_por_fecha[fecha] = ingreso_dia
        r.ingreso_clp += ingreso_dia

    r.propietarios_activos = len(activos)
    r.ocupacion_pct = 100 * r.bloques_reservados / r.bloques_ofrecidos if r.bloques_ofrecidos else 0.0
    r.ingreso_por_propietario_clp = round(PARTE_PROPIETARIO * r.ingreso_clp / len(activos)) if activos else 0
    r.duracion_media_h = 0.5 * r.bloques_reservados / r.reservas if r.reservas else 0.0
    r.ocupacion_por_bloque = {b: (100 * reservados_bloque[b] / ofrecidos_bloque[b] if ofrecidos_bloque[b] else 0.0)
                              for b in ofrecidos_bloque}
    r.ocupacion_por_hora = {}
    for hora in range(PRIMER_BLOQUE // 2, (ULTIMO_BLOQUE + 1) // 2):
        of = ofrecidos_bloque[2 * hora] + ofrecidos_bloque[2 * hora + 1]
        re = reservados_bloque[2 * hora] + reservados_bloque[2 * hora + 1]
        r.ocupacion_por_hora[hora] = 100 * re / of if of else 0.0
    return r
