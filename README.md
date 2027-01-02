# <img src="app/static/mark.svg" width="36" alt=""> SPT Music

[![Docker y navegador](https://github.com/jgcmurcia/sptmusic/actions/workflows/test.yml/badge.svg)](https://github.com/jgcmurcia/sptmusic/actions/workflows/test.yml)

Organiza tus listas **M3U y M3U8** desde el móvil o el ordenador. Detecta duplicados, repara rutas rotas y compara el estado de spotDL con los archivos del disco. Compara grabaciones en distintos formatos con Chromaprint, actualiza Navidrome y recibe los resultados en Gotify. El panel se ejecuta en tu servidor con Docker.

**[Capturas](#capturas) · [Instalación](#instalación) · [Catálogo y novedades](#catálogo-de-spotify-y-novedades) · [Descubrir y MCP](#listas-y-descubrimiento) · [Duplicados](#comparar-versiones-y-limpiar-por-lotes) · [Huellas](#huellas-de-audio) · [Conexiones](#navidrome-y-gotify) · [Permisos](#permisos-de-escritura) · [Pegar enlace](#pegar-un-enlace-de-spotify) · [Descargas y cron](#descargas-y-cron) · [Portainer](#portainer-como-alternativa-de-despliegue) · [Primera revisión](#qué-hacer-en-la-primera-revisión)**

## Capturas

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/imagenes/biblioteca-oscura.png">
  <img src="docs/imagenes/biblioteca.png" alt="Panel de la biblioteca con los archivos de audio, el estado de las descargas y las listas que requieren revisión" width="100%">
</picture>

Capturas de Chromium con datos ficticios. Abre la biblioteca en [modo claro](docs/imagenes/biblioteca.png) o [modo oscuro](docs/imagenes/biblioteca-oscura.png).

| Biblioteca | Descargas | Programación | Conexiones |
| :---: | :---: | :---: | :---: |
| <img src="docs/imagenes/movil-biblioteca.png" width="260" alt="Resumen de la biblioteca en el móvil"> | <img src="docs/imagenes/movil-descargas.png" width="260" alt="Progreso de las listas y seguimiento de descargas"> | <img src="docs/imagenes/movil-horario.png" width="260" alt="Horario y límites de los reintentos"> | <img src="docs/imagenes/movil-conexiones.png" width="260" alt="Navidrome, Gotify y permisos de escritura"> |

<details>
<summary>Ver la comparación acústica de un FLAC y un MP3</summary>

![Huellas de audio de una misma señal codificada como FLAC y MP3](docs/imagenes/huellas.png)

En este ejemplo, las dos codificaciones de una señal de prueba obtuvieron un 97,8 % de similitud. Los otros 568 archivos contienen muestras de silencio demasiado breves para generar una huella.

</details>

<details>
<summary>Ver cómo se revisan los duplicados antes de guardar una lista</summary>

![Comparación de la lista original con la propuesta de limpieza](docs/imagenes/limpieza.png)

</details>

## Instalación

En Linux **amd64** puedes instalar la [imagen Docker 1.7.0](https://github.com/jgcmurcia/sptmusic/releases/tag/v1.7.0) sin compilar. Incluye spotDL, FFmpeg y Chromaprint. Se necesitan Git, Bash, curl, Docker Compose v2, un usuario normal con acceso a Docker y una carpeta de música existente. El análisis local funciona sin Internet después de instalar.

```bash
git clone https://github.com/jgcmurcia/sptmusic.git
cd sptmusic
MUSIC_DIR=/ruta/real/de/musica bash instalar.sh --imagen
cat datos/clave
```

Sustituye el valor de `MUSIC_DIR` por la ruta del servidor. Las instalaciones nuevas permiten **lectura y escritura** en esa carpeta. Para empezar en solo lectura añade `--lectura`.

El instalador comprueba la carpeta, genera una clave aleatoria y un archivo `.env`, carga `sptmusic:1.7.0` e inicia el servicio. Imprime la dirección del panel y el resumen si el análisis termina en los primeros diez segundos. Los análisis más largos continúan en segundo plano.

- **Imagen precompilada.** La opción `--imagen` intenta descargar `ghcr.io/jgcmurcia/sptmusic:1.7.0`. Si el registro requiere autenticación o falla, descarga la misma imagen desde GitHub Releases, verifica su suma SHA-256 y la importa con Docker. Deja espacio temporal para el archivo comprimido.
- **Compilación local.** Para compilar en el host omite `--imagen`. Se incluyen FFmpeg y Chromaprint. Añade `CON_SPOTDL=true` delante de `bash instalar.sh` para incorporar también spotDL. Durante la construcción se ejecutan las pruebas.
- **Actualización.** Si ya tienes una instalación, conserva una copia de `.env` y `datos/`, entra en la carpeta del proyecto y ejecuta `git pull --ff-only` seguido de `bash instalar.sh --imagen`. Los ajustes de acceso se mantienen y tendrás que volver a iniciar sesión.

El puerto inicial es **8787**. Se usa la IPv4 privada de salida o, cuando no se detecta, `127.0.0.1`. Revisa la dirección en la consola. Para elegir la interfaz, el puerto o una raíz de montaje que deba estar disponible, añade `BIND_IP`, `WEB_PORT` y `MUSIC_MOUNT` en la primera instalación. En un disco externo conviene indicar el punto de montaje.

```bash
MUSIC_MOUNT=/mnt/disco MUSIC_DIR=/mnt/disco/musica BIND_IP=127.0.0.1 WEB_PORT=8787 bash instalar.sh --preparar
```

El modo `--preparar` permite revisar `.env` antes de instalar. Si ya existe, se respetan sus ajustes.

El acceso web es HTTP con clave y sesión de 24 horas. Úsalo en tu red de confianza. Si usas un proxy HTTPS, conserva la cabecera Host original y sirve la aplicación desde la raíz de un subdominio. Para limitar el puerto al propio servidor configura `BIND_IP=127.0.0.1`. No abras el puerto directamente a Internet.

## Permisos de escritura

**Si actualizas una instalación anterior**, se respeta el valor guardado en `.env`. Para actualizar con Docker Compose, habilitar la escritura y conservar el motor opcional spotDL, ejecuta desde la carpeta del proyecto tras hacer una copia de `.env` y `datos/`.

```bash
git pull --ff-only
bash instalar.sh --imagen --escritura
```

Para Portainer, añade `--portainer` al instalador y sustituye el YAML del stack por el nuevo `portainer.yml`.

El instalador de Compose comprueba la raíz de la biblioteca. Para verificar una subcarpeta, abre **Configuración**, selecciona la carpeta y pulsa **Probar escritura**. El panel usa los permisos reales del contenedor para crear, reemplazar, enlazar y retirar archivos temporales. Las listas y la música quedan intactas durante la prueba.

Si falla, revisa el UID y el GID que muestra el panel, los permisos de acceso y escritura de esa carpeta, el espacio libre y la compatibilidad del disco con enlaces físicos. El instalador conserva los propietarios y permisos de la biblioteca. El sistema de archivos raíz del contenedor sigue en solo lectura.

En una instalación de Compose ya actualizada, cambia el acceso sin reconstruir la imagen. Cada orden recrea el contenedor y requiere iniciar sesión otra vez. Tus copias, el catálogo y la programación permanecen en `datos/`.

| Modo | Comando |
| --- | --- |
| Lectura y escritura | `bash permisos.sh escritura` |
| Solo lectura | `bash permisos.sh lectura` |

## Listas y descubrimiento

### Catálogo de Spotify y novedades

En **Catálogo Spotify → Añadir al catálogo**, pega el enlace de Spotify y elige un nombre. La ficha identifica si corresponde a una playlist, un artista, un álbum o una canción. Admite las variantes regionales como `/intl-es/artist/…` y las direcciones con parámetros de uso compartido. Puedes filtrar por tipo y abrir la referencia en Spotify. Guardar la ficha no consulta Spotify ni modifica tu cuenta.

[![Tipos de referencias del catálogo y botón Seguir](docs/imagenes/catalogo15.png)](docs/imagenes/catalogo15.png)

[Ver el catálogo en el móvil](docs/imagenes/catalogo15-movil.png)

- **Editar** permite cambiar el nombre, el enlace o la carpeta de referencia. Los nombres y las carpetas deben ser únicos.
- **Quitar selección** admite varias filas. Al filtrar se mantienen las marcas anteriores. Revisa la vista previa de `playlists.txt` antes de guardar. Se conservan las carpetas, el audio, las M3U y los trabajos importados.
- La sincronización de la consola se aplica a playlists. Los otros tipos son referencias del catálogo y se omiten en ese proceso. Puedes crear inventarios si esas carpetas tienen música local.

Para seguir un artista, pulsa **Seguir**, revisa el nombre artístico y confirma **Seguir y consultar**. La aplicación buscará ese nombre en MusicBrainz, incluso si todavía no tienes música del artista. No envía la URL de Spotify, las rutas de archivos ni la biblioteca a MusicBrainz. La consulta puede incluir homónimos y omitir lanzamientos que no estén en el catálogo o que tengan fechas incompletas.

**Novedades** reúne los resultados de los últimos 90 días con fecha y enlace a la ficha. Las publicaciones aparecen como nuevas hasta que pulses **Marcar como leídas**. El botón de seguimiento permite filtrar el catálogo. Las consultas automáticas se activan por artista, comparten el límite de MusicBrainz con Descubrir y reutilizan resultados durante 24 horas. Se comprueba un artista pendiente cada 90 segundos mientras el gestor está libre. Si hay un error se conservan los resultados anteriores y se programa un reintento.

Para detener las consultas elige **Novedades → Dejar de seguir**. Quitar la última referencia de ese artista también elimina su seguimiento. Restaurar el catálogo desde el historial no reactiva el envío del nombre. Puedes volver a autorizarlo con **Seguir**.

Para retirar una lista del disco, abre **Listas M3U → Retirar lista** y revisa el contenido antes de confirmar. Se conserva una copia en los datos persistentes. Para recuperarla ve a **Historial → Ver copia**. Si aparece otra lista con el mismo nombre, se bloquea la recuperación para evitar sobrescribirla.

### Recomendaciones por artista

[![Descubrir en escritorio, con artistas relacionados y selección de pistas para crear una M3U](docs/imagenes/descubrir.png)](docs/imagenes/descubrir.png)

[Ver en móvil](docs/imagenes/descubrir-movil.png) · [Ver en escritorio](docs/imagenes/descubrir.png). Capturas de Chromium con una biblioteca de prueba.

1. Abre **Descubrir**. La primera búsqueda usa los nombres con formato `Título - Artista`. Escribe parte de un nombre o selecciona uno de los artistas destacados. Los recuentos se basan en tu colección, no en estadísticas de reproducción.
2. Si las etiquetas son más fiables, pulsa **Leer etiquetas**. FFprobe se ejecuta con baja prioridad, un archivo cada vez. SQLite conserva las lecturas por versión de archivo. Puedes detener el análisis y reanudarlo. Mientras está en marcha se aplazan otros trabajos. Si un archivo no tiene etiquetas válidas, sigue disponible la interpretación por el nombre.
3. **Relacionados** muestra artistas y compositores que colaboran o aparecen en las mismas listas y carpetas. Los grupos pequeños tienen más peso. **Crear M3U** propone hasta 20 pistas propias del artista y evita repetir un título y sus intérpretes en varios formatos. Revisa la selección y guarda la M3U en la raíz de la biblioteca para conservar las rutas relativas.
4. **Novedades** consulta [MusicBrainz](https://musicbrainz.org/doc/MusicBrainz_API/Search/ReleaseGroupSearch) bajo confirmación, por nombre y periodo de 90 días. Muestra hasta 12 resultados con fecha completa y enlace a la ficha, de un máximo de 100 recibidos. Depende de la cobertura del catálogo y puede incluir homónimos. Hasta 60 peticiones por periodo de 24 horas.

### OpenRouter opcional

Para configurar la conexión ejecuta el comando dentro del despliegue. En Compose usa `docker compose exec compas python /app/openrouter_config.py`. En Portainer, si el contenedor se llama `sptmusic`, usa en la terminal del servidor

```bash
docker exec -it sptmusic python /app/openrouter_config.py
```

El asistente solicita el modelo y la clave sin mostrarla. Se propone `openai/gpt-4.1-mini`. Elige un modelo compatible con [respuestas JSON estructuradas](https://openrouter.ai/docs/guides/features/structured-outputs). El archivo `/data/openrouter.json` contiene la clave en texto plano con permisos 600. Protege las copias de seguridad y usa una clave con tope de gasto. Para quitar la conexión añade `--quitar` al comando. Recarga **Descubrir** después de cambiarla.

**Para ti → Sugerir artistas** muestra los nombres antes de la consulta. Envía al modelo el artista elegido y hasta nueve artistas de tu biblioteca. Solo se piden recomendaciones de artistas. Los lanzamientos fechados proceden de MusicBrainz. Se usa el filtro [data_collection](https://openrouter.ai/docs/guides/routing/provider-selection) en modo `deny`. La conexión puede generar costes y el proveedor puede registrar metadatos. Las sugerencias pueden contener errores. Se excluyen artistas ya reconocidos. No se descargan pistas ni se ejecutan acciones que proponga la IA.

Solo hay una consulta externa a la vez en Descubrir. Las respuestas se reutilizan durante 24 horas. Se admiten seis intentos de IA por periodo de 24 horas, incluidos los que fallan. El servicio local y sus tareas programadas de música funcionan sin esta clave.

### MCP local de solo lectura

En **Descubrir**, elige un artista y pulsa **Resumen MCP** para compartir una instantánea durante 24 horas. Incluye hasta diez nombres y los resultados de ese artista que acabas de consultar. Cada publicación sustituye la anterior. Para revocarla usa **Conectar MCP → Retirar resumen**. Al actualizar novedades o recomendaciones vuelve a compartir el resumen si quieres que el cliente vea las novedades.

El servidor [MCP por stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) arranca solo cuando lo inicia el cliente. No abre ningún puerto. Expone `perfil_musical`, `novedades` y `sugerencias`. Lee el resumen y verifica su vigencia en cada llamada. Carece de herramientas de escritura, red y descarga. El cliente puede reenviar los resultados al proveedor de IA que elijas. Comprueba los permisos del cliente antes de conectarlo.

Ejemplo para un cliente MCP de confianza en la misma máquina con acceso a Docker. Ajusta el nombre del contenedor si se llama de otra forma. Evita conceder acceso al socket de Docker a nuevos servicios.

```json
{
  "mcpServers": {
    "sptmusic": {
      "command": "docker",
      "args": ["exec", "-i", "sptmusic", "python", "-I", "/app/music_mcp.py"]
    }
  }
}
```

OpenRouter se integra directamente con el panel. Si usas un cliente con MCP y OpenRouter, configura el modelo en ese cliente y agrega el servidor anterior. Los límites de gasto del panel solo se aplican a las solicitudes iniciadas en él.

## Comparar versiones y limpiar por lotes

[![Comparación de dos grupos, con un FLAC y un MP3 elegidos y dos casillas marcadas](docs/imagenes/comparar.png)](docs/imagenes/comparar.png)

[Ver la comparación en el móvil](docs/imagenes/comparar-movil.png) · [Verla en el ordenador](docs/imagenes/comparar.png)

La casilla de la izquierda incluye el grupo en el lote. La tarjeta en verde indica qué archivo se conserva. En el ejemplo, la maqueta se queda en FLAC y para la otra grabación se ha elegido el MP3.

Desde cualquier M3U compatible, abre **Comparar versiones**. Para revisar una carpeta o toda la biblioteca ve a **Duplicados → Por calidad**. Se agrupan archivos de la misma carpeta que comparten nombre sin extensión, sin distinguir mayúsculas. Se reconoce un sufijo como ` (1)` si existe también el original sin número. Las etiquetas como «Maqueta», «Remix» o «Directo» forman parte del nombre y se conservan.

1. Elige la tarjeta que quieras conservar. La propuesta prioriza códecs sin pérdida, con preferencia por FLAC, y el bitrate entre formatos con pérdida. Los datos se leen con FFprobe y se guardan en caché. Los metadatos de un FLAC por sí solos no acreditan la calidad del original.
2. Pulsa **Revisar grupo** para una única decisión, o usa las casillas y **Revisar** para un lote. Al filtrar, la casilla superior afecta a todos los resultados elegibles, incluidas otras páginas. Los grupos marcados antes de filtrar siguen seleccionados. Revisa el contador total antes de confirmar.
3. **Solo listas** puede sustituir una ruta MP3 por el FLAC de la misma carpeta aunque la lista solo mencione el MP3. También reconoce el nombre con artista y título en orden inverso. Conserva la posición de la primera entrada y retira repeticiones con sus etiquetas asociadas. Los inventarios `.local.m3u` recuerdan la decisión mientras los archivos no cambien. Si seleccionas una M3U, solo se modifica esa lista. Si eliges una carpeta, se revisan las referencias de esa carpeta en todas las M3U. Se muestran las listas omitidas y se conserva todo el audio.
4. **Listas y disco** actualiza las M3U afectadas en toda la biblioteca y traslada las copias descartadas a la papelera. Para la retirada por lotes, ejecuta antes **Huellas de audio → Analizar huellas** o **Verificar audio**. Se exige coincidencia acústica o de contenido y confirmación de los traslados. Las huellas son orientativas. Revisa las versiones antes de confirmar.
5. **Solo individual** aparece si las duraciones difieren en más de tres segundos. Las copias podrían ser grabaciones distintas. Ninguna viene preseleccionada. Elige la que quieres conservar y pulsa **Revisar grupo**. La decisión manual permite actuar aunque las huellas no coincidan. Requiere confirmar la diferencia de duración y, si usas la papelera, confirmar además el traslado. Los archivos ilegibles siguen excluidos.
6. **Revisar cambios** distingue rutas sustituidas, entradas eliminadas, listas afectadas, archivos enviados a papelera y espacio potencialmente recuperable. La papelera sigue ocupando espacio. Cambiar de modo borra las marcas para evitar que una selección de listas pase a retirar audio.
7. **Papelera e historial** permite deshacer el lote completo mientras los destinos no hayan cambiado. Deshaz primero los lotes más recientes si comparten listas. Si se interrumpe una operación, comprueba los lotes pendientes antes de continuar.

[Ver la selección manual](docs/imagenes/versiones15.png) · [Ver el resumen de cambios](docs/imagenes/impacto15.png)

Los archivos retirados se guardan en `.sptmusic-trash` en la raíz de la música, con extensión `.bin`. Los originales de las listas, las preferencias y el registro de recuperación se guardan en `datos/calidad.sqlite3`. Conserva ambos directorios juntos al hacer copias de seguridad. No hay purga automática y los archivos siguen ocupando espacio. El traslado necesita enlaces físicos y un único sistema de archivos. Una M3U ilegible o una directiva especial afectada puede bloquear la operación para evitar referencias rotas. Solo se gestionan las listas dentro de la biblioteca que ve SPT Music.

## Huellas de audio

En **Duplicados → Huellas de audio**, pulsa **Analizar huellas**. El proceso funciona en solo lectura y puede ejecutarse sin Internet. FFmpeg y Chromaprint procesan las pistas de una en una con prioridad baja, sin enviar audio ni huellas fuera del servidor. La primera pasada puede tardar horas en bibliotecas grandes. Durante el análisis se aplazan las operaciones manuales y se pueden perder turnos del cron. Elige un periodo de poca actividad.

- El panel muestra las rutas, la duración aproximada y la similitud de cada pareja. El **Informe CSV** también incluye las propuestas. Revisa las pistas antes de hacer cualquier cambio.
- Se comparan hasta los primeros 120 segundos de grabaciones de al menos 20 segundos, con hasta 3 segundos de diferencia de duración. Se proponen parejas a partir del 90 % de bits coincidentes, ajustando pequeños desfases. Cada archivo se asocia a una referencia. Un mismo archivo con varios enlaces físicos cuenta una vez.
- Versiones en directo, introducciones comunes, silencios o recortes pueden dar falsos positivos o negativos. El porcentaje indica similitud de huellas. Para comprobar que dos archivos coinciden byte a byte usa **Archivos idénticos → Verificar audio**.
- **Detener** conserva el informe anterior y las huellas ya extraídas. **Reanudar análisis** reutiliza la caché en `datos/huellas.sqlite3`. Repite la comparación después de añadir archivos. Se omiten pistas muy cortas, vacías, ilegibles o sin señal suficiente.

## Navidrome y Gotify

Ambas conexiones son opcionales e independientes. Configúralas en el host, con el usuario del instalador, desde la carpeta del proyecto. El asistente pide la clave sin mostrarla. Se pueden usar por separado.

```bash
bash conectar.sh navidrome
bash conectar.sh gotify
```

Usa la URL base accesible desde **dentro del contenedor**. Incluye la ruta del proxy si corresponde y deja fuera los parámetros, las credenciales, `/rest` y `/message`. Por ejemplo, `http://navidrome:4533` y `http://gotify:80` solo funcionan si los contenedores comparten una red Docker y esos nombres resuelven. También puedes usar la IP privada del host con el puerto publicado. `localhost` dentro del contenedor apunta a SPT Music. Usa HTTPS de confianza cuando el tráfico salga de la red privada.

| Servicio | Credencial | Prueba en Configuración |
| --- | --- | --- |
| Navidrome | Clave de reproductor de un administrador. Pulsa Intro al pedir el usuario para usar la clave. En versiones anteriores indica usuario y contraseña. | **Comprobar** consulta el estado. **Reescanear** pide un análisis y comprueba si el servidor acepta la petición. |
| Gotify | Token de una aplicación de Gotify creada para SPT Music | **Enviar prueba** envía un único aviso al propietario de la aplicación. |

Recarga el panel después de guardar. La conexión queda activa desde el momento en que existe el archivo de configuración. SPT Music guarda las credenciales en texto plano en `datos/navidrome.conf` y `datos/gotify.conf`, con permisos 600. Protege también las copias de seguridad de `datos/`. Las credenciales se mantienen fuera del YAML y de la interfaz web. Para sustituirlas repite el asistente. Para quitar una conexión ejecuta `bash conectar.sh gotify --desconectar` o `bash conectar.sh navidrome --desconectar`.

**Navidrome** debe tener acceso a la misma biblioteca. SPT Music solicita un escaneo tras editar una M3U desde el panel, recuperar archivos o detectar cambios entre dos análisis completos del índice local. El primer arranque establece la referencia. La aceptación del escaneo no garantiza la importación de todas las M3U. Comprueba en Navidrome su configuración de listas y las rutas que ve el servidor.

**Gotify** recibe un resumen por lote con actividad, incluidas las recuperaciones manuales y programadas. Los avisos agrupan recuperadas, fallidas y canceladas. También se avisa de errores de lote o del reescaneo de Navidrome. Los lotes vacíos se omiten. Los mensajes automáticos excluyen títulos, rutas y credenciales. Un fallo de conexión aparece en Configuración y se mantienen las escrituras locales ya realizadas.

## Pegar un enlace de Spotify

Desde **Descargas → Pegar enlace** puedes procesar una canción, un álbum o una playlist sin añadirlos al catálogo. Para seguir a un artista usa **Catálogo Spotify**. [spotDL](https://spotdl.github.io/spotify-downloader/) obtiene los metadatos de Spotify y utiliza [yt-dlp](https://spotdl.github.io/spotify-downloader/installation/) para el audio de YouTube. El proveedor puede no tener una copia disponible.

<p>
  <img src="docs/imagenes/enlace-movil.png" width="290" alt="Elección de una nueva carpeta para el enlace desde el móvil">
  <img src="docs/imagenes/enlace-revision.png" width="290" alt="Revisión de la copia local antes de guardarla en la carpeta elegida">
</p>

1. Pega la dirección completa de `open.spotify.com`. Los enlaces internacionales también funcionan. Si solo hay una carpeta asociada, comprueba el destino sugerido. Puedes elegir otra o seleccionar **Nueva carpeta** y escribir un nombre de primer nivel.
2. Pulsa **Revisar enlace**. Para una canción se busca primero el identificador en los inventarios. Para un álbum o una playlist se puede usar una consulta guardada de ese enlace. Si hace falta, se consultan los metadatos con spotDL. El panel indica qué origen utilizó. Para renovar una lista registrada entra en **Descargas → Carpetas → Actualizar inventario**.
3. Comprueba el destino, el total de referencias y las pistas encontradas. El análisis compara los nombres, los colaboradores y las etiquetas ya leídas en esa carpeta. Una misma pista puede estar presente en otras carpetas. Los casos dudosos quedan fuera del lote.
4. Si hay una sola copia disponible, aparece marcada. En un álbum o playlist puedes elegir pistas individuales o marcar hasta el límite configurado en **Programar**. Tienen prioridad los archivos propios de `datos/entrada/` con la ruta relativa esperada. Para usar spotDL en lotes, incluye los identificadores de las grabaciones propias o de dominio público en `datos/permitidos.txt`, uno por línea. Con `WEB_OWN_TRACKS=true`, un enlace de una canción permite confirmar la titularidad o el dominio público para un solo intento.
5. Pulsa **Iniciar** o **Descargar una vez**. La aplicación comprueba de nuevo los archivos y permisos antes de escribir. Puedes ver el resultado en **Descargas → Actividad**. No se sustituyen archivos, se conserva la M3U y el enlace puntual no se incorpora al cron.

La vista previa se vincula a tu sesión. Caduca a los diez minutos y se invalida al cerrar el cuadro, al iniciar otra vista previa o al confirmar. En modo lectura puedes revisar el enlace sin procesar archivos. Los parámetros de uso compartido del enlace se descartan.

## Descargas y cron

**Descargas → Carpetas** reúne las carpetas con música o M3U en el primer nivel, el catálogo, los enlaces `url.txt` y los estados de spotDL. Al analizar solo se leen archivos locales. Cada fila separa los archivos de audio en disco del número de pistas de la referencia. Si hay tres copias de una pista, cuentan como tres archivos y una coincidencia. Una misma pista en varias listas cuenta una vez por aparición. **Pendientes** incluye también las rutas rotas de las M3U y puede superar las ausencias de la referencia.

[![Carpetas y referencias de spotDL](docs/imagenes/inventarios16.png)](docs/imagenes/inventarios16.png)

[Ver la vista móvil](docs/imagenes/inventarios16-movil.png) · [Comparar tres copias con el nombre invertido](docs/imagenes/inverso16.png)

1. Pulsa **Actualizar inventario** y revisa el enlace. El catálogo tiene prioridad sobre `url.txt`. Si faltan ambos, se acepta una única consulta de Spotify del estado de sincronización. Se admiten enlaces de playlist, artista, álbum y canción con un ID de 22 caracteres. La aplicación descarta los parámetros de uso compartido. Las URL de las M3U quedan fuera.
2. **Consultar** inicia una consulta de metadatos en segundo plano. La imagen con spotDL 4.6.0 recoge los títulos, artistas e identificadores de las páginas de la playlist y evita las búsquedas individuales de letras y canciones. Puedes consultar la biblioteca, analizarla y detener la consulta mientras el panel muestra el tiempo transcurrido. El límite inicial es de cinco minutos. La consulta puede estar limitada por el proveedor, la disponibilidad de la lista o las restricciones de la cuenta. Las referencias nuevas se guardan en `datos/referencias/` y solo se usan si coinciden con el enlace actual y son al menos tan recientes como el estado de spotDL. Si falla la consulta o viene vacía, se conserva la referencia anterior. Sin una referencia disponible se muestra **Sin referencia**, aunque haya música en disco.
3. **Pendientes** filtra la cola por carpeta. **Descargar** revisa las pistas con origen local o permiso permanente en esa carpeta y permite confirmar el lote. El botón **M3U** prepara un inventario `.local.m3u` con vista previa. Las descargas conservan tus M3U existentes. Puedes generar el inventario después de recuperar pistas.
4. **Comparar** abre la revisión en esa carpeta. El gestor reconoce tanto `Título - Artista` como `Artista - Título` con un único separador. Mantiene los subtítulos y las ediciones con varios separadores en grupos independientes. Si una ruta rota tiene varias alternativas en la carpeta, se bloquea la recuperación automática para evitar otra copia. Revisa las versiones y sus huellas antes de mover audio.

Los nombres de archivo y los datos de artista pueden variar. El recuento requiere archivos con contenido en la carpeta esperada. Un nombre coincidente por sí solo no garantiza que las grabaciones sean iguales.

**Descargas → Registros de spotDL** muestra los contadores de los últimos 12 registros de la consola y se actualiza cada seis segundos mientras está abierto. Es un resumen de mensajes. Los errores repetidos pueden corresponder a una misma pista. **Actividad** guarda los resultados de la cola y muestra los 100 eventos más recientes.

### Comprobar coincidencias locales

Para revisar el disco, pulsa **Biblioteca → Analizar biblioteca**. El análisis utiliza los inventarios guardados y permite revisar el resultado sin volver a consultar las listas.

1. Abre **Descargas → Coincidencias**. Verás las referencias que el gestor pudo localizar por el título completo, el artista principal y los colaboradores, el orden del nombre o las etiquetas. Las coincidencias directas de siempre cuentan en **Carpetas**. Desde la fila de una carpeta, **Coincidencias** acota la vista a esa carpeta.
2. Por ejemplo, la referencia `Vuelta - Radio Edit - Norte` puede corresponder al archivo `Norte, Sur - Vuelta - Radio Edit.flac`. Otra edición como `Norte, Sur - Vuelta - Directo.flac` queda aparte. Si el mismo título tiene varios grupos de colaboradores y faltan datos para distinguirlos, se indica **por revisar** y el cron omite esa entrada.
3. En **Descubrir → Leer etiquetas** puedes completar el índice de artistas y títulos. El gestor reutiliza las etiquetas guardadas de los archivos que siguen sin cambios. No lanza FFprobe en cada consulta de la cola.
4. Si una M3U apunta a un nombre antiguo, comprueba **Rutas rotas**. El inventario se limita a detectar que ya hay una copia en la carpeta. La reparación de la lista requiere una revisión independiente.

En **Pendientes**, el filtro **Con último error** reúne las pistas cuyo último intento falló. Los fallos más recientes se muestran primero, incluso si la autorización puntual ya caducó. Cuando una pista se localiza en disco, el historial del intento anterior sigue en **Actividad**. El orden de la vista no modifica la prioridad de los reintentos programados.

### Si una consulta se demora

- **Analizar biblioteca** vuelve a comparar el disco con las referencias locales. Puedes hacerlo sin consultar Spotify de nuevo.
- **Detener** interrumpe la consulta actual. El resultado se muestra en **Descargas → Actividad**. Si llegó al límite, revisa el aviso junto a la carpeta. El gestor solo presenta los diagnósticos que pudo identificar y descarta la salida privada del proceso.
- Si aparece un límite de solicitudes, deja pasar un tiempo antes de volver a consultar. Para un error de acceso, revisa la visibilidad de la playlist. Un tiempo de espera agotado por sí solo no identifica el motivo.
- Puedes ajustar `SPOTDL_METADATA_TIMEOUT` en la sección `environment` del servicio `compas`. Acepta valores de 30 a 1800 segundos. Si no está definido o está fuera de rango, se aplican 300 segundos. La consulta en curso reserva el motor hasta que termina o se detiene. Durante ese intervalo no se inician otros lotes.

### Conectar un catálogo y un estado anterior

Al instalar, `CATALOGO` señala el archivo de listas y `ESTADO_ANTERIOR` una carpeta que contenga `sync/` y `logs/`. Puedes dejar las dos variables sin definir. La importación copia el estado para consulta, sin modificar los originales ni reemplazar copias existentes.

```bash
MUSIC_DIR=/ruta/real/de/musica \
CATALOGO="$HOME/scripts/playlists.txt" \
ESTADO_ANTERIOR="$HOME/scripts/.spotify-manager" \
CON_SPOTDL=true bash instalar.sh
```

También puedes copiar los archivos `.spotdl` y `*_spotdl_*.log` a `datos/importados/` y pulsar **Analizar biblioteca**. El archivo `Viaje.spotdl` se asocia a la carpeta `Viaje/`. Los archivos activos de `datos/sync/` tienen prioridad sobre los importados con el mismo nombre. Se reconocen el objeto JSON con `songs` y las listas JSON de canciones. La plantilla esperada de la consola es `Título - Artista.extensión`.

Si mantienes el script anterior, puedes añadir estos valores en el servicio `compas` de Compose o Portainer, integrándolos en las secciones existentes. Sustituye la ruta de origen por la carpeta de sincronización que ya exista. El usuario del contenedor necesita acceso de lectura.

```yaml
environment:
  LEGACY_SYNC: /legacy-sync
volumes:
  - type: bind
    source: /ruta/anterior/sync
    target: /legacy-sync
    read_only: true
    bind:
      create_host_path: false
```

La fuente **Anterior** se consulta sin modificarla. Si existe una copia en `datos/importados`, se utiliza la de fecha más reciente. Un archivo del mismo nombre en `datos/sync` tiene prioridad sobre ambos. Cada carpeta se cuenta una sola vez.

### Recuperar solo lo que falta

1. Revisa **Pendientes**. Una ruta rota con una coincidencia local se deja para reparación. Las URL, los archivos ya existentes y los identificadores ambiguos se excluyen del proceso automático.
2. Para utilizar una copia propia coloca el archivo en `datos/entrada/` con la ruta relativa de destino. Por ejemplo, `datos/entrada/Viaje/Tema.wav` cubrirá `Viaje/Tema.wav` si la pista falta. Se copia sin eliminar el original.
3. La imagen precompilada incluye el motor opcional. Si compilas localmente puedes añadirlo con `CON_SPOTDL=true bash instalar.sh`. Para autorizar **solo pistas propias o de dominio público**, añade cada ID de pista de 22 caracteres a `datos/permitidos.txt`, uno por línea. El panel muestra los ID que lee del fichero de sincronización. Una dirección en una M3U no autoriza una descarga. La carpeta de entrada tiene prioridad sobre el motor.
4. Comprueba los [permisos de escritura](#permisos-de-escritura), analiza la biblioteca y prueba **Descargar** con una pista preparada. El proceso comprueba otra vez el disco antes de escribir y nunca sustituye un archivo presente.
5. Opcionalmente, `WEB_OWN_TRACKS=true` habilita una confirmación web por pista propia o de dominio público con identificador inequívoco. Cualquier usuario que haya iniciado sesión puede confirmar ese intento. La autorización se limita a ese identificador y destino, sin modificar `permitidos.txt`. En el Compose genérico está desactivada por defecto. Elige `false` si compartes el acceso y quieres que solo el administrador del servidor autorice las pistas de spotDL.
6. Abre **Programar**. El cron empieza desactivado. Revisa el disco y reintenta las ausencias autorizadas a partir de las referencias disponibles. Las consultas de metadatos nuevas se inician a mano. Elige la frecuencia, el número de intentos y el tamaño del lote. La configuración persiste en `datos/descargas.sqlite3`.

| Expresión | Ejecución en la zona configurada |
| --- | --- |
| `0 4 * * *` | Cada día a las 04:00 |
| `0 */6 * * *` | Cada seis horas a partir de medianoche |
| `30 5 * * 0` | Domingos a las 05:30 |
| `15 3 * * 1-5` | De lunes a viernes a las 03:15 |

El programador integrado utiliza cinco campos numéricos con listas, rangos y pasos. La zona inicial es `Europe/Madrid`. No requiere crontab en el host. No recupera ejecuciones perdidas si el contenedor estuvo apagado u ocupado durante todo el minuto. En el cambio de hora de otoño se evita duplicar el mismo minuto local.

Cada tanda se ejecuta en serie, con límites iniciales de 10 pistas y 3 intentos fallidos por destino. Se puede detener el lote o reintentar una pista pausada manualmente. El límite por archivo es 512 MiB y el tiempo máximo del proceso de spotDL son 10 minutos. Si el servicio está en solo lectura el cron queda inactivo. Si había un horario guardado antes de cambiar a lectura, vuelve a aplicarse al recuperar escritura.

## Portainer como alternativa de despliegue

Ejecuta estos dos comandos desde la carpeta del repositorio, en el mismo host Docker Standalone que administra Portainer.

```bash
MUSIC_DIR=/ruta/real/de/musica bash instalar.sh --imagen --portainer
cat datos/clave
```

El primero descarga la imagen, prepara los datos y crea `portainer.yml` con las rutas absolutas y los valores del servidor. No arranca una segunda instancia. En **Stacks → Add stack**, asigna el nombre `compas`, pega el contenido de ese YAML y despliega. La imagen ya está en el host, por lo que debes dejar desactivada la opción de forzar su descarga. Usa un único método de despliegue por biblioteca.

Para cambiar el montaje desde esta modalidad, ejecuta `bash permisos.sh escritura --portainer` o `bash permisos.sh lectura --portainer` y sustituye el YAML del stack por el recién generado. Vuelve a desplegar el stack.

### Actualizar la imagen directamente desde Portainer

Si prefieres que el stack descargue la [imagen pública de GHCR](https://github.com/jgcmurcia/sptmusic/pkgs/container/sptmusic), en el YAML generado sustituye únicamente los valores de `image` y `pull_policy` del servicio `compas`. Conserva las rutas absolutas, el usuario y el resto del servicio. Este fragmento muestra dónde están las dos opciones.

```yaml
services:
  compas:
    image: ghcr.io/jgcmurcia/sptmusic:1.7.0
    pull_policy: always
```

Para aplicar una versión posterior, revisa sus notas, guarda una copia de los datos, cambia la etiqueta y vuelve a desplegar. La etiqueta `latest` sigue la publicación más reciente. Si vuelves a generar el fichero con los scripts locales, tendrás que volver a elegir el registro en el YAML.

## Qué hacer en la primera revisión

1. En **Biblioteca** compara el número de archivos y listas con lo que esperas. Revisa los avisos de **Configuración** antes de quitar entradas.
2. En **Duplicados → Entradas** revisa repeticiones dentro de una misma lista. **Exportar ZIP** genera copias limpias en las subcarpetas originales, únicamente de las listas compatibles con repeticiones. No incluye música. Extrae el ZIP aparte para revisarlo. Cambiar la ubicación de una lista altera la base de sus rutas relativas.
3. En **Listas iguales** comprueba si coinciden también el orden y las apariciones. En **Compartidas** puedes ver pistas usadas en varias listas y en sus inventarios. Compartir una canción entre listas es normal.
4. Activa **Verificar audio** para comparar archivos del mismo tamaño mediante SHA-256. Se leen los candidatos y se guarda una caché local según dispositivo, inodo, tamaño y marcas temporales. Las copias exactas se muestran aparte. Los enlaces físicos al mismo inodo no suman espacio extra. Esta comparación no identifica otros formatos, etiquetas diferentes o dos grabaciones que suenan igual.
5. En **Rutas rotas**, abre la lista para revisar sugerencias. **Reparar rutas** solo prepara cambios con una coincidencia por ruta sin distinguir mayúsculas o por nombre único. Verifica cada sugerencia, especialmente si el nombre es genérico. **Quitar rotas** quita todas las referencias marcadas como perdidas de esa lista, incluso las que tienen sugerencia. Primero comprueba los volúmenes y los prefijos.
6. **Archivos de audio** permite buscar por nombre y filtrar los archivos vacíos, sin lista o en varias listas. **Informe CSV** reúne las incidencias de la biblioteca para abrirlas en una hoja de cálculo.

## Editar, combinar y recuperar listas

- Abre cualquier lista y elige **Editar** para reordenar líneas, añadir pistas o quitar entradas. Se muestran los cambios antes de confirmar. Puedes descargar el resultado en UTF-8 aunque el volumen sea de solo lectura.
- **Nueva lista** permite escribir o importar una lista. El destino es una ruta relativa a la raíz de música, por ejemplo `Rock/Favoritas.m3u8`. La carpeta debe existir.
- **Combinar** crea un archivo nuevo con referencias locales sin duplicar, en el orden mostrado. Conserva el primer bloque `#EXTINF` y adapta las rutas al directorio de destino. Las listas con referencias externas, rotas o con directivas especiales se excluyen.
- **Inventario local** incluye el audio de una carpeta y sus subcarpetas, ordenado por nombre. Los destinos son `Carpeta/Carpeta.local.m3u` y, para la raíz, `Biblioteca.local.m3u`. Se mantiene el archivo principal por separado. Navidrome puede mostrar ambos como listas distintas.
- La retirada de audio solo se realiza en **Listas y disco**, con confirmación y papelera recuperable. Al habilitar la escritura, el volumen de Docker pasa a lectura y escritura y se aplican los permisos Unix de tu usuario. El editor modifica listas M3U y M3U8. La cola solo crea archivos ausentes. Los motores opcionales de la consola operan por separado.

Cada sustitución desde el panel guarda los bytes anteriores en `datos/backups`. La escritura se realiza mediante un archivo temporal en el mismo directorio y un reemplazo atómico. Si cambian las listas o el resultado calculado después de la vista previa se rechaza la operación. **Historial → Ver copia** permite comprobar y restaurar una versión. Las creaciones no tienen una versión anterior. Los procesos ajenos al panel pueden cambiar archivos sin dejar historial. Conserva una copia independiente de la música y del directorio `datos`.

## Rutas y catálogo del script

| Ajuste | Valor de partida | Uso |
| --- | --- | --- |
| LOCAL_TZ | `Europe/Madrid` | Zona horaria del cron |
| SPOTDL_METADATA_TIMEOUT | `300` | Límite por consulta remota del inventario, en segundos |
| SPOTDL_FORMAT | `mp3` | Extensión para las nuevas pistas del manifiesto |
| MUSIC_MOUNT | Vacío | Punto de montaje que debe existir al instalar o cambiar permisos |
| MUSIC_DIR | `/srv/music` | Carpeta del host que se monta en `/music` |
| DATA_DIR | `datos` dentro del proyecto, en ruta absoluta | Montaje `/data` con clave, catálogo, caché y copias |
| APP_UID / APP_GID | Usuario y grupo del instalador | Permisos dentro del contenedor |
| MUSIC_READ_ONLY | `false` | Permite guardar en la biblioteca. Usa `true` para montar la música en solo lectura |
| WEB_PORT | `8787` | Puerto publicado en la dirección BIND_IP |
| SCAN_HOURS | `12` | Intervalo de análisis ligero. El valor cero deja el análisis al inicio y el manual |
| M3U_PREFIXES | Vacío | Otras raíces absolutas separadas por una barra vertical |

Se reconocen las rutas relativas al M3U, las absolutas con la raíz del host, `/music` y las URI locales `file://`. Para listas antiguas que empiecen por otras rutas equivalentes, configura por ejemplo `M3U_PREFIXES=/antiguo/spotify|Z:/Musica/spotify` en `.env`. Cada prefijo debe corresponder a la raíz exacta del volumen. Usa barras normales. Vuelve a crear el servicio tras cambiar ajustes con `docker compose up -d --force-recreate` o regenera el YAML de Portainer.

En la primera instalación se copia `$HOME/scripts/playlists.txt` a `datos/playlists.txt` si existe. Puedes indicar otro archivo con la variable `CATALOGO`. A partir de ahí el panel y la consola usan la nueva copia. El archivo antiguo no se sincroniza. Si está vacío, importa tu archivo desde **Catálogo Spotify → Editar catálogo** o carga la plantilla de ejemplo. Comprueba el resultado antes de guardarlo.

El catálogo acepta líneas `nombre|URL` y `nombre|URL|carpeta`. Los nombres y las carpetas deben ser únicos. La aplicación avisa de las URL repetidas. Editar el catálogo cambia referencias, sin mover carpetas ni consultar servicios externos.

## Consola y motores opcionales

La imagen principal incluye la consola de Spotify Manager v2, disponible como `spotify-manager`. Los inventarios locales de la consola usan la misma carpeta de copias que el panel y requieren escritura. Las operaciones de consola no muestran la vista previa web.

```bash
bash consola.sh local --list
bash consola.sh local --help
docker compose exec -T compas python /app/resumen.py
docker compose logs --tail 50 compas
```

Para abrir el menú original en un contenedor temporal, usa `bash consola.sh local`. También admite `--m3u NOMBRE` y `--m3u-all` para regenerar inventarios de las carpetas configuradas. La consola y el panel comparten el bloqueo de escritura. Después de una operación de consola, pulsa **Analizar biblioteca**.

La consola mantiene las integraciones con spotDL y SpotiFLAC en entornos independientes del panel. Para preparar cada entorno y consultar la ayuda usa `bash consola.sh spotdl --help` o `bash consola.sh spotiflac --help`. La opción `ambos` necesita dependencias compatibles. El primer uso construye una imagen adicional con FFmpeg. Para SpotiFLAC se espera tu propia copia de confianza con `launcher.py` y `requirements.txt` en `$HOME/scripts/spotiflac/SpotiFLAC-Command-Line-Interface`. Puedes cambiar esa ruta con `SPOTIFLAC_REPO`. La copia se monta en solo lectura y solo se usa el fichero de dependencias para la construcción. Si el proyecto necesita ficheros adicionales durante la instalación o escribir dentro de su código, habrá que adaptar esa imagen. La comprobación remota de Git puede no funcionar en un repositorio montado en solo lectura.

Utiliza estos motores exclusivamente para material autorizado. No se incluyen credenciales, archivos de música ni el repositorio externo. Usa el montaje de solo lectura descrito en Descargas para consultar estados anteriores sin incorporarlos a la sincronización de consola. Los motores externos mantienen su lógica de escritura y no pasan por el historial del editor web. Haz una copia independiente antes de usarlos. Si cambias de versión del motor, usa `RECONSTRUIR=1` al invocar la consola.

## Límites y comprobaciones

- Archivos M3U de hasta 8 MiB en UTF-8, con o sin BOM, o Windows-1252. Se conservan el formato de texto y los saltos de línea predominantes en las ediciones del servidor. El ZIP de limpieza admite hasta 64 MiB de listas antes de comprimir. Las vistas previas en pantalla muestran las primeras 2.000 líneas por columna.
- El escáner no sigue enlaces simbólicos. Las URL, las rutas fuera de las raíces conocidas y las entradas no musicales se muestran aparte. Las listas HLS se omiten. Las extensiones de audio se detectan por nombre. El análisis ligero no decodifica el audio. La comparación acústica sí decodifica una muestra local por pista.
- El índice se mantiene en memoria y se reconstruye al iniciar el servicio. Las colecciones muy grandes requieren más memoria en el servidor y en el navegador. La verificación de audio es manual para reducir la actividad de disco.
- Si falta acceso, comprueba los permisos del UID y GID de `.env`, incluidas las carpetas padre. Para editar se necesita poder crear y renombrar archivos en el directorio. Un reemplazo puede cambiar propietario, ACL o atributos extendidos. Se conservan los bits de permisos Unix normales.
- Para reproducir las comprobaciones sin Docker usa Python 3.12 con las dependencias de `requirements.txt` y ejecuta `python3 -m unittest discover -s tests -v`. Para las plantillas usa `node tests/test_ui.cjs`. Las pruebas crean archivos ficticios en carpetas temporales. Instala FFmpeg con Chromaprint y FFprobe para incluir la prueba entre formatos. Los servicios externos se simulan con servidores HTTP locales.
- Para detener el despliegue Compose ejecuta `docker compose down`. Los archivos del host permanecen. Para cambiar la clave, sustituye el contenido de `datos/clave` por una clave larga y aleatoria, protege el archivo y reinicia el contenedor.
