# 🚀 Descargador Premium

Extractor de enlaces directos de hostings de archivos (Uploaded.net, Katfile, etc.) con descarga acelerada, barra de progreso y reintentos automáticos.

Usa **Selenium** para navegar los sitios, saltar temporizadores y cerrar popups de anuncios, y luego **Requests** para descargar el archivo a máxima velocidad.

---

## 📋 Requisitos

- **Python** 3.9 o superior
- **Google Chrome** instalado en el sistema (o Chromium / Edge / Brave)
- ChromeDriver se descarga **automáticamente** vía Selenium Manager (incluido en Selenium 4.6+)

---

## ⚡ Instalación

### 1. Clonar / descomprimir el proyecto

```bash
unzip descargador-premium.zip
cd descargador-premium
```

### 2. Crear entorno virtual (recomendado)

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Linux / macOS
source venv/bin/activate
```

### 3. Instalar dependencias

```bash
pip install -r requirements.txt
```

---

## 🎯 Uso

### Uso básico

```bash
python descargador_premium.py "https://uploaded.net/file/abc123"
```

El archivo se descarga en el directorio actual con el nombre auto-detectado desde la URL.

### Especificar nombre de salida

```bash
python descargador_premium.py "https://uploaded.net/file/abc123" -o mi_archivo.zip
```

### Especificar directorio de descarga

```bash
python descargador_premium.py "https://katfile.com/xyz789" -d ./descargas
```

### Mostrar ventana del navegador (debug)

```bash
python descargador_premium.py "https://uploaded.net/file/abc123" --no-headless
```

Útil para ver qué está pasando cuando un sitio no funciona como se espera.

### Modo verbose (logs detallados)

```bash
python descargador_premium.py "https://uploaded.net/file/abc123" -v
```

### Combinar opciones

```bash
python descargador_premium.py "https://katfile.com/xyz789" -o video.mp4 -d ./descargas --no-headless -v
```

---

## ⚙️ Opciones CLI

| Argumento        | Corto | Descripción                                    |
| ---------------- | ----- | ---------------------------------------------- |
| `url`            | —     | URL del archivo en el hosting (obligatorio)    |
| `--output`       | `-o`  | Nombre del archivo de salida                   |
| `--dir`          | `-d`  | Directorio de descarga (default: `.`)          |
| `--no-headless`  | —     | Muestra la ventana de Chrome                   |
| `--chrome-path`  | —     | Ruta manual al `chrome.exe` (auto si se omite) |
| `--verbose`      | `-v`  | Activa logs de depuración                      |

### Especificar Chrome manualmente

Si Chrome está instalado en una ruta no estándar:

```bash
# Vía CLI
python descargador_premium.py "URL" --chrome-path "C:\Mi Ruta\chrome.exe"

# Vía variable de entorno (Windows)
set CHROME_BINARY=C:\Mi Ruta\chrome.exe
python descargador_premium.py "URL"

