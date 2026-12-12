# <img src="https://raw.githubusercontent.com/Lahrenheit/unpackertol/refs/heads/main/IconGroup108_brown-6.png" width="50" height="50"/> VPK Unpacker Tool - Torrente On-Line

![Stars](https://img.shields.io/github/stars/Lahrenheit/unpackertol?style=flat&label=Stars&color=ff69b4) ![Forks](https://img.shields.io/github/forks/Lahrenheit/unpackertol?style=flat&label=Forks&color=orange) ![Watchers](https://img.shields.io/github/watchers/Lahrenheit/unpackertol?style=flat&label=Watchers&color=blue)
![Tamaño del repo](https://img.shields.io/github/repo-size/Lahrenheit/unpackertol?style=flat) ![Última versión](https://img.shields.io/github/v/release/Lahrenheit/unpackertol?style=flat&color=success)
![Descargas totales](https://img.shields.io/github/downloads/Lahrenheit/unpackertol/total?style=flat&color=blue) [![Donate](https://tinyurl.com/2fjj49ru)](http://tinyurl.com/lahrenheit)

![Screenshot 55](https://raw.githubusercontent.com/Lahrenheit/unpackertol/refs/heads/main/preview1.png)

🌐 **[Español](#español) · [Português](#português) · [English](#english)**

---

<a name="español"></a>
## 🇪🇸 Español

Herramienta en Python para **desempaquetar, empaquetar y editar** el archivo `demo.vpk` de **Torrente Online** (formato `vtPack`), con una interfaz gráfica inspirada en el UnpaKer original. La interfaz está disponible en Español, Português e English.

### Características

- **Leer** un `demo.vpk` y listar su contenido (archivos, carpetas, tamaño y offset).
- **Desempaquetar** todo el VPK a una carpeta y **Empaquetar** una carpeta en un nuevo `demo.vpk`.
- **Extraer** archivos o carpetas sueltas (selección múltiple con `Shift` / `Ctrl`).
- **Añadir**, **Reemplazar** y **Eliminar** archivos/carpetas directamente dentro del VPK.
  - Copia de seguridad automática `.bak` antes del primer cambio de cada sesión.
  - Confirmación al eliminar y al reemplazar un archivo que ya existe.
- **Buscador** en vivo ("Buscar:"): filtra la lista mientras escribes.
- **Árbol de carpetas y archivos** a la izquierda, sincronizado con la lista.
- **Visor de texturas** a la derecha: al elegir un `.tex` se muestra la imagen (DXT1 / DXT5).
- Botones para **mostrar u ocultar** el árbol y el visor (ambos activados por defecto).
- Conversión **TEX / DDS / PNG** en cualquier dirección (ver abajo).
- Barra de progreso, selector de idioma (ES / PT / EN) y modo consola.

### Conversión de texturas (TEX / DDS / PNG)

El botón **TEX/DDS/PNG** convierte archivos o carpetas completas. Después de elegir los archivos te pregunta a qué formato convertir:

| Opción | Qué hace |
|--------|----------|
| Automático | `.tex` → `.dds`, `.dds` → `.tex`, `.png` → `.tex` |
| TEX / DDS / PNG | convierte todo a ese formato (los archivos que ya lo tienen se omiten) |

- Los resultados se guardan en una subcarpeta `convertidos` junto al original, o en la carpeta que elijas.
- **PNG → TEX/DDS**: el ancho y el alto deben ser múltiplos de 4 (por ejemplo 256×256, 512×256). Si el PNG tiene transparencia se guarda como **DXT5**; si no, como **DXT1**. Se guarda solo el nivel principal, sin mipmaps.
- **DDS → TEX/PNG**: acepta DXT1 y DXT5 (también BC1/BC3 con cabecera DX10).
- Todo está hecho en Python puro, sin necesidad de Pillow ni otras librerías.

### Requisitos

- Python 3.10 o superior y `tkinter` (incluido en el instalador oficial de Python para Windows).
- No necesita librerías externas.

### Uso

**Interfaz gráfica**

```bash
python vpk_tool.py
```

1. Pulsa **Leer** y elige tu `demo.vpk` (por ejemplo `E:\Juegos\Torrente On-Line\demo.vpk`).
2. Selecciona elementos en la lista o en el árbol y usa **Extraer**, **Añadir**, **Reemplazar** o **Eliminar**.
3. **Desempaquetar** / **Empaquetar** trabajan sobre el VPK completo.

**Línea de comandos**

```bash
python vpk_tool.py list demo.vpk                         # listar contenido
python vpk_tool.py unpack demo.vpk carpeta_salida        # desempaquetar todo
python vpk_tool.py pack carpeta_origen demo_nuevo.vpk    # empaquetar una carpeta
python vpk_tool.py extract demo.vpk "texs\chart" salida  # extraer un archivo o carpeta
python vpk_tool.py texdds a.tex b.dds c.png --salida convertidos           # conversión automática
python vpk_tool.py texdds carpeta_texturas --a png --salida pngs           # todo a PNG
python vpk_tool.py menu                                  # menú de texto
```

### Crear el `.exe`

1. Deja juntos `vpk_tool.py`, `build_exe.bat` y la carpeta `icon\` (con tu `.ico`).
2. Haz doble clic en **`build_exe.bat`**. Busca Python 3.13 → 3.10 con tkinter, instala PyInstaller y crea el `.exe`.
3. Resultado: `dist\VPK_Unpacker_Tool_<versión>.exe`, un solo archivo que no necesita Python.

- **Versión:** sale de `APP_VERSION` en `vpk_tool.py` (por ejemplo `v1.11`), así que el nombre del `.exe` se actualiza solo.
- **Icono:** el primer `.ico` de la carpeta `icon\`. Se usa para el `.exe` y también para la ventana y la barra de tareas.

Si prefieres **auto-py-to-exe**: modo *One File* y *Window Based*, el `.ico` en **Icon**, la carpeta `icon` en **Additional Files** (destino `icon`) y `webbrowser` en **Hidden Imports**.

### Aviso

- Haz siempre una copia de tu `demo.vpk` antes de modificarlo. El programa crea un `.bak`, pero no está de más tener otra.
- Herramienta no oficial hecha por fans. Úsala bajo tu propia responsabilidad.
- *Torrente Online* y sus recursos pertenecen a sus respectivos propietarios; este repositorio no incluye ningún archivo del juego.

---

<a name="português"></a>
## 🇧🇷 Português

Ferramenta em Python para **desempacotar, empacotar e editar** o arquivo `demo.vpk` do **Torrente Online** (formato `vtPack`), com uma interface gráfica inspirada no UnpaKer original. A interface está disponível em Español, Português e English.

### Recursos

- **Ler** um `demo.vpk` e listar seu conteúdo (arquivos, pastas, tamanho e offset).
- **Desempacotar** todo o VPK para uma pasta e **Empacotar** uma pasta em um novo `demo.vpk`.
- **Extrair** arquivos ou pastas individuais (seleção múltipla com `Shift` / `Ctrl`).
- **Adicionar**, **Substituir** e **Excluir** arquivos/pastas diretamente dentro do VPK.
  - Backup automático `.bak` antes da primeira alteração de cada sessão.
  - Confirmação ao excluir e ao substituir um arquivo que já existe.
- **Busca** em tempo real ("Buscar:"): filtra a lista enquanto você digita.
- **Árvore de pastas e arquivos** à esquerda, sincronizada com a lista.
- **Visualizador de texturas** à direita: ao escolher um `.tex`, a imagem é exibida (DXT1 / DXT5).
- Botões para **mostrar ou ocultar** a árvore e o visualizador (ambos ativados por padrão).
- Conversão **TEX / DDS / PNG** em qualquer direção (veja abaixo).
- Barra de progresso, seletor de idioma (ES / PT / EN) e modo console.

### Conversão de texturas (TEX / DDS / PNG)

O botão **TEX/DDS/PNG** converte arquivos ou pastas inteiras. Depois de escolher os arquivos, ele pergunta para qual formato converter:

| Opção | O que faz |
|-------|-----------|
| Automático | `.tex` → `.dds`, `.dds` → `.tex`, `.png` → `.tex` |
| TEX / DDS / PNG | converte tudo para esse formato (arquivos que já o têm são ignorados) |

- Os resultados são salvos em uma subpasta `convertidos` ao lado do original, ou na pasta que você escolher.
- **PNG → TEX/DDS**: largura e altura devem ser múltiplos de 4 (por exemplo 256×256, 512×256). Se o PNG tiver transparência, é salvo como **DXT5**; senão, como **DXT1**. Só o nível principal é salvo, sem mipmaps.
- **DDS → TEX/PNG**: aceita DXT1 e DXT5 (também BC1/BC3 com cabeçalho DX10).
- Tudo em Python puro, sem precisar de Pillow nem de outras bibliotecas.

### Requisitos

- Python 3.10 ou superior e `tkinter` (incluído no instalador oficial do Python para Windows).
- Não precisa de bibliotecas externas.

### Uso

**Interface gráfica**

```bash
python vpk_tool.py
```

1. Clique em **Ler** e escolha seu `demo.vpk` (por exemplo `E:\Juegos\Torrente On-Line\demo.vpk`).
2. Selecione itens na lista ou na árvore e use **Extrair**, **Adicionar**, **Substituir** ou **Excluir**.
3. **Desempacotar** / **Empacotar** atuam sobre o VPK inteiro.

**Linha de comando**

```bash
python vpk_tool.py list demo.vpk                         # listar conteúdo
python vpk_tool.py unpack demo.vpk pasta_saida           # desempacotar tudo
python vpk_tool.py pack pasta_origem demo_novo.vpk       # empacotar uma pasta
python vpk_tool.py extract demo.vpk "texs\chart" saida   # extrair um arquivo ou pasta
python vpk_tool.py texdds a.tex b.dds c.png --salida convertidos           # conversão automática
python vpk_tool.py texdds pasta_texturas --a png --salida pngs             # tudo para PNG
python vpk_tool.py menu                                  # menu de texto
```

### Criar o `.exe`

1. Deixe juntos `vpk_tool.py`, `build_exe.bat` e a pasta `icon\` (com seu `.ico`).
2. Dê um duplo clique em **`build_exe.bat`**. Ele procura Python 3.13 → 3.10 com tkinter, instala o PyInstaller e cria o `.exe`.
3. Resultado: `dist\VPK_Unpacker_Tool_<versão>.exe`, um único arquivo que não precisa de Python.

- **Versão:** vem de `APP_VERSION` em `vpk_tool.py` (por exemplo `v1.11`), então o nome do `.exe` se atualiza sozinho.
- **Ícone:** o primeiro `.ico` da pasta `icon\`. É usado no `.exe` e também na janela e na barra de tarefas.

Se preferir o **auto-py-to-exe**: modo *One File* e *Window Based*, o `.ico` em **Icon**, a pasta `icon` em **Additional Files** (destino `icon`) e `webbrowser` em **Hidden Imports**.

### Aviso

- Sempre faça uma cópia do seu `demo.vpk` antes de modificá-lo. O programa cria um `.bak`, mas é bom ter outra cópia.
- Ferramenta não oficial feita por fãs. Use por sua conta e risco.
- *Torrente Online* e seus recursos pertencem aos respectivos proprietários; este repositório não inclui nenhum arquivo do jogo.

---

<a name="english"></a>
## 🇬🇧 English

A Python tool to **unpack, pack and edit** Torrente Online's `demo.vpk` file (`vtPack` format), with a graphical interface inspired by the original UnpaKer. The interface is available in Español, Português and English.

### Features

- **Read** a `demo.vpk` and list its contents (files, folders, size and offset).
- **Unpack** the whole VPK into a folder and **Pack** a folder into a new `demo.vpk`.
- **Extract** individual files or folders (multi-select with `Shift` / `Ctrl`).
- **Add**, **Replace** and **Delete** files/folders directly inside the VPK.
  - Automatic `.bak` backup before the first change of each session.
  - Confirmation when deleting and when replacing a file that already exists.
- Live **search** ("Search:"): filters the list as you type.
- **Folder and file tree** on the left, synced with the list.
- **Texture viewer** on the right: selecting a `.tex` shows the image (DXT1 / DXT5).
- Buttons to **show or hide** the tree and the viewer (both on by default).
- **TEX / DDS / PNG** conversion in any direction (see below).
- Progress bar, language selector (ES / PT / EN) and console mode.

### Texture conversion (TEX / DDS / PNG)

The **TEX/DDS/PNG** button converts files or whole folders. After choosing the files it asks which format to convert to:

| Option | What it does |
|--------|--------------|
| Automatic | `.tex` → `.dds`, `.dds` → `.tex`, `.png` → `.tex` |
| TEX / DDS / PNG | converts everything to that format (files already in it are skipped) |

- Results go to a `convertidos` subfolder next to the original, or to the folder you choose.
- **PNG → TEX/DDS**: width and height must be multiples of 4 (for example 256×256, 512×256). A PNG with transparency is saved as **DXT5**, otherwise as **DXT1**. Only the main level is saved, with no mipmaps.
- **DDS → TEX/PNG**: supports DXT1 and DXT5 (also BC1/BC3 with a DX10 header).
- Everything is pure Python: no Pillow or other libraries needed.

### Requirements

- Python 3.10 or newer and `tkinter` (included in the official Python installer for Windows).
- No external libraries needed.

### Usage

**Graphical interface**

```bash
python vpk_tool.py
```

1. Click **Read** and choose your `demo.vpk` (for example `E:\Juegos\Torrente On-Line\demo.vpk`).
2. Select items in the list or in the tree and use **Extract**, **Add**, **Replace** or **Delete**.
3. **Unpack** / **Pack** work on the whole VPK.

**Command line**

```bash
python vpk_tool.py list demo.vpk                         # list contents
python vpk_tool.py unpack demo.vpk output_folder         # unpack everything
python vpk_tool.py pack source_folder new_demo.vpk       # pack a folder
python vpk_tool.py extract demo.vpk "texs\chart" out     # extract a file or folder
python vpk_tool.py texdds a.tex b.dds c.png --salida converted           # automatic conversion
python vpk_tool.py texdds textures_folder --a png --salida pngs          # everything to PNG
python vpk_tool.py menu                                  # text menu
```

### Building the `.exe`

1. Keep `vpk_tool.py`, `build_exe.bat` and the `icon\` folder (with your `.ico`) together.
2. Double-click **`build_exe.bat`**. It looks for Python 3.13 → 3.10 with tkinter, installs PyInstaller and builds the `.exe`.
3. Result: `dist\VPK_Unpacker_Tool_<version>.exe`, a single file that needs no Python.

- **Version:** read from `APP_VERSION` in `vpk_tool.py` (for example `v1.11`), so the `.exe` name updates by itself.
- **Icon:** the first `.ico` in the `icon\` folder. It is used for the `.exe` and also for the window and the taskbar.

If you prefer **auto-py-to-exe**: *One File* and *Window Based* modes, the `.ico` under **Icon**, the `icon` folder under **Additional Files** (destination `icon`) and `webbrowser` under **Hidden Imports**.

### Disclaimer

- Always keep a copy of your `demo.vpk` before modifying it. The program creates a `.bak`, but an extra copy never hurts.
- Unofficial fan-made tool. Use at your own risk.
- *Torrente Online* and its assets belong to their respective owners; this repository does not include any game files.

---

## `vtPack` format / Formato / Formato

All values are little endian. / Todos los valores son *little endian*. / Todos os valores são *little endian*.

| Offset | Content / Contenido / Conteúdo |
|--------|-----------|
| `0x00` | `vtPack` + 16 bytes |
| `0x16` | Header size / Tamaño de cabecera / Tamanho do cabeçalho (`0x22`) |
| `0x1A` | Record count / Cantidad de registros / Quantidade de registros |
| `0x1E` | TOC offset |
| `0x22` | File data, contiguous, uncompressed / Datos / Dados |
| TOC    | Records until EOF / Registros hasta el final / Registros até o final |

`.tex` (`TeX2`): byte 4 = format / formato (0 = DXT1, 1 = DXT5); width, height, size / ancho, alto, tamaño / largura, altura, tamanho as `u32`; data / datos / dados from byte 21.

## Author / Autor

[Lahrenheit](https://github.com/Lahrenheit) – <https://github.com/Lahrenheit/unpackertol>
