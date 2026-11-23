# Pinbatch

**English.** Pinbatch is a personal, single-user tool that runs locally on my own computer. I use it to publish my own photos and videos from my summer trips to my own Pinterest boards. It shows thumbnails of one folder on my computer; I review and hand-pick each photo or video I want to publish, choose one of my own boards and write the title and description, and the app creates one Pin for each file I selected. It does not schedule, auto-post or repeat Pins, and nothing is published without my selecting it. It uses OAuth with my own business account only, lists my boards, can create a board and creates Pins (`POST /v5/pins`, plus `POST /v5/media` for videos). No other users' data is accessed or stored. Privacy policy: [PRIVACY.md](PRIVACY.md).


App local para elegir fotos y vídeos de tus carpetas de eventos y subirlos en lote a un tablero de Pinterest, todos con el mismo título (por defecto, el nombre de la carpeta: «Lisboa 2026», «Alicante 2026»…).

## 1. Crea la app en Pinterest

1. Entra en <https://developers.pinterest.com/apps/> y crea una app.
2. En la configuración de la app, añade como *redirect URI*: `http://localhost:8000/auth/callback`
3. Copia el **App ID** y el **App secret key**.

## 2. Configura y arranca

```bash
cd pinbatch
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env    # y rellena PHOTOS_ROOT, PINTEREST_APP_ID y PINTEREST_APP_SECRET
uvicorn main:app --reload
```

Abre <http://localhost:8000> y pulsa **Conectar Pinterest**.

## 3. Uso

1. Elige una carpeta a la izquierda (se listan todas las subcarpetas que tengan fotos o vídeos).
2. Revisa las miniaturas y elige a mano cada foto o vídeo que quieras publicar (clic para uno, **Mayús + clic** para un rango que tengas a la vista). No hay selección automática: solo se publica lo que eliges.
3. Revisa el título (se rellena con el nombre de la carpeta), añade descripción o enlace si quieres.
4. Elige un tablero o crea uno nuevo, y pulsa **Subir**.

Lo ya subido queda marcado como «subido» (se guarda en `data/subidos.json`) para que no dupliques pines. Puedes ocultarlo con «Ocultar ya subidos».

## Formatos

- **Fotos:** JPG, PNG, WEBP, HEIC (iPhone), GIF, BMP, TIFF. Se corrige la orientación y se envían como JPEG de hasta 2400 px de lado.
- **Vídeos:** MP4, MOV, M4V. Se suben a Pinterest, se espera a que los procese y se crea el pin con la portada en el segundo 1.

## Acceso Trial vs Standard

- Con acceso **Trial**, los pines que crees solo los ves tú. Sirve para probar.
- Para que sean públicos necesitas **Standard**: en el portal, pide el upgrade y sube un vídeo de demo. Graba la pantalla haciendo login con «Conectar Pinterest» (el flujo OAuth) y subiendo un par de fotos con esta app.
- El entorno **Sandbox** (`PINTEREST_ENV=sandbox` + `PINTEREST_SANDBOX_TOKEN`) no admite vídeos.

## Archivos

- `main.py` — servidor FastAPI (carpetas, miniaturas, OAuth, tableros, subida)
- `static/index.html` — interfaz
- `data/` — token, miniaturas en caché y registro de subidos (no lo compartas)
