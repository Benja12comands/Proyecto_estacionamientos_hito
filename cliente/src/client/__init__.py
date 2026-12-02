import json
from pathlib import Path
from datetime import datetime, timedelta
from enum import IntEnum
import httpx
from textual.app import App, ComposeResult
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, Header, Footer, Input, Label, Select, SelectionList, Checkbox
from textual.widgets.selection_list import Selection
from textual.screen import Screen

ARCHIVO_SESION = Path("user_session.json")

# Internal server state enum
class Estado(IntEnum):
    BLOQUEADO = 1
    LIBRE = 2
    RESERVADO = 3

class PantallaReserva(Screen):
    # Pantalla donde se reserva las horas

    def __init__(self, modo: str = "client", info_usuario: dict = None): # type: ignore
        # Inicializar variables pantalla Reserva de Textual
        super().__init__()
        # Si es admin o cliente, en este caso todos los propietarios se cuentan como admin, pero el backend realiza los checks necesarios.
        self.modo_usuario = modo 
        self.data_usuario = info_usuario or {}
        self.info_estacionamientos = []
        self.fecha_actual = ""
        self.ingresos_data = "Cargando..."
        self.raw_dates = self._generar_semana(7)

    # Generar la lista de semanas formateadas
    def _generar_semana(self, num_days: int) -> list:
        fecha = datetime.now()
        fechas = []
        for i in range(num_days):
            d = fecha + timedelta(days=i)
            # Dias en ingles por que datetime los genera en ingles
            display = d.strftime("%A, %b %d")
            # Para enviar a la API v
            formato = d.strftime("%d-%m-%Y")     
            fechas.append((display, formato))
        return fechas

    def compose(self) -> ComposeResult:
        # Titulo superior
        titulo = "Admin / Proprietario " if self.modo_usuario == "admin" else f"Portal de reservas cliente"
        
        yield Header()
        
        widgets = [
            Label(titulo, classes="title"),
            Label(f"Cuenta actual: {self.data_usuario.get('nombre', self.data_usuario.get('usuario', 'Guest'))}"),
        ]

        # Mostrar ingresos si estan disponibles
        if self.modo_usuario == "admin":
            widgets.append(Label(f"Total Ingresos: ${self.ingresos_data} CLP", id="ingresos_label", classes="ingresos-banner"))

        # Mostrar picker para fechas y parking
        widgets.extend([
            Label("Seleccionar fecha:"),
            Select(self.raw_dates, prompt="Fecha", id="date_picker"),
            Label("Seleccionar espacio de parking:"),
            Select([], prompt="Seleccionar fecha:", id="lot_picker"),
        ]) # type: ignore

        # Adicionalmente mostrar el marcador si es admin o propietario
        if self.modo_usuario == "admin":
            widgets.extend([
                Label("Estado:"),
                Select(
                    [("Libre", Estado.LIBRE), 
                     ("Bloqueado", Estado.BLOQUEADO)],
                    value=Estado.LIBRE,
                    id="admin_estado_select"
                ) # type: ignore
            ])

        # Mostrar bloques disponibles en una lista con multiples opciones de seleción
        widgets.extend([
            Label("Bloques disponibles (06:00 AM en adelante):", classes="subtitle"),
            SelectionList(id="schedule_selection"),
            Button("Confirmar reserva" if self.modo_usuario != "admin" else "Aplicar estado a selección", 
                   variant="success", id="action_btn", disabled=True),
        ]) # type: ignore
        if self.modo_usuario != "admin":
            widgets.append(Button("Cancelar mi reserva", variant="warning", id="cancel_btn", disabled=True))
        widgets.extend([
            Button("Log out", variant="error", id="logout_btn"),
        ]) # type: ignore

        # Formatear todo esto en un formato vertical
        yield Vertical(*widgets, classes="form-container")
        yield Footer()

    # Cargar datos cuando se entra a la pantalla
    async def on_mount(self) -> None:
        if self.modo_usuario == "admin":
            self.ingresos_data = await self.fetch_ingresos_api()
            try:
                # Actualizar widget the ingresos
                ingresos_widget = self.query_one("#ingresos_label", Label)
                ingresos_widget.update(f"Total Ingresos: {self.ingresos_data}")
            except Exception:
                pass

    # Obtener los ingresos del backend
    async def fetch_ingresos_api(self):
        url = "http://localhost:5000/ingresos"
        try:
            async with httpx.AsyncClient() as client:
                payload = {
                    "usuario": self.data_usuario.get("usuario", "admin"),
                    "password": self.data_usuario.get("password", "secret")
                }
                response = await client.request(url=url, method="GET", json=payload, timeout=3.0)
                if response.status_code == 200:
                    data = response.json()
                    #TODO: get per parking if not Soy Admin
                    # $600 ya que por minuto es $20, $20 * 30m = 600$bloque
                    # El servidor entrega el monto con el tope diario aplicado
                    if isinstance(data, dict) and "ingresos_clp" in data:
                        return f"${data['ingresos_clp']:,} CLP".replace(",", ".")
                    return data.get("bloques_totales", data) * 600 if isinstance(data, dict) else str(data)
        except Exception:
            pass
        return "N/A CLP"

    # Fetchea los datos de estacionamientos por fecha
    async def fetch_estacionamientos_api(self, date_str: str):
        url = f"http://localhost:5000/estacionamientos/{date_str}"
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(url, timeout=3.0)
                if response.status_code == 200:
                    return response.json()
        except Exception:
            pass

        # Retorna vacio si no se pudo obtener info
        return []

    # Funcion general para enviar información al backend
    async def api_submit_action(self, estacionamiento_id: str, fecha_string: str, indices_seleccionados: list):
        if not indices_seleccionados:
            return False, "Selecciona al menos un bloque."

        # Selecciona el mas alto y menor para la reserva, solo una reserva a la vez
        inicio = min(indices_seleccionados)
        fin = max(indices_seleccionados)

        # Cambiar el estado de un estacionamiento si es admin/propietario
        if self.modo_usuario == "admin":
            estado_val = int(self.query_one("#admin_estado_select", Select).value) # type: ignore
            url = f"http://localhost:5000/estacionamientos/{fecha_string}/{estacionamiento_id}/marcar"
            payload = {
                "login": {
                    "usuario": self.data_usuario.get("usuario", "admin"),
                    "password": self.data_usuario.get("password", "secret")
                },
                "inicio": inicio,
                "fin": fin,
                "estado": estado_val
            }
        else: # Si es cliente envia la reserva
            url = f"http://localhost:5000/estacionamientos/{fecha_string}/{estacionamiento_id}/reservar"
            payload = {
                "reservador": {
                    # Fallbacks si data no existe para los parametros, no deberia pasar idealmente, se podrian revisar en el cliente
                    "nombre": self.data_usuario.get("nombre", "Invitado"),
                    "patente": self.data_usuario.get("patente", "XYZ-123"),
                    "email": self.data_usuario.get("email", "guest@mail.com")
                },
                "inicio": inicio,
                "fin": fin
            }

        # Cual sea la request, esperar el resultado, si es OK entonces funciono, si no, seguir pero mostrar eror
        return await self._enviar("POST", url, payload)

    async def _enviar(self, metodo: str, url: str, payload: dict):
        try:
            async with httpx.AsyncClient() as client:
                response = await client.request(metodo, url, json=payload, timeout=5.0)
                if response.status_code == 200:
                    #self.info_estacionamientos = self.fetch_estacionamientos_api(self.fecha_actual) #type: ignore
                    return True, ""
                try:
                    return False, response.json().get("error", response.text)
                except Exception:
                    return False, response.text
        except Exception:
            return False, "No se pudo conectar con el servidor."

    
    async def api_cancelar_reserva(self, estacionamiento_id: int, fecha_string: str, indices_seleccionados: list):
        if not indices_seleccionados:
            return False, "Selecciona los bloques de tu reserva."
        url = f"http://localhost:5000/estacionamientos/{fecha_string}/{estacionamiento_id}/reservar"
        payload = {
            "reservador": {
                "nombre": self.data_usuario.get("nombre", ""),
                "patente": self.data_usuario.get("patente", ""),
                "email": self.data_usuario.get("email", "")
            },
            "inicio": min(indices_seleccionados),
            "fin": max(indices_seleccionados)
        }
        return await self._enviar("DELETE", url, payload)

    # Convierte de E01 a 0 por ejemplo
    def convertir_estacionamiento_formato(self, lot_id: str) -> int:
        try:
            return int(lot_id.replace("E", "")) - 1
        except ValueError:
            return -1

    # Cada vez que cambie una selección actualizar la información
    async def on_select_changed(self, event: Select.Changed) -> None:
        # Si se cambio la fecha
        if event.select.id == "date_picker":
            fecha_seleccionada = event.value
            self.fecha_actual = fecha_seleccionada
            # Notificar al usuario que las fechas estan cargando
            self.app.notify(f"Cargando información para {fecha_seleccionada}...", title="Llamada API")
            
            # Pedir estacionamientos
            self.info_estacionamientos = await self.fetch_estacionamientos_api(fecha_seleccionada) # type: ignore
            
            
            estacionamiento_picker = self.query_one("#lot_picker", Select)
            opciones = [(f"Estacionamiento {estacionamiento['id']}", estacionamiento["id"]) for estacionamiento in self.info_estacionamientos]
            estacionamiento_picker.set_options(opciones)
            estacionamiento_picker.prompt = "Estacionamiento..."
            
            # Limpia la lista para recrearla
            self.query_one("#schedule_selection", SelectionList).clear_options()

        elif event.select.id == "lot_picker": # Si se cambio el estacionamiento
            # Obtiene el seleccionador de la lista
            lista_select = self.query_one("#schedule_selection", SelectionList)
            lista_select.clear_options()
            
            
            id_seleccionada = event.value
            estacionamiento_seleccionado = next((estacionamiento for estacionamiento in self.info_estacionamientos if estacionamiento["id"] == id_seleccionada), None)
            
            if estacionamiento_seleccionado:
                INICIO = 12 
                BLOQUES_TOTALES = 48  
                
                # Añadir los horarios a la lista de seleccionados, formateado
                for idx in range(INICIO, min(len(estacionamiento_seleccionado["horarios"]), BLOQUES_TOTALES)):
                    horario = estacionamiento_seleccionado["horarios"][idx]
                    tiempo_string = self._string_tiempo(idx)
                    
                    est = int(horario["estado"])
                    disponible = (est == Estado.LIBRE)
                    
                    # Mostrar labels con colores
                    if est == Estado.LIBRE:
                        estado = f"{tiempo_string}   [green]• Libre[/green]"
                    elif est == Estado.BLOQUEADO:
                        estado = f"{tiempo_string}   [red]• Bloqueado[/red]"
                    else:
                        estado = f"{tiempo_string}   [yellow]• Reservado[/yellow]"
                    
                    # El cliente también puede seleccionar bloques reservados para cancelar su reserva
                    deshabilitado = False if self.modo_usuario == "admin" else est == Estado.BLOQUEADO
                    lista_select.add_option(Selection(estado, idx, disabled=deshabilitado))
                
                self.query_one("#action_btn", Button).disabled = False
                if self.modo_usuario != "admin":
                    self.query_one("#cancel_btn", Button).disabled = False
                
    # Convertir bloque a string, esta version tiene AM y PM 
    def _string_tiempo(self, bloque: int) -> str:
        def fmt(h, m):
            hora12 = h % 12 if h % 12 != 0 else 12
            ampm = "AM" if h < 12 else "PM"
            return f"{hora12:02d}:{m:02d} {ampm}"

        hora_comienzo = bloque // 2
        minuto_comienzo = (bloque % 2) * 30
        
        end_bloque = bloque + 1
        end_hora = (end_bloque // 2) % 24
        end_minuto = (end_bloque % 2) * 30
        
        return f"{fmt(hora_comienzo, minuto_comienzo)} - {fmt(end_hora, end_minuto)}"

    # Evento por si es necesario cambiar algo cuando se cambie la seleccion, en este caso no se termino necesitando
    def on_selection_list_selected_changed(self, event: SelectionList.SelectedChanged) -> None:
        pass

    # Cuando se presiona un boton
    async def on_button_pressed(self, event: Button.Pressed) -> None:
        # Si es el boton de salir, salir
        estacionamiento_seleccionado_raw = self.query_one("#lot_picker", Select).value
        fecha_seleccionada = self.query_one("#date_picker", Select).value
        estacionamiento_seleccionado = self.convertir_estacionamiento_formato(estacionamiento_seleccionado_raw) # type: ignore
        if event.button.id == "logout_btn":
            # Eliminar sesion
            if ARCHIVO_SESION.exists():
                ARCHIVO_SESION.unlink()
            self.app.pop_screen()
        elif event.button.id == "action_btn": # Cuando el boton es una confirmación,
            # Coleccionar toda la información necesaria
            lista_seleccion = self.query_one("#schedule_selection", SelectionList)
            indices = lista_seleccion.selected
            estacionamiento_seleccionado_raw = self.query_one("#lot_picker", Select).value
            fecha_seleccionada = self.query_one("#date_picker", Select).value
            estacionamiento_seleccionado = self.convertir_estacionamiento_formato(estacionamiento_seleccionado_raw) # type: ignore
            exito, motivo = await self.api_submit_action(estacionamiento_seleccionado, fecha_seleccionada, indices) # type: ignore

            if exito:
                inicio = min(indices) if indices else 0
                fin = max(indices) if indices else 0
                self.info_estacionamientos = await self.fetch_estacionamientos_api(fecha_seleccionada) # type: ignore
                await self.on_select_changed(event=Select.Changed(self.query_one("#lot_picker", Select), estacionamiento_seleccionado_raw)) # type: ignore
                # Notificar en la aplicación
                if self.modo_usuario == "admin":
                    self.app.notify(f"Se marco el rango (inicio: {inicio}, fin: {fin}) exitosamente!", title="Exito!")
                else:
                    self.app.notify(f"Reserva confirmada: {self._string_tiempo(inicio).split(' - ')[0]} a {self._string_tiempo(fin).split(' - ')[1]}", title="Exito!")
            else:
                self.app.notify(motivo or "Error comunicando al servidor.", severity="error", title="Error")
        elif event.button.id == "cancel_btn":  
            indices = self.query_one("#schedule_selection", SelectionList).selected
            estacionamiento = self.convertir_estacionamiento_formato(self.query_one("#lot_picker", Select).value) # type: ignore
            fecha = self.query_one("#date_picker", Select).value
            exito, motivo = await self.api_cancelar_reserva(estacionamiento, fecha, indices) # type: ignore
            
            if exito:
                self.info_estacionamientos = await self.fetch_estacionamientos_api(fecha_seleccionada) # type: ignore
                await self.on_select_changed(event=Select.Changed(self.query_one("#lot_picker", Select), estacionamiento_seleccionado_raw)) # type: ignore
                self.app.notify("Reserva cancelada.", title="Exito!")
            else:
                self.app.notify(motivo, severity="error", title="Error")

# Pantalla para login
class PantallaLogin(Screen):
    def compose(self) -> ComposeResult:
        yield Header()
        # Layout vertical para mostrar inputs
        yield Vertical(
            Label("Admin / Propietario", classes="title"),
            Input(placeholder="Usuario", id="usuario"),
            Input(placeholder="Contraseña", password=True, id="password"),
            Button("Login", variant="primary", id="login_btn"),
            Button("Volver", variant="error", id="back_btn"),
            classes="form-container"
        )
        yield Footer()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "back_btn":
            self.app.pop_screen() # Vuelve a la pantalla anterior (admin o cliente)
        elif event.button.id == "login_btn":
            usuario = self.query_one("#usuario", Input).value
            password = self.query_one("#password", Input).value

            if not usuario or not password:
                self.app.notify("Rellena todos los espacios", severity="error")
                return
            
            user_data = {"usuario": usuario, "password": password, "role": "admin"}
            exito = await self.verificar_credenciales(user_data)
            
            if exito:
                # persistir la información de la sesión
                ARCHIVO_SESION.write_text(json.dumps(user_data))
                self.app.notify(f"Login como {usuario}!", title="Login Success")
                self.app.push_screen(PantallaReserva(modo="admin", info_usuario=user_data))
            else:
                self.app.notify("Credenciales invalidas o error de servidor", severity="error", title="Login Fallo")

    async def verificar_credenciales(self, user_data: dict) -> bool:
        # El endpoint the /me retorna información de el usuario si la info es correcta, si falla, credenciales incorrectas
        url = "http://localhost:5000/me"
       
        try:
            async with httpx.AsyncClient() as client:
                response = await client.request(url=url, method="POST", json=user_data, timeout=3.0)
                return response.status_code == 200
        except Exception as e:
            self.notify(str(e))
            return False

class PantallaCliente(Screen):
    def compose(self) -> ComposeResult:
        yield Header()
        yield Vertical(
            Label("Reserva cliente", classes="title"),
            Input(placeholder="Nombre", id="nombre"),
            Input(placeholder="Patente (License Plate)", id="patente"),
            Input(placeholder="Email", id="email"),
            Button("Subir y proceder", variant="success", id="submit_client"),
            Button("Back", variant="error", id="back_btn"),
            classes="form-container"
        )
        yield Footer()

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "back_btn": # Volver a la pantalla de inicio
            self.app.pop_screen()
        elif event.button.id == "submit_client": # Si se siguio, verificar y seguir a pagina de reservas
            nombre = self.query_one("#nombre", Input).value
            patente = self.query_one("#patente", Input).value
            email = self.query_one("#email", Input).value

            if not nombre or not patente or not email:
                self.app.notify("Debe rellenar todo", severity="error")
                return

            data_usuario = {"nombre": nombre, "patente": patente, "email": email, "role": "client"}
            ARCHIVO_SESION.write_text(json.dumps(data_usuario))
            self.app.notify("Datos clientes guardados!", title="Exitoso")
            self.app.push_screen(PantallaReserva(modo="client", info_usuario=data_usuario))


class PantallaBienvenida(Screen):
    def compose(self) -> ComposeResult:
        yield Header()
        # Layout simple de botones para escoger
        yield Vertical(
            Label("Portal de estacionamientos", classes="title"),
            Label("Escoger tipo de usuario:"),
            Button("Admin/Propietario", variant="primary", id="go_admin"),
            Button("Cliente", variant="success", id="go_client"),
            classes="menu-container"
        )
        yield Footer()

    async def on_mount(self) -> None:
        if ARCHIVO_SESION.exists():
            try:
                info_usuario = json.loads(ARCHIVO_SESION.read_text())
                if info_usuario.get("role") == "admin":
                    url = "http://localhost:5000/me"
                    async with httpx.AsyncClient() as client:
                        response = await client.request(url=url, method="POST", json={"usuario": info_usuario.get("usuario"), "password": info_usuario.get("password")}, timeout=2.0)
                        if response.status_code != 200:
                            ARCHIVO_SESION.unlink()
                            return
                
                self.app.notify("Restaurando sesión...", title="Session")
                modo = "admin" if info_usuario.get("role") == "admin" else "client"
                self.app.push_screen(PantallaReserva(modo=modo, info_usuario=info_usuario))
            except Exception:
                pass

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "go_admin":
            self.app.push_screen(PantallaLogin())
        elif event.button.id == "go_client":
            self.app.push_screen(PantallaCliente())

# CSS para que se vea mejor la terminal
class AppReservas(App):
    CSS = """
    Screen {
        align: center middle;
    }
    .form-container, .menu-container {
        width: 75;
        height: auto;
        border: solid $accent;
        padding: 2;
        background: $surface;
    }
    .title {
        text-style: bold;
        text-align: center;
        margin-bottom: 1;
        color: $text;
    }
    .subtitle {
        margin-top: 1;
        margin-bottom: 1;
        text-style: bold;
        color: $accent;
    }
    .ingresos-banner {
        background: $boost;
        color: $success;
        text-style: bold;
        text-align: center;
        padding: 1;
        margin-bottom: 1;
        border: solid $success;
    }
    Input, Select, SelectionList, Checkbox {
        margin-bottom: 1;
    }
    SelectionList {
        height: 10;
        border: solid $panel;
        background: $boost;
    }
    Button {
        width: 100%;
        margin-top: 1;
    }
    """

# Comenzar en la pantalla de bienvenida
    def on_mount(self) -> None:
        self.push_screen(PantallaBienvenida())

if __name__ == "__main__":
    app = AppReservas()
    app.run()