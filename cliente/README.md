# Cliente aplicación de reservas

## Uso

Primero instalar [UV](https://docs.astral.sh/uv/) para instalar y manejar
dependencias. Una vez instalado correr 'uv sync' en el directorio. Por ultimo
correr 'uv run textual run client:AppReservas'

## Descripción

Un cliente para manejar estacionamientos con la abilidad de manejar y reservar
dependiendo del tipo de usuario. Con login para administradores y propietarios.
La mayoria de la logica ocurre dentro del backend, este cliente permite
accederlo de una manera facil sin necesitar acceder a los puntos de la API
directamente.

## Tecnologia

Utiliza la libreria Textual para generar una interfaz grafica dentro de la misma
terminal, y con posibilidad de exporte web también. Esta libreria permite
estilar y crear una interfaz interactiva para el usuario con poco problema,
permitiendonos crear un punto medio entre aplicación web y terminal.

Para comunicarse con el backend utiliza la libreria más comun para este caso de
uso, HTTPX, la cual entrega funciones ligeras y faciles de utilizar para tratar
con comunicación web en http(s). Como request, get, post, etc. Que permiten
enviar un cuerpo y recibir de vuelta uno también.

## Que mejorar

La libreria Textual es nueva para los integrantes de nuestro equipo por lo cual
existen bastantes puntos de mejoras que no podremos haber visto. La
visualización de disponibilidad podria ser mejor, revisar estacionamiento uno
por uno se vuelve exhausto.
