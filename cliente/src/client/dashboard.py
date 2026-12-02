"""
Dashboard de gestión (extensión tecnológica, opción A).

Uso (con el servidor corriendo en localhost:5000):
    uv run textual run client.dashboard:Dashboard

- Lee los datos desde la misma API que usa el cliente (GET /estacionamientos/<fecha>).
- Cada INTERVALO segundos vuelve a consultar y recalcula KPI y gráficos:
  una reserva, cancelación o bloqueo hecho desde el cliente aparece solo.
- Filtros: período, estacionamiento y día de la semana.
"""
import asyncio
from datetime import datetime, timedelta

import httpx
from textual.app import App, ComposeResult
from textual.containers import Grid, Horizontal
from textual.widgets import Footer, Header, Label, Select, Static
from textual_plotext import PlotextPlot

from client import kpi

API = "http://localhost:5000"
INTERVALO = 5.0  # segundos entre actualizaciones automáticas
COLOR = (66, 133, 244)  # un solo color para todas las barras

PERIODOS = [
    ("Últimas 4 semanas", (-28, -1)),
    ("Próximas 2 semanas", (0, 13)),
    ("Todo (−28 a +13 días)", (-28, 13)),
]


def miles(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")


class Tarjeta(Static):
    """Una tarjeta de KPI: nombre, valor y unidad."""

    def __init__(self, titulo: str, unidad: str, id: str):
        super().__init__(id=id, classes="tarjeta")
        self.titulo, self.unidad = titulo, unidad

    def mostrar(self, valor: str) -> None:
        self.update(f"[b]{self.titulo}[/b]\n[b $accent]{valor}[/]\n[dim]{self.unidad}[/dim]")


class Dashboard(App):
    TITLE = "Dashboard de estacionamientos"
    BINDINGS = [("r", "refrescar", "Actualizar ahora"), ("q", "quit", "Salir")]
    CSS = """
    #filtros { height: auto; padding: 0 1; }
    #filtros Select { width: 1fr; margin-right: 1; }
    #tarjetas { height: 6; padding: 0 1; }
    .tarjeta { width: 1fr; height: 5; border: round $panel; padding: 0 1; margin-right: 1; content-align: center middle; text-align: center; }
    #estado { padding: 0 2; color: $text-muted; height: 1; }
    #graficos { grid-size: 2 2; grid-rows: 1fr 1fr; padding: 0 1; }
    #g_ingreso_dia { column-span: 2; }
    PlotextPlot { border: round $panel; }
    """

    def __init__(self, api: str = API, intervalo: float = INTERVALO):
        super().__init__()
        self.api, self.intervalo = api, intervalo
        self.dias: dict[str, list[dict]] = {}
        self.resultado = kpi.Resultado()
        self.ultima_actualizacion: datetime | None = None

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="filtros"):
            yield Select([(n, i) for i, (n, _) in enumerate(PERIODOS)], value=0, allow_blank=False, id="f_periodo")
            yield Select([("Todos los estacionamientos", "")] + [(f"E{i:02d}", f"E{i:02d}") for i in range(1, 46)],
                         value="", allow_blank=False, id="f_est")
            yield Select([("Todos los días", -1)] + [(d, i) for i, d in enumerate(kpi.DIAS_SEMANA)],
                         value=-1, allow_blank=False, id="f_dia")
        with Horizontal(id="tarjetas"):
            yield Tarjeta("Ocupación", "% de bloques ofrecidos", id="k_ocupacion")
            yield Tarjeta("Ingreso", "CLP, con tope diario", id="k_ingreso")
            yield Tarjeta("Ingreso por propietario", "CLP (50 %)", id="k_propietario")
            yield Tarjeta("Reservas", "n.º", id="k_reservas")
            yield Tarjeta("Duración media", "horas por reserva", id="k_duracion")
        yield Label("Cargando…", id="estado")
        with Grid(id="graficos"):
            yield PlotextPlot(id="g_ingreso_dia")
            yield PlotextPlot(id="g_ocupacion_hora")
            yield PlotextPlot(id="g_ingreso_est")
        yield Footer()

    async def on_mount(self) -> None:
        await self.action_refrescar()
        self.set_interval(self.intervalo, self.action_refrescar)

    # ---------- datos ----------
    def fechas_periodo(self) -> list[str]:
        desde, hasta = PERIODOS[self.query_one("#f_periodo", Select).value][1]
        hoy = datetime.now()
        return [(hoy + timedelta(days=d)).strftime("%d-%m-%Y") for d in range(desde, hasta + 1)]

    async def leer_dias(self, fechas: list[str]) -> dict[str, list[dict]]:
        async with httpx.AsyncClient(timeout=10.0) as cliente:
            async def una(fecha):
                try:
                    r = await cliente.get(f"{self.api}/estacionamientos/{fecha}")
                    return fecha, (r.json() if r.status_code == 200 else None)
                except httpx.HTTPError:
                    return fecha, None
            respuestas = await asyncio.gather(*(una(f) for f in fechas))
        return {f: d for f, d in respuestas if d}

    async def action_refrescar(self) -> None:
        self.dias = await self.leer_dias(self.fechas_periodo())
        self.ultima_actualizacion = datetime.now()
        self.recalcular()

    # ---------- KPI y gráficos ----------
    def recalcular(self) -> None:
        est = self.query_one("#f_est", Select).value or None
        dia = self.query_one("#f_dia", Select).value
        r = kpi.calcular(self.dias, est, None if dia == -1 else dia)
        self.resultado = r

        self.query_one("#k_ocupacion", Tarjeta).mostrar(f"{r.ocupacion_pct:.1f} %".replace(".", ","))
        self.query_one("#k_ingreso", Tarjeta).mostrar(f"${miles(r.ingreso_clp)}")
        self.query_one("#k_propietario", Tarjeta).mostrar(f"${miles(r.ingreso_por_propietario_clp)}")
        self.query_one("#k_reservas", Tarjeta).mostrar(miles(r.reservas))
        self.query_one("#k_duracion", Tarjeta).mostrar(f"{r.duracion_media_h:.1f}".replace(".", ","))
        hora = self.ultima_actualizacion.strftime("%H:%M:%S") if self.ultima_actualizacion else "—"
        self.query_one("#estado", Label).update(
            f"Actualizado {hora} · {len(self.dias)} días leídos desde {self.api} · "
            f"se actualiza cada {self.intervalo:g} s")

        g = self.query_one("#g_ingreso_dia", PlotextPlot)
        g.plt.clear_figure()
        fechas = list(r.ingreso_por_fecha)
        etiquetas = [f[:5] for f in fechas]
        g.plt.bar(etiquetas, [v / 1000 for v in r.ingreso_por_fecha.values()], color=COLOR, width=0.6)
        g.plt.title("Ingreso diario (miles de CLP)")
        g.plt.xticks(list(range(1, len(etiquetas) + 1))[::3], etiquetas[::3])
        g.refresh()

        g = self.query_one("#g_ocupacion_hora", PlotextPlot)
        g.plt.clear_figure()
        horas = [f"{h:02d}" for h in r.ocupacion_por_hora]
        g.plt.bar(horas, list(r.ocupacion_por_hora.values()), color=COLOR, width=0.6)
        g.plt.title("Ocupación por hora del día (% de bloques ofrecidos)")
        g.plt.ylim(0, 100)
        g.plt.xticks(list(range(1, len(horas) + 1))[::2], horas[::2])
        g.refresh()

        g = self.query_one("#g_ingreso_est", PlotextPlot)
        g.plt.clear_figure()
        top = sorted(r.ingreso_por_estacionamiento.items(), key=lambda kv: kv[1], reverse=True)[:8]
        g.plt.bar([k for k, _ in top][::-1], [v / 1000 for _, v in top][::-1], orientation="horizontal",
                  color=COLOR, width=0.5)
        g.plt.title("Top 8 estacionamientos por ingreso (miles de CLP)")
        g.refresh()

    async def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "f_periodo":
            await self.action_refrescar()   # cambia qué fechas se piden a la API
        else:
            self.recalcular()               # filtra lo que ya está cargado


if __name__ == "__main__":
    Dashboard().run()