# Vía variable de entorno (Linux/macOS)
export CHROME_BINARY=/opt/google/chrome/chrome
python descargador_premium.py "URL"
```

---

## 🔧 Configuración avanzada

### Agregar soporte para un nuevo hosting

Edita el diccionario `SITE_SELECTORS` en `descargador_premium.py`:

```python
SITE_SELECTORS: dict[str, list[str]] = {
    # ... selectores existentes ...
    "nuevohosting.com": [
        "a#mi-boton-descarga",
        "button.download-btn",
    ],
}
```

Los selectores se prueban en orden; el primero que sea clickeable gana.

### Ajustar constantes

| Constante              | Default  | Descripción                              |
| ---------------------- | -------- | ---------------------------------------- |
| `CHUNK_SIZE`           | 64 KB    | Tamaño de bloque de descarga             |
| `MAX_POPUP_RETRIES`    | 2        | Reintentos cerrando popups               |
| `MAX_DOWNLOAD_RETRIES` | 3        | Reintentos de descarga ante error de red |
| `DOWNLOAD_TIMEOUT`     | 30s      | Timeout de conexión HTTP                 |

---

## 📁 Estructura del proyecto

```
descargador-premium/
├── descargador_premium.py   # Script principal
├── requirements.txt         # Dependencias Python
├── setup.sh                 # Instalador rápido (Linux/macOS)
├── setup.bat                # Instalador rápido (Windows)
├── .gitignore               # Archivos ignorados por git
└── README.md                # Este archivo
```

---

## 🐛 Solución de problemas

### Chrome no encontrado / `cannot find Chrome binary`

```
selenium.common.exceptions.WebDriverException: Message: unknown error: cannot find Chrome binary
```

**Causa:** Selenium no encuentra `chrome.exe` en las rutas estándar.

**Soluciones (en orden):**

1. **Instala Chrome** desde [google.com/chrome](https://www.google.com/chrome/).

2. **Si ya tienes Chrome**, especifica la ruta manualmente:

   ```bash
   # Windows (rutas comunes)
   python descargador_premium.py "URL" --chrome-path "C:\Program Files\Google\Chrome\Application\chrome.exe"
   python descargador_premium.py "URL" --chrome-path "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
   ```

3. **Para encontrar dónde está tu Chrome**, en CMD ejecuta:

   ```cmd
   where chrome
   ```

   O busca en estas rutas típicas de Windows:
   - `C:\Program Files\Google\Chrome\Application\chrome.exe`
   - `C:\Program Files (x86)\Google\Chrome\Application\chrome.exe`
   - `%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe`

4. **Alternativa:** El script también detecta automáticamente Chromium, Microsoft Edge y Brave si no encuentra Chrome.

### ChromeDriver versión incorrecta (114, 115, etc.)

Si ves errores sobre versión de ChromeDriver, asegúrate de tener `selenium>=4.15.0`:

```bash
pip install --upgrade selenium
```

Selenium Manager (incluido) descarga automáticamente el driver correcto para tu versión de Chrome. **No uses `webdriver-manager`** — ya no es necesario.

### `session not created: Chrome instance exited`

```
selenium.common.exceptions.SessionNotCreatedException:
Message: session not created: Chrome instance exited.
```

**Causas comunes (en orden de frecuencia):**

1. **Conflicto de perfil** — Tienes Chrome ya abierto. El script ahora usa un perfil temporal aislado, así que normalmente esto ya está resuelto. Si persiste, cierra **todas** las ventanas de Chrome.

2. **Antivirus bloqueando chromedriver.exe** — Windows Defender / Avast / Kaspersky a veces bloquean ChromeDriver. Añade exclusión para la carpeta `venv/` del proyecto.

3. **Chrome desactualizado** — Actualiza Chrome: `chrome://settings/help`.

4. **Falta reiniciar tras actualizar Chrome** — Si Chrome se actualizó recientemente y no has reiniciado el PC.

El script intenta **3 configuraciones distintas** automáticamente (headless moderno → clásico → con stealth). Si las 3 fallan, ejecuta con `--no-headless -v` para diagnosticar:

```bash
python descargador_premium.py "URL" --no-headless -v
```

### Timeout esperando selector

```
[WARNING] Timeout esperando selector: a#download-btn
```

**Solución:** El sitio cambió su HTML. Usa `--no-headless` para inspeccionar la página y actualiza los selectores en `SITE_SELECTORS`.

### Error de permisos en Linux

```
selenium.common.exceptions.WebDriverException: Message: Service chromedriver unexpectedly exited
```

**Solución:**

```bash
sudo apt install -y chromium-browser chromium-chromedriver
```

### tqdm no instalado (sin barra de progreso)

El script funciona sin `tqdm`, pero muestra solo el porcentaje en texto. Para la barra visual:

```bash
pip install tqdm
```

---

## ⚠️ Aviso legal

Esta herramienta es solo para uso educativo y para descargar archivos de los que tienes derecho legal. No fomenta ni facilita la piratería. El usuario es responsable del uso que le dé.

---

## 📄 Licencia

MIT — úsalo como quieras.
