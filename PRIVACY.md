# Pinbatch – Privacy Policy / Política de privacidad

_Last updated / Última actualización: 11 November 2026_

## English

**What Pinbatch is.** Pinbatch is a personal tool that runs locally on its owner's computer. It lets the owner pick photos and videos from local folders and upload them in batches to their own Pinterest boards. It is not a public service and is used only with the owner's own Pinterest account.

**Data Pinbatch accesses.**
- Pinterest account: after you sign in through Pinterest's OAuth flow, Pinbatch reads your username and your boards, can create a board, and creates Pins on boards you choose (scopes: `boards:read`, `boards:write`, `pins:read`, `pins:write`, `user_accounts:read`).
- Local files: Pinbatch reads image and video files only from the folder you configure, and only uploads the files you select.
- Pinbatch does not access other users' Pins, boards or personal data.

**What is stored and where.**
- Your Pinterest access token is stored only on your own computer, in the app's local `data/` folder. It is never sent anywhere except to Pinterest's API.
- A local log records which files were uploaded (file path, Pin ID, board ID, title, date) so the same file is not uploaded twice.
- Small thumbnails of your photos are cached locally to display the selection grid.
- There is no server, database, analytics or tracking. Nothing is collected by the developer.

**Sharing.** Data is shared only with Pinterest, and only to perform the actions you start: listing boards, creating boards and creating Pins. Pinbatch does not sell or share data with any third party.

**Your control.**
- Disconnect at any time with the Disconnect button, which deletes the stored token.
- You can also revoke Pinbatch's access in your Pinterest account settings.
- Deleting the app's local `data/` folder removes the token, the upload log and the thumbnails.

**Changes and contact.** If Pinbatch changes how it handles data, this file will be updated and the date above changed. For questions, open an issue in this repository.

## Español

**Qué es Pinbatch.** Pinbatch es una herramienta personal que se ejecuta en local, en el ordenador de su propietario. Permite elegir fotos y vídeos de carpetas locales y subirlos en lote a sus propios tableros de Pinterest. No es un servicio público y solo se usa con la cuenta de Pinterest del propietario.

**Datos a los que accede.**
- Cuenta de Pinterest: tras iniciar sesión con el flujo OAuth de Pinterest, Pinbatch lee tu nombre de usuario y tus tableros, puede crear un tablero y crea Pines en los tableros que elijas.
- Archivos locales: solo lee imágenes y vídeos de la carpeta que configures, y solo sube los archivos que selecciones.
- No accede a Pines, tableros ni datos personales de otros usuarios.

**Qué se guarda y dónde.**
- El token de acceso se guarda solo en tu ordenador, en la carpeta local `data/`, y solo se envía a la API de Pinterest.
- Un registro local anota qué archivos se han subido (ruta, ID del Pin, ID del tablero, título y fecha) para no subirlos dos veces.
- Se guardan en local miniaturas de tus fotos para la cuadrícula de selección.
- No hay servidor, base de datos, analítica ni seguimiento. El desarrollador no recoge ningún dato.

**Compartición.** Los datos solo se comparten con Pinterest, y solo para lo que tú inicias: listar tableros, crear tableros y crear Pines. No se venden ni se comparten con terceros.

**Tu control.** Puedes desconectarte con el botón Desconectar (borra el token), revocar el acceso desde los ajustes de tu cuenta de Pinterest, o borrar la carpeta `data/` para eliminar token, registro y miniaturas.

**Cambios y contacto.** Si cambia el tratamiento de datos, se actualizará este archivo y la fecha. Para dudas, abre una issue en este repositorio.

---
Pinbatch is an independent personal tool and is not affiliated with or endorsed by Pinterest.
