# Audiolibros en tu PC (Windows + tarjeta NVIDIA)

Convierte un libro (EPUB, PDF o TXT) en un audiolibro **m4b con capítulos** (o mp3 por capítulo), con voces que corren **en tu propia tarjeta**. Nada se envía a internet al usar la página; solo la instalación descarga cosas.

## Qué necesitas
- Windows 10 (21H2 o más nuevo) u 11, con tu **RTX 4070**.
- **Driver NVIDIA 580 o superior** (https://www.nvidia.com/drivers). Si es más viejo, el instalador te lo dirá.
- **16 GB de RAM** o más.
- **100 GB libres en C:** durante la instalación (después quedan ocupados unos 75 GB).
- Internet y paciencia: la primera instalación descarga unos 60 GB y puede tardar varias horas.

## Instalar (una sola vez)
1. Descarga este repositorio en una carpeta **sin espacios**, por ejemplo `C:\audiolibros-windows`: botón verde **Code > Download ZIP** y descomprime (o `git clone`).
2. Haz clic derecho en **INSTALAR.bat** > **Ejecutar como administrador** (solo la primera vez).
3. Si pide **reiniciar**, reinicia y vuelve a abrir INSTALAR.bat.
4. Si Ubuntu pide **un usuario y una contraseña**, inventa unos y **apúntalos**: la contraseña se pedirá durante la instalación.
5. Espera. Al final hace una **prueba de cada voz** y te dice cuáles funcionan.

Si se corta (internet, luz, lo que sea) o sale un error: **vuelve a abrir INSTALAR.bat**. Sigue donde se quedó, no empieza de cero. Si algo sigue fallando, mándale a Gustavo el archivo `instalacion.log` (dentro de Ubuntu: `~/audiolibros/instalacion.log`).

## Actualizar
Cuando haya mejoras: vuelve a descargar el ZIP (o `git pull`) y abre **INSTALAR.bat** otra vez. Solo actualiza el código; no vuelve a bajar lo ya instalado ni toca tus libros.

## Usar
1. Abre **INICIAR.bat**. Se abre el navegador en http://localhost:8610. Deja la ventana negra abierta mientras lo uses.
2. Elige el **idioma** del libro, luego la **voz**, sube el libro y pulsa **Subir y leer capítulos**.
3. Marca los capítulos que quieres (o todos) y pulsa **Convertir los elegidos**. Verás el avance y una estimación de tiempo por capítulo.
4. Cuando termine, descarga el **.m4b** (para el móvil: Apple Books, VLC, Smart AudioBook Player…) o los mp3.

**Voces rápidas** (Kokoro, Supertonic, AllTalk): un libro entero en pocas horas. **Lentas** (Qwen3 1,7B): puede tomar más de un día de PC encendido; mejor elige capítulos sueltos.
Mientras convierte, la tarjeta está ocupada: no juegues ni uses otros programas pesados de GPU.

## Si algo no va
- *"No veo la tarjeta NVIDIA"*: actualiza el driver y reinicia.
- *AllTalk falla*: abre Ubuntu y escribe `sudo service docker start`; la primera vez que se usa tarda un par de minutos en arrancar.
- Tus libros convertidos están en Ubuntu: `\\wsl$\Ubuntu-24.04\home\TU_USUARIO\audiolibros\app\data\web` (también se descargan desde la página).

## Desinstalar
Dentro de Ubuntu: `rm -rf ~/audiolibros` libera todo lo de este programa. (Borrar la carpeta no reduce el disco virtual de Windows al instante; es normal.)

## Licencias
El **código de este repositorio** es MIT (ver `LICENSE`). **La licencia MIT cubre solo este código**, no los modelos de voz: el instalador los descarga de sus fuentes originales y cada uno tiene la suya.
Uso **personal**, no comercial: Fish Speech 1.5 (CC-BY-NC-SA 4.0) y AllTalk/XTTS (licencia Coqui CPML) lo prohíben. Qwen3-TTS, Kokoro y VoxCPM2 son Apache-2.0; Supertonic 3 es OpenRAIL-M; StyleTTS2, según su repositorio.
