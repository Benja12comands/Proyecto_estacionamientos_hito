from server.datos import base
from server.api.root import crear_api
from server.datos.correo import avisar_reserva

def main() -> None:

    # Crea la base de datos y API y la corre.
    base_de_datos = base.BaseDeDatos();
    base_de_datos.inicializar()
    base_de_datos.importar_todo()
    app = crear_api(base_de_datos)
    # avisar_reserva("jorge.sanz.brito@gmail.com", "dsadsada", "03219321-0132", "jorge.sanz.brito@gmail.com", "E45", "12-12-12", 10, 20)
    print(base_de_datos.popular_dos_semanas())
    app.run()
