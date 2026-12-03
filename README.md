# Pinbatch

Herramienta local para preparar fotos y vídeos de tus carpetas de eventos antes de subirlos a Pinterest a mano. Eliges cada foto en una cuadrícula, el título, la descripción y el tablero se rellenan solos a partir del nombre de la carpeta (por ejemplo «Lisboa 2026»), y Pinbatch deja los archivos listos en una carpeta para arrastrarlos a Pinterest.

No usa la API de Pinterest ni sube nada por su cuenta: todo pasa en tu ordenador hasta que tú publicas.

## Arrancar

```bash
cd pinbatch
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # pon tu carpeta de fotos en PHOTOS_ROOT
uvicorn main:app --reload
```

Abre <http://localhost:8000>.

## Uso

1. Elige una carpeta a la izquierda.
2. Marca a mano las fotos o vídeos (clic, o Mayús + clic para un rango).
3. Revisa el título, la descripción y el tablero que se han rellenado solos.
4. Pulsa **Preparar**. Los archivos se copian a `preparadas/<título>/` como «Lisboa 2026 01.jpg», «Lisboa 2026 02.jpg»…, con un `pin.txt` que guarda los textos. Las fotos HEIC o TIFF se convierten a JPEG.
5. Pulsa **Abrir carpeta** y **Abrir Pinterest**, arrastra las fotos y pega los textos con los botones **Copiar**.
6. Cuando estén publicadas, pulsa **Marcar como subidas**. Quedan marcadas en la cuadrícula y puedes ocultarlas.

Los textos que uses en cada carpeta se recuerdan para la próxima vez.

## Archivos

- `main.py`: servidor FastAPI (carpetas, miniaturas, autorrelleno, preparación)
- `static/index.html`: interfaz
- `data/`: miniaturas en caché, registro de preparados/subidos y textos por carpeta
- `preparadas/`: archivos listos para Pinterest
