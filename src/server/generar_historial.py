"""
Uso:
    uv run historial                 # 28 días pasados + 14 futuros, semilla 2026
    uv run historial --forzar        # reemplaza archivado/ si ya existe

Cómo se construye (supuestos, ver anexo D del informe):
- Calibrado con lo observado en la primera entrega: en días hábiles queda libre cerca del
  42,5 % de los bloques entre 06:00 y 24:00; la salida se concentra entre 07:30 y 08:30,
  la mayoría vuelve desde las 17:00 y el viernes hay menos disponibilidad.
- Lunes a jueves: 17 % no ofrece; el resto sale entre 07:30 y 08:30 y vuelve entre 17:00 y 18:30.
- Viernes: 30 % no ofrece; el resto vuelve entre 16:00 y 17:30.
- Sábado y domingo (sin datos en la primera entrega, supuesto): 30 % ofrece entre 10:00 y 18:00.
- La demanda apunta a ocupar cerca del 60 % de los bloques ofrecidos (escenario base).
- Las reservas pasan por las mismas funciones del servidor, así que cumplen
  todas sus reglas: sin superposición, 1 hora de margen y mínimo de 1 hora.
"""
import argparse
import random
import shutil
from datetime import datetime, timedelta

from server.datos import base as basem
from server.datos import bans as bansm
from server.datos import correo
from server.datos.dia import Estado

NOMBRES = ["Ana", "Luis", "Camila", "Diego", "Valentina", "Matías", "Fernanda", "Tomás",
           "Javiera", "Benjamín", "Catalina", "Sebastián", "Isidora", "Joaquín", "Antonia"]
LETRAS = "BCDFGHJKLPRSTVWXYZ"


def patente(rng: random.Random) -> str:
    return "".join(rng.choice(LETRAS) for _ in range(4)) + f"{rng.randint(10, 99)}"


def ventana_propietario(rng: random.Random, dia_semana: int) -> tuple[int, int] | None:
    """Bloques [salida, regreso - 1] que el propietario deja libres, o None si no ofrece."""
    if dia_semana <= 3:
        if rng.random() < 0.17:
            return None
        salida = rng.choice([15, 16, 16, 17])          # 07:30 a 08:30
        regreso = rng.choice([34, 35, 36, 36, 37])      # 17:00 a 18:30
    elif dia_semana == 4:
        if rng.random() < 0.30:
            return None
        salida = rng.choice([15, 16, 16, 17])
        regreso = rng.choice([32, 33, 34, 35])          # 16:00 a 17:30
    else:
        if rng.random() > 0.30:
            return None
        salida = rng.choice([20, 22, 24])
        regreso = rng.choice([30, 32, 34, 36])
    return salida, regreso - 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera un historial ficticio en archivado/")
    parser.add_argument("--dias-pasados", type=int, default=28)
    parser.add_argument("--dias-futuros", type=int, default=14)
    parser.add_argument("--semilla", type=int, default=2026)
    parser.add_argument("--demanda", type=float, default=0.60, help="ocupación objetivo de los bloques ofrecidos")
    parser.add_argument("--hoy", help="fecha de referencia dd-mm-aaaa (por defecto, hoy)")
    parser.add_argument("--forzar", action="store_true", help="reemplaza archivado/ si existe")
    args = parser.parse_args()

    if basem.CARPETA.exists():
        if not args.forzar:
            raise SystemExit("archivado/ ya existe. Usa --forzar para reemplazarlo.")
        shutil.rmtree(basem.CARPETA)

    correo.enviar_correo = lambda *a, **k: None  # nunca se envían correos al generar datos
    rng = random.Random(args.semilla)
    hoy = datetime.strptime(args.hoy, "%d-%m-%Y") if args.hoy else datetime.now()

    bd = basem.BaseDeDatos()
    bd.inicializar()  # crea archivado/, cuentas por defecto y 14 días desde hoy
    clientes = [(rng.choice(NOMBRES), patente(rng)) for _ in range(120)]

    total_ofrecidos = total_reservados = 0
    for d in range(-args.dias_pasados, args.dias_futuros):
        fecha_dt = hoy + timedelta(days=d)
        fecha = fecha_dt.strftime("%d-%m-%Y")
        if not bd.fecha_existe(fecha):
            bd.crear_dia(fecha)
        # Los días futuros lejanos tienen menos reservas hechas todavía
        factor = 1.0 if d < 0 else max(0.15, 1.0 - d / args.dias_futuros)
        for indice in range(len(bd.dias[fecha].estacionamientos)):
            ventana = ventana_propietario(rng, fecha_dt.weekday())
            if ventana is None:
                continue
            duenio = next(c for c in bd.cuentas.values() if c.est_corresponde == indice)
            bd.marcar_estacionamiento_propietario(duenio.id, duenio.password, indice, fecha,
                                                  ventana[0], ventana[1], Estado.LIBRE)
            ofrecidos = ventana[1] - ventana[0] + 1
            meta = ofrecidos * min(0.95, max(0.0, rng.gauss(args.demanda, 0.15))) * factor
            reservados = 0
            for _ in range(40):
                if reservados >= meta:
                    break
                largo = rng.randint(10, 18) if rng.random() < 0.35 else rng.randint(2, 6)
                inicio = rng.randint(ventana[0] + 2, max(ventana[0] + 2, ventana[1] - 2 - largo + 1))
                nombre, pat = rng.choice(clientes)
                ok, _ = bd.reservar_estacionamientos_cliente(nombre, pat, f"{nombre.lower()}.{pat.lower()}@example.com",
                                                             indice, fecha, inicio, inicio + largo - 1)
                if ok:
                    reservados += largo
            total_ofrecidos += ofrecidos
            total_reservados += reservados

    # Control de calibración: % de bloques 06:00-24:00 libres en días hábiles pasados
    habiles = [f for f in bd.dias if datetime.strptime(f, "%d-%m-%Y").weekday() < 5
               and datetime.strptime(f, "%d-%m-%Y") < hoy.replace(hour=0, minute=0)]
    no_bloq = sum(1 for f in habiles for e in bd.dias[f].estacionamientos for h in e.horarios[12:48] if h.estado != Estado.BLOQUEADO)
    print(f"Disponibilidad en días hábiles pasados: {no_bloq / (len(habiles) * 45 * 36):.1%} (primera entrega: 42,5 %)")

    for pat in rng.sample([p for _, p in clientes], 2):
        bd.bans[pat] = bansm.Ban(razon="Exceso de tiempo reiterado (dato ficticio)")

    bd.guardar_todo()
    print(f"Historial creado en {basem.CARPETA.resolve()}")
    print(f"Días: {len(bd.dias)} | bloques ofrecidos: {total_ofrecidos} | reservados: {total_reservados} "
          f"({total_reservados / max(1, total_ofrecidos):.1%})")


if __name__ == "__main__":
    main()
