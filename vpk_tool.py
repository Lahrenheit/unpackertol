#!/usr/bin/env python3
"""
vpk_tool.py - Desempaqueta / empaqueta el demo.vpk ("vtPack") de Torrente Online.

Uso (sin argumentos se abre una ventana con menu; "menu" = menu en consola):
    python vpk_tool.py
    python vpk_tool.py list    demo.vpk
    python vpk_tool.py unpack  demo.vpk  carpeta_salida
    python vpk_tool.py pack    carpeta_origen  demo_nuevo.vpk
    python vpk_tool.py extract demo.vpk  ruta\\interna  carpeta_salida   (un archivo o carpeta)
    python vpk_tool.py texdds  a.tex b.dds c.png carpeta ... [--salida carpeta_destino] [--a tex|dds|png]

Formato del archivo (little endian):
    0x00  6 bytes   "vtPack"
    0x06  16 bytes  01 00 00 00 + 12 ceros (se conservan tal cual)
    0x16  u32       tamano de la cabecera = offset del primer dato (0x22)
    0x1A  u32       cantidad de registros de la tabla (carpetas + archivos)
    0x1E  u32       offset de la tabla (TOC)
    0x22  datos de los archivos, uno detras de otro, sin comprimir
    TOC   registros consecutivos hasta el final del archivo:
          u32 len_nombre, nombre + \\0,
          u32 len_dir,    dir    + \\0   (ruta de la carpeta con "\\" final; vacio = raiz)
          i32 flag (-1 carpeta de primer nivel, 0 el resto)
          u32 tamano, u32 tamano (repetido), u32 offset (0 en carpetas)
          u32 marca (AAAAAAAA carpeta raiz, BBBBBBBB subcarpeta, CCCCCCCC archivo)
          u32 tipo  (1 carpeta, 2 archivo)

Notas:
 * Los nombres se guardan como bytes. Algunos nombres de tu demo.vpk contienen
   bytes raros (basura); al extraer se escriben como %XX en el disco y al
   empaquetar se vuelven a convertir, asi se conservan exactos.
 * unpack crea ademas "_vpk_manifest.json" con el orden original y la cabecera;
   pack lo usa para dejar el archivo igual que el original (archivos nuevos van
   al final de su carpeta).
"""
import os
import sys
import json
import struct
import time
import zlib
import base64
import threading
import webbrowser   # import explicito: PyInstaller/auto-py-to-exe lo incluye en el .exe

MAGIC = b"vtPack"
DEFAULT_HDR_EXTRA = bytes([1, 0, 0, 0]) + bytes(12)
HEADER_SIZE = 0x22
TAG_ROOT, TAG_DIR, TAG_FILE = 0xAAAAAAAA, 0xBBBBBBBB, 0xCCCCCCCC
MANIFEST = "_vpk_manifest.json"
REPO_URL = "https://github.com/Lahrenheit/unpackertol"
APP_NAME = "VPK Unpacker Tool"
APP_VERSION = "v1.11"
VERSION_TXT = "" + REPO_URL
COPY_BUF = 4 * 1024 * 1024
_BAD = set('<>:"/\\|?*%')

# ---------------------------------------------------------------- idiomas
# (espanol, portugues, ingles). tr(clave, *args) devuelve el texto en el idioma activo.
LANGS = [("es", "Espa\u00f1ol"), ("pt", "Portugu\u00eas"), ("en", "English")]
_LANG = {"v": "es"}
I18N = {
    # --- interfaz
    "nav_title": ("Carpetas y archivos", "Pastas e arquivos", "Folders and files"),
    "btn_leer": ("Leer", "Ler", "Read"),
    "box_files": ("Archivos", "Arquivos", "Files"),
    "box_dirs": ("Dirs", "Pastas", "Dirs"),
    "box_total": ("Total", "Total", "Total"),
    "box_extr": ("Extraidos", "Extra\u00eddos", "Extracted"),
    "btn_unpack": ("Desempaquetar", "Desempacotar", "Unpack"),
    "btn_add": ("A\u00f1adir", "Adicionar", "Add"),
    "btn_replace": ("Reemplazar", "Substituir", "Replace"),
    "btn_pack": ("Empaquetar", "Empacotar", "Pack"),
    "btn_texdds": ("TEX/DDS/PNG", "TEX/DDS/PNG", "TEX/DDS/PNG"),
    "btn_extract_sel": ("Extraer Archivo(s)/Carpeta(s)", "Extrair Arquivo(s)/Pasta(s)",
                        "Extract File(s)/Folder(s)"),
    "btn_delete": ("Eliminar Archivo(s)/Carpeta(s)", "Excluir Arquivo(s)/Pasta(s)",
                   "Delete File(s)/Folder(s)"),
    "tg_nav": ("\u00c1rbol de carpetas", "\u00c1rvore de pastas", "Folder tree"),
    "tg_view": ("Visor de textura", "Visualizador de textura", "Texture viewer"),
    "lang_lbl": ("Idioma:", "Idioma:", "Language:"),
    "search": ("Buscar:", "Buscar:", "Search:"),
    "legend": (" Si es Igual tama\u00f1o --> Se reemplaza\n"
               " Si es Mayor tama\u00f1o --> Se reemplaza solo hasta el tama\u00f1o original\n"
               " Si es Menor tama\u00f1o --> Se reemplaza y el resto se llena con ceros (00)",
               " Se for do mesmo tamanho --> \u00c9 substitu\u00eddo\n"
               " Se for maior --> \u00c9 substitu\u00eddo s\u00f3 at\u00e9 o tamanho original\n"
               " Se for menor --> \u00c9 substitu\u00eddo e o resto \u00e9 preenchido com zeros (00)",
               " If same size --> It is replaced\n"
               " If larger --> Replaced only up to the original size\n"
               " If smaller --> Replaced and the rest is filled with zeros (00)"),
    "col_file": ("Archivo", "Arquivo", "File"),
    "viewer_hint": ("Selecciona un archivo .tex de la lista",
                    "Selecione um arquivo .tex da lista", "Select a .tex file from the list"),
    "ign_alpha": ("Ignorar transparencia (alfa)", "Ignorar transpar\u00eancia (alfa)",
                  "Ignore transparency (alpha)"),
    "loading": ("Cargando...", "Carregando...", "Loading..."),
    "cant_show": ("No se puede mostrar:\n", "N\u00e3o \u00e9 poss\u00edvel mostrar:\n",
                  "Cannot display:\n"),
    "status_init": ("Pulsa 'Leer' para abrir un VPK.", "Clique em 'Ler' para abrir um VPK.",
                    "Press 'Read' to open a VPK."),
    "progress": ("%.1f%%  -  %d/%d archivos  -  %s", "%.1f%%  -  %d/%d arquivos  -  %s",
                 "%.1f%%  -  %d/%d files  -  %s"),
    "link_title": ("Enlace", "Link", "Link"),
    "link_fail": ("No se pudo abrir el navegador.", "N\u00e3o foi poss\u00edvel abrir o navegador.",
                  "Could not open the browser."),
    "loaded": ("Leido: %s", "Lido: %s", "Read: %s"),
    "matches": ("%d coincidencias de %d", "%d resultados de %d", "%d matches of %d"),
    "showing_all": ("Mostrando los %d registros", "Mostrando os %d registros",
                    "Showing all %d records"),
    "root_name": ("(raiz)", "(raiz)", "(root)"),
    # --- dialogos
    "need_vpk": ("Primero pulsa 'Leer' y elige un VPK.",
                 "Primeiro clique em 'Ler' e escolha um VPK.",
                 "First press 'Read' and choose a VPK."),
    "pick_vpk": ("Elegir VPK", "Escolher VPK", "Choose VPK"),
    "ft_all": ("Todos", "Todos", "All"),
    "unpack_dir": ("Carpeta donde desempaquetar", "Pasta onde desempacotar", "Folder to unpack into"),
    "unpack_done": ("Desempaquetado Finalizado !!!\n\n", "Desempacotamento conclu\u00eddo !!!\n\n",
                    "Unpacking finished !!!\n\n"),
    "sel_item": ("Selecciona un archivo o una carpeta de la lista.",
                 "Selecione um arquivo ou uma pasta da lista.",
                 "Select a file or a folder from the list."),
    "extract_dir": ("Carpeta donde extraer: %s", "Pasta onde extrair: %s", "Folder to extract to: %s"),
    "n_items": ("%d elementos", "%d itens", "%d items"),
    "extract_done": ("Extraccion Finalizada !!!\n\n", "Extra\u00e7\u00e3o conclu\u00edda !!!\n\n",
                     "Extraction finished !!!\n\n"),
    "pack_dir": ("Carpeta a empaquetar", "Pasta a empacotar", "Folder to pack"),
    "save_vpk": ("Guardar VPK como", "Salvar VPK como", "Save VPK as"),
    "tex_pick": ("Elegir archivos .tex, .dds y/o .png", "Escolher arquivos .tex, .dds e/ou .png",
                 "Choose .tex, .dds and/or .png files"),
    "cv_title": ("Convertir texturas", "Converter texturas", "Convert textures"),
    "cv_ask": ("Convertir a:", "Converter para:", "Convert to:"),
    "cv_auto": ("Autom\u00e1tico (.tex \u2192 .dds, .dds \u2192 .tex, .png \u2192 .tex)",
                "Autom\u00e1tico (.tex \u2192 .dds, .dds \u2192 .tex, .png \u2192 .tex)",
                "Automatic (.tex \u2192 .dds, .dds \u2192 .tex, .png \u2192 .tex)"),
    "cv_tex": ("TEX (textura del juego)", "TEX (textura do jogo)", "TEX (game texture)"),
    "cv_dds": ("DDS", "DDS", "DDS"),
    "cv_png": ("PNG (imagen normal)", "PNG (imagem normal)", "PNG (regular image)"),
    "cv_ok": ("Aceptar", "OK", "OK"),
    "cv_cancel": ("Cancelar", "Cancelar", "Cancel"),
    "png_size": ("El PNG mide %dx%d: el ancho y el alto deben ser m\u00faltiplos de 4 (por ejemplo 256x256 o 512x256).",
                 "O PNG mede %dx%d: largura e altura devem ser m\u00faltiplos de 4 (por exemplo 256x256 ou 512x256).",
                 "The PNG is %dx%d: width and height must be multiples of 4 (for example 256x256 or 512x256)."),
    "png_bad": ("PNG no v\u00e1lido o no soportado", "PNG inv\u00e1lido ou n\u00e3o suportado",
                "Invalid or unsupported PNG"),
    "c_target": ("Convertir a (auto/tex/dds/png) [auto]: ", "Converter para (auto/tex/dds/png) [auto]: ",
                 "Convert to (auto/tex/dds/png) [auto]: "),
    "ft_tex": ("Texturas", "Texturas", "Textures"),
    "tex_dest": ('Carpeta de destino (Cancelar = subcarpeta "convertidos" junto al original)',
                 'Pasta de destino (Cancelar = subpasta "convertidos" junto ao original)',
                 'Destination folder (Cancel = "convertidos" subfolder next to the original)'),
    "rep_sel": ("Selecciona un archivo de la lista.", "Selecione um arquivo da lista.",
                "Select a file from the list."),
    "rep_one": ("Selecciona un solo archivo para reemplazar.",
                "Selecione um \u00fanico arquivo para substituir.",
                "Select a single file to replace."),
    "rep_isdir": ("Eso es una carpeta, elige un archivo.", "Isso \u00e9 uma pasta, escolha um arquivo.",
                  "That is a folder, choose a file."),
    "rep_pick": ("Archivo que reemplazara a: %s", "Arquivo que substituir\u00e1: %s",
                 "File that will replace: %s"),
    "rep_confirm": ("Reemplazar dentro de %s:\n\n  %s\n\npor:\n\n  %s\n\n"
                    "Se modifica el VPK directamente (se crea una copia .bak automatica).\n\nContinuar?",
                    "Substituir dentro de %s:\n\n  %s\n\npor:\n\n  %s\n\n"
                    "O VPK \u00e9 modificado diretamente (uma c\u00f3pia .bak \u00e9 criada automaticamente).\n\nContinuar?",
                    "Replace inside %s:\n\n  %s\n\nwith:\n\n  %s\n\n"
                    "The VPK is modified directly (a .bak copy is created automatically).\n\nContinue?"),
    "rep_status": ("Reemplazado: %s", "Substitu\u00eddo: %s", "Replaced: %s"),
    "add_need_dir": ("Selecciona en la lista la carpeta de destino (o un archivo de esa carpeta) "
                     "y vuelve a pulsar A\u00f1adir.",
                     "Selecione na lista a pasta de destino (ou um arquivo dessa pasta) "
                     "e clique em Adicionar novamente.",
                     "Select the destination folder in the list (or a file inside it) "
                     "and press Add again."),
    "add_ask": ("Destino dentro del VPK:\n  %s\n\nSi = elegir archivos\nNo = elegir una carpeta\nCancelar = salir",
                "Destino dentro do VPK:\n  %s\n\nSim = escolher arquivos\nN\u00e3o = escolher uma pasta\nCancelar = sair",
                "Destination inside the VPK:\n  %s\n\nYes = choose files\nNo = choose a folder\nCancel = exit"),
    "add_files": ("Archivos a a\u00f1adir en %s", "Arquivos a adicionar em %s", "Files to add to %s"),
    "add_folder": ("Carpeta a a\u00f1adir en %s", "Pasta a adicionar em %s", "Folder to add to %s"),
    "add_conflict": ("Ya existen %d archivo(s) con el mismo nombre en el VPK:\n\n%s\n\n"
                     "Si = reemplazarlos\nNo = omitirlos (no a\u00f1adir esos)\nCancelar = cancelar todo",
                     "J\u00e1 existem %d arquivo(s) com o mesmo nome no VPK:\n\n%s\n\n"
                     "Sim = substitu\u00ed-los\nN\u00e3o = omiti-los (n\u00e3o adicionar esses)\nCancelar = cancelar tudo",
                     "%d file(s) with the same name already exist in the VPK:\n\n%s\n\n"
                     "Yes = replace them\nNo = skip them (do not add those)\nCancel = cancel everything"),
    "add_none": ("No hay archivos para a\u00f1adir.", "N\u00e3o h\u00e1 arquivos para adicionar.",
                 "There are no files to add."),
    "del_sel": ("Selecciona los archivos o carpetas a eliminar.",
                "Selecione os arquivos ou pastas a excluir.",
                "Select the files or folders to delete."),
    "del_confirm": ("Vas a ELIMINAR del VPK:\n\n%s\n\n(%d archivo(s) y %d carpeta(s) en total, "
                    "incluido el contenido de las carpetas).\n\nSe crea una copia de seguridad .bak "
                    "automaticamente.\n\nContinuar?",
                    "Voc\u00ea vai EXCLUIR do VPK:\n\n%s\n\n(%d arquivo(s) e %d pasta(s) no total, "
                    "incluindo o conte\u00fado das pastas).\n\nUma c\u00f3pia de seguran\u00e7a .bak \u00e9 criada "
                    "automaticamente.\n\nContinuar?",
                    "You are about to DELETE from the VPK:\n\n%s\n\n(%d file(s) and %d folder(s) in total, "
                    "including folder contents).\n\nA .bak backup copy is created "
                    "automatically.\n\nContinue?"),
    # --- mensajes del nucleo (aparecen en los dialogos)
    "e_notvpk": ("No es un archivo vtPack (falta la firma 'vtPack').",
                 "N\u00e3o \u00e9 um arquivo vtPack (falta a assinatura 'vtPack').",
                 "Not a vtPack file (missing 'vtPack' signature)."),
    "e_tocoff": ("Offset de tabla invalido: %d", "Offset da tabela inv\u00e1lido: %d",
                 "Invalid table offset: %d"),
    "e_toctrunc": ("La tabla esta truncada o corrupta.", "A tabela est\u00e1 truncada ou corrompida.",
                   "The table is truncated or corrupt."),
    "e_range": ("Entrada fuera de rango: %s", "Entrada fora do intervalo: %s", "Entry out of range: %s"),
    "e_filetrunc": ("Archivo truncado leyendo %s", "Arquivo truncado ao ler %s",
                    "File truncated while reading %s"),
    "e_vpktrunc": ("VPK truncado leyendo %s", "VPK truncado ao ler %s",
                   "VPK truncated while reading %s"),
    "e_4gb_vpk": ("El VPK superaria 4 GB; el formato usa offsets de 32 bits.",
                  "O VPK passaria de 4 GB; o formato usa offsets de 32 bits.",
                  "The VPK would exceed 4 GB; the format uses 32-bit offsets."),
    "e_4gb_file": ("El archivo supera 4 GB; el formato usa offsets de 32 bits.",
                   "O arquivo passa de 4 GB; o formato usa offsets de 32 bits.",
                   "The file exceeds 4 GB; the format uses 32-bit offsets."),
    "e_nofolder": ("No existe la carpeta: %s", "A pasta n\u00e3o existe: %s", "Folder does not exist: %s"),
    "be_unpacked": ("Desempaquetados %d archivos en %s", "Desempacotados %d arquivos em %s",
                    "Unpacked %d files into %s"),
    "be_extracted": ("Extraidos %d archivos en %s", "Extra\u00eddos %d arquivos em %s",
                     "Extracted %d files into %s"),
    "be_backup": ("Copia de seguridad: %s", "C\u00f3pia de seguran\u00e7a: %s", "Backup copy: %s"),
    "be_replaced": ("Reemplazado: %s\nPor: %s\nTamano %s", "Substitu\u00eddo: %s\nPor: %s\nTamanho %s",
                    "Replaced: %s\nWith: %s\nSize %s"),
    "be_same": ("igual tamano", "mesmo tamanho", "same size"),
    "be_bigger": ("MAYOR: se escribio solo hasta el tamano original (%d de %d bytes)",
                  "MAIOR: gravado s\u00f3 at\u00e9 o tamanho original (%d de %d bytes)",
                  "LARGER: written only up to the original size (%d of %d bytes)"),
    "be_smaller": ("menor: rellenado con ceros (%d bytes)", "menor: preenchido com zeros (%d bytes)",
                   "smaller: filled with zeros (%d bytes)"),
    "be_modified": ("Anadidos: %d archivos nuevos, reemplazados: %d, eliminados: %d registros.",
                    "Adicionados: %d arquivos novos, substitu\u00eddos: %d, exclu\u00eddos: %d registros.",
                    "Added: %d new files, replaced: %d, deleted: %d records."),
    "be_created": ("Creado %s: %d archivos, %d carpetas, %d bytes",
                   "Criado %s: %d arquivos, %d pastas, %d bytes",
                   "Created %s: %d files, %d folders, %d bytes"),
    "be_notex": ("No hay archivos .tex, .dds ni .png para convertir.",
                 "N\u00e3o h\u00e1 arquivos .tex, .dds nem .png para converter.",
                 "There are no .tex, .dds or .png files to convert."),
    "be_converted": ("Convertidos: %d", "Convertidos: %d", "Converted: %d"),
    "be_skipped": ("Omitidos (ya estaban en ese formato): %d", "Ignorados (j\u00e1 estavam nesse formato): %d",
                   "Skipped (already in that format): %d"),
    "be_folder": ("Carpeta: %s", "Pasta: %s", "Folder: %s"),
    "be_errors": ("Errores:", "Erros:", "Errors:"),
    # --- consola
    "c_files_n": ("archivos", "arquivos", "files"),
    "c_warn_hdr": ("Aviso: la cabecera dice %d registros y la tabla tiene %d.",
                   "Aviso: o cabe\u00e7alho diz %d registros e a tabela tem %d.",
                   "Warning: the header says %d records but the table has %d."),
    "c_list_sum": ("\n%d archivos, %d carpetas, tabla en %d, tamano total %d",
                   "\n%d arquivos, %d pastas, tabela em %d, tamanho total %d",
                   "\n%d files, %d folders, table at %d, total size %d"),
    "c_menu_title": ("=== VPK Tool - Torrente Online ===", "=== VPK Tool - Torrente Online ===",
                     "=== VPK Tool - Torrente Online ==="),
    "c_m1": ("1) Listar contenido de un VPK", "1) Listar o conte\u00fado de um VPK",
             "1) List the contents of a VPK"),
    "c_m2": ("2) Desempaquetar VPK a una carpeta", "2) Desempacotar VPK para uma pasta",
             "2) Unpack a VPK into a folder"),
    "c_m3": ("3) Empaquetar una carpeta en un VPK", "3) Empacotar uma pasta em um VPK",
             "3) Pack a folder into a VPK"),
    "c_m4": ("4) TEX/DDS/PNG: convertir texturas .tex <-> .dds <-> .png",
             "4) TEX/DDS/PNG: converter texturas .tex <-> .dds <-> .png",
             "4) TEX/DDS/PNG: convert textures .tex <-> .dds <-> .png"),
    "c_m5": ("5) Idioma / Language / Idioma", "5) Idioma / Language / Idioma",
             "5) Idioma / Language / Idioma"),
    "c_m0": ("0) Salir", "0) Sair", "0) Exit"),
    "c_opt": ("Opcion: ", "Op\u00e7\u00e3o: ", "Option: "),
    "c_vpk_path": ("Ruta del VPK: ", "Caminho do VPK: ", "VPK path: "),
    "c_outdir": ("Carpeta de salida: ", "Pasta de sa\u00edda: ", "Output folder: "),
    "c_srcdir": ("Carpeta origen: ", "Pasta de origem: ", "Source folder: "),
    "c_vpk_new": ("VPK a crear (ej. demo.vpk): ", "VPK a criar (ex. demo.vpk): ",
                  "VPK to create (e.g. demo.vpk): "),
    "c_overwrite": ("Ya existe, sobrescribir? (s/n): ", "J\u00e1 existe, sobrescrever? (s/n): ",
                    "Already exists, overwrite? (y/n): "),
    "c_texfiles": ("Archivos o carpeta (separa varios con ;): ",
                   "Arquivos ou pasta (separe v\u00e1rios com ;): ",
                   "Files or folder (separate several with ;): "),
    "c_texdest": ("Carpeta de destino (vacio = subcarpeta 'convertidos'): ",
                  "Pasta de destino (vazio = subpasta 'convertidos'): ",
                  "Destination folder (empty = 'convertidos' subfolder): "),
    "c_lang_ask": ("Idioma (es/pt/en): ", "Idioma (es/pt/en): ", "Language (es/pt/en): "),
    "c_notfound": ("No se encontro en el VPK: %s", "N\u00e3o encontrado no VPK: %s",
                   "Not found in the VPK: %s"),
}


_LANG_CFG = os.path.join(os.path.expanduser("~"), ".vpk_tool_lang")


def load_lang():
    """Idioma elegido la ultima vez (compartido por la ventana y la consola)."""
    try:
        with open(_LANG_CFG, encoding="utf-8") as fh:
            code = fh.read().strip()
        if code in [c for c, _ in LANGS]:
            _LANG["v"] = code
    except Exception:  # noqa
        pass


def save_lang():
    try:
        with open(_LANG_CFG, "w", encoding="utf-8") as fh:
            fh.write(_LANG["v"])
    except Exception:  # noqa
        pass


def tr(key, *args):
    t = I18N[key][[c for c, _ in LANGS].index(_LANG["v"])]
    return t % args if args else t



# ---------------------------------------------------------------- nombres
def raw_to_fs(raw: bytes) -> str:
    """bytes del VPK -> nombre seguro para Windows/Linux (reversible)."""
    out = []
    for i, b in enumerate(raw):
        ch = None
        if b >= 0x20 and b != 0x7F:
            try:
                ch = bytes([b]).decode("cp1252")
            except UnicodeDecodeError:
                ch = None
        if ch is None or ch in _BAD:
            out.append("%%%02X" % b)
        else:
            out.append(ch)
    s = "".join(out)
    # Windows no admite punto o espacio al final
    if s and s[-1] in ". ":
        s = s[:-1] + "%%%02X" % ord(s[-1])
    if s in (".", ".."):
        s = "".join("%%%02X" % ord(c) for c in s)
    return s


def fs_to_raw(name: str) -> bytes:
    out = bytearray()
    i = 0
    while i < len(name):
        c = name[i]
        if c == "%" and i + 2 < len(name) + 0 and _is_hex(name[i + 1:i + 3]):
            out.append(int(name[i + 1:i + 3], 16))
            i += 3
        else:
            try:
                out += c.encode("cp1252")
            except UnicodeEncodeError:
                raise SystemExit(
                    "Nombre no representable en el VPK (caracter fuera de cp1252): %r" % name)
            i += 1
    return bytes(out)


def _is_hex(s):
    return len(s) == 2 and all(c in "0123456789abcdefABCDEF" for c in s)


# ---------------------------------------------------------------- progreso
def console_progress(done, total, fdone, ftotal, name, final=False):
    pct = 100.0 if total == 0 else done * 100.0 / total
    if sys.stdout.isatty():
        w = 30
        k = int(w * pct / 100)
        line = "\r[%s%s] %5.1f%%  %d/%d %s  %s" % (
            "#" * k, "-" * (w - k), pct, fdone, ftotal, tr("c_files_n"), name[-35:].ljust(35))
        sys.stdout.write(line + ("\n" if final else ""))
        sys.stdout.flush()
    else:
        step = int(pct // 10)
        if final or step > console_progress.last:
            console_progress.last = step
            print("%3d%%  %d/%d %s" % (int(pct), fdone, ftotal, tr("c_files_n")))
console_progress.last = -1

progress_cb = console_progress   # la ventana lo reemplaza


class Progress:
    def __init__(self, total_bytes, total_files):
        self.total, self.ftotal = total_bytes, total_files
        self.done = self.fdone = 0
        self.name = ""
        self.last = 0.0
        console_progress.last = -1
        self._emit(False)

    def _emit(self, final):
        progress_cb(self.done, self.total, self.fdone, self.ftotal, self.name, final) \
            if progress_cb is console_progress else \
            progress_cb(self.done, self.total, self.fdone, self.ftotal, self.name)

    def add(self, nbytes, name=None):
        self.done += nbytes
        if name is not None:
            self.name = name
        now = time.time()
        if now - self.last >= 0.05:
            self.last = now
            self._emit(False)

    def file_done(self):
        self.fdone += 1

    def finish(self):
        self.done, self.fdone = self.total, self.ftotal
        self._emit(True)


# ---------------------------------------------------------------- lectura
def read_toc(f):
    f.seek(0, 2)
    total = f.tell()
    f.seek(0)
    head = f.read(HEADER_SIZE)
    if len(head) < HEADER_SIZE or head[:6] != MAGIC:
        raise SystemExit(tr("e_notvpk"))
    hdr_extra = head[6:0x16]
    data_start, count, toc_off = struct.unpack_from("<III", head, 0x16)
    if not (HEADER_SIZE <= toc_off <= total):
        raise SystemExit(tr("e_tocoff", toc_off))
    f.seek(toc_off)
    toc = f.read(total - toc_off)
    recs, p = [], 0
    try:
        while p < len(toc):
            nl, = struct.unpack_from("<I", toc, p); p += 4
            name = toc[p:p + nl]; p += nl
            dl, = struct.unpack_from("<I", toc, p); p += 4
            dr = toc[p:p + dl]; p += dl
            flag, s1, s2, off, tag, typ = struct.unpack_from("<iIIIII", toc, p); p += 24
            if name.endswith(b"\0"):
                name = name[:-1]
            if dr.endswith(b"\0"):
                dr = dr[:-1]
            recs.append(dict(name=name, dir=dr, flag=flag, size=s1, size2=s2,
                             off=off, tag=tag, type=typ))
    except struct.error:
        raise SystemExit(tr("e_toctrunc"))
    if len(recs) != count:
        print(tr("c_warn_hdr", count, len(recs)),
              file=sys.stderr)
    return dict(hdr_extra=hdr_extra, data_start=data_start, toc_off=toc_off,
                total=total, recs=recs)


def rec_fs_path(r):
    """Ruta relativa en disco (con '/') de un registro."""
    parts = [raw_to_fs(x) for x in r["dir"].split(b"\\") if x]
    parts.append(raw_to_fs(r["name"]))
    return "/".join(parts)


# ---------------------------------------------------------------- comandos
def cmd_list(vpk):
    with open(vpk, "rb") as f:
        t = read_toc(f)
    nf = nd = 0
    for r in t["recs"]:
        if r["type"] == 2:
            nf += 1
            print("%10d  %10d  %s" % (r["off"], r["size"], rec_fs_path(r)))
        else:
            nd += 1
    print(tr("c_list_sum", nf, nd, t["toc_off"], t["total"]))


def cmd_unpack(vpk, outdir):
    with open(vpk, "rb") as f:
        t = read_toc(f)
        os.makedirs(outdir, exist_ok=True)
        order = []
        n = 0
        fl = [r for r in t["recs"] if r["type"] == 2]
        pr = Progress(sum(r["size"] for r in fl), len(fl))
        for r in t["recs"]:
            rel = rec_fs_path(r)
            dest = os.path.join(outdir, *rel.split("/"))
            if r["type"] == 1:
                os.makedirs(dest, exist_ok=True)
                order.append(["d", rel, r["flag"]])
                continue
            if r["off"] + r["size"] > t["toc_off"]:
                raise SystemExit(tr("e_range", rel))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            f.seek(r["off"])
            left = r["size"]
            with open(dest, "wb") as o:
                while left:
                    chunk = f.read(min(COPY_BUF, left))
                    if not chunk:
                        raise SystemExit(tr("e_filetrunc", rel))
                    o.write(chunk)
                    left -= len(chunk)
                    pr.add(len(chunk), rel)
            order.append(["f", rel, r["flag"]])
            n += 1
            pr.file_done()
        pr.finish()
    with open(os.path.join(outdir, MANIFEST), "w", encoding="utf-8") as m:
        json.dump(dict(hdr_extra=t["hdr_extra"].hex(), order=order), m,
                  ensure_ascii=False, indent=0)
    print(tr("be_unpacked", n, outdir))


def cmd_extract_items(vpk, items, outdir):
    """Extrae solo algunos registros. items = lista de (tipo, registro, ruta_relativa_en_disco)."""
    with open(vpk, "rb") as f:
        total = os.path.getsize(vpk)
        files = [it for it in items if it[0] == "f"]
        pr = Progress(sum(r["size"] for _, r, _ in files), len(files))
        os.makedirs(outdir, exist_ok=True)
        n = 0
        for kind, r, rel in items:
            dest = os.path.join(outdir, *rel.split("/"))
            if kind == "d":
                os.makedirs(dest, exist_ok=True)
                continue
            if r["off"] + r["size"] > total:
                raise SystemExit(tr("e_range", rel))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            f.seek(r["off"])
            left = r["size"]
            with open(dest, "wb") as o:
                while left:
                    chunk = f.read(min(COPY_BUF, left))
                    if not chunk:
                        raise SystemExit(tr("e_filetrunc", rel))
                    o.write(chunk)
                    left -= len(chunk)
                    pr.add(len(chunk), rel)
            n += 1
            pr.file_done()
        pr.finish()
    print(tr("be_extracted", n, outdir))


def select_items(recs, r):
    """Registros a extraer al elegir r (archivo o carpeta con todo su contenido)."""
    def parts(raw):
        return [raw_to_fs(x) for x in raw.split(b"\\") if x]
    if r["type"] == 2:
        return [("f", r, raw_to_fs(r["name"]))]
    prefix = r["dir"] + r["name"] + b"\\"
    top = raw_to_fs(r["name"])
    items = [("d", r, top)]
    for x in recs:
        if x is r:
            continue
        if x["type"] == 2 and x["dir"].startswith(prefix):
            rel = "/".join([top] + parts(x["dir"][len(prefix):]) + [raw_to_fs(x["name"])])
            items.append(("f", x, rel))
        elif x["type"] == 1 and (x["dir"] + x["name"] + b"\\").startswith(prefix):
            rel = "/".join([top] + parts(x["dir"][len(prefix):]) + [raw_to_fs(x["name"])])
            items.append(("d", x, rel))
    return items


def select_many(recs, chosen):
    """Une varios elementos elegidos (archivos y/o carpetas) sin repetir registros
    ni pisar nombres iguales."""
    items, seen, rels = [], set(), set()
    for r in chosen:
        for kind, x, rel in select_items(recs, r):
            if id(x) in seen:
                continue
            seen.add(id(x))
            if kind == "f" and rel.lower() in rels:
                base, ext = os.path.splitext(rel)
                k = 2
                while ("%s (%d)%s" % (base, k, ext)).lower() in rels:
                    k += 1
                rel = "%s (%d)%s" % (base, k, ext)
            rels.add(rel.lower())
            items.append((kind, x, rel))
    return items


# ---------------------------------------------------------------- visor de texturas .tex
def _rgb565(c):
    r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
    return (r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)


def decode_dxt(w, h, fmt, data, step=1):
    """Decodifica DXT1 (fmt 0) o DXT5 (fmt 1) tomando 1 de cada 'step' pixeles.
    Devuelve (ancho, alto, bytearray RGBA)."""
    bw, bh = (w + 3) // 4, (h + 3) // 4
    bpb = 8 if fmt == 0 else 16
    ow, oh = (w + step - 1) // step, (h + step - 1) // step
    out = bytearray(ow * oh * 4)
    for by in range(bh):
        ys = [j for j in range(4) if (by * 4 + j) % step == 0 and by * 4 + j < h]
        if not ys:
            continue
        for bx in range(bw):
            xs = [i for i in range(4) if (bx * 4 + i) % step == 0 and bx * 4 + i < w]
            if not xs:
                continue
            o = (by * bw + bx) * bpb
            blk = data[o:o + bpb]
            if len(blk) < bpb:
                continue
            if fmt == 1:
                a0, a1 = blk[0], blk[1]
                abits = int.from_bytes(blk[2:8], "little")
                if a0 > a1:
                    al = [a0, a1] + [((7 - k) * a0 + k * a1) // 7 for k in range(1, 7)]
                else:
                    al = [a0, a1] + [((5 - k) * a0 + k * a1) // 5 for k in range(1, 5)] + [0, 255]
                cb = blk[8:16]
            else:
                cb = blk
            c0, c1, bits = struct.unpack("<HHI", cb)
            r0, g0, b0 = _rgb565(c0)
            r1, g1, b1 = _rgb565(c1)
            if c0 > c1 or fmt == 1:
                pal = [(r0, g0, b0, 255), (r1, g1, b1, 255),
                       ((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3, 255),
                       ((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3, 255)]
            else:
                pal = [(r0, g0, b0, 255), (r1, g1, b1, 255),
                       ((r0 + r1) // 2, (g0 + g1) // 2, (b0 + b1) // 2, 255), (0, 0, 0, 0)]
            for j in ys:
                for i in xs:
                    k = j * 4 + i
                    px = pal[(bits >> (2 * k)) & 3]
                    a = px[3] if fmt == 0 else al[(abits >> (3 * k)) & 7]
                    q = (((by * 4 + j) // step) * ow + (bx * 4 + i) // step) * 4
                    out[q], out[q + 1], out[q + 2], out[q + 3] = px[0], px[1], px[2], a
    return ow, oh, out


def _png_rgb(w, h, raw):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def tex_preview(data, box=440, ignore_alpha=False):
    """Convierte un .tex (TeX2, DXT1/DXT5) en un PNG que cabe en box x box.
    Devuelve (bytes_png, texto_info). La transparencia se muestra sobre un tablero gris."""
    if data[:4] != b"TeX2":
        raise ValueError("no es un TeX2")
    fmt = data[4]
    if fmt not in (0, 1):
        raise ValueError("formato %d no soportado" % fmt)
    w, h, sz = struct.unpack("<III", data[9:21])
    if w == 0 or h == 0 or w > 8192 or h > 8192:
        raise ValueError("tamano invalido %dx%d" % (w, h))
    step = 1
    while max(w, h) // step > 1024:
        step *= 2
    ow, oh, rgba = decode_dxt(w, h, fmt, data[21:21 + sz], step)
    sc = min(box / ow, box / oh, 4.0)
    nw, nh = max(1, int(ow * sc)), max(1, int(oh * sc))
    xi = [min(ow - 1, int(x / sc)) for x in range(nw)]
    raw = bytearray()
    for y in range(nh):
        base = min(oh - 1, int(y / sc)) * ow * 4
        row = bytearray(nw * 3)
        for x in range(nw):
            q = base + xi[x] * 4
            r, g, b, a = rgba[q], rgba[q + 1], rgba[q + 2], rgba[q + 3]
            if a != 255 and not ignore_alpha:
                bg = 205 if ((x >> 3) + (y >> 3)) & 1 else 140
                r, g, b = (r * a + bg * (255 - a)) // 255, (g * a + bg * (255 - a)) // 255, \
                          (b * a + bg * (255 - a)) // 255
            row[x * 3:x * 3 + 3] = bytes((r, g, b))
        raw += b"\0" + row
    return _png_rgb(nw, nh, bytes(raw)), "%dx%d  %s" % (w, h, "DXT1" if fmt == 0 else "DXT5")


def read_tex_bytes(vpk, rec):
    """Lee de un VPK solo lo necesario para mostrar una textura (cabecera + nivel principal)."""
    with open(vpk, "rb") as f:
        f.seek(rec["off"])
        head = f.read(21)
        if len(head) < 21 or head[:4] != b"TeX2":
            raise ValueError("no es un TeX2")
        w, h = struct.unpack("<II", head[9:17])
        need = ((w + 3) // 4) * ((h + 3) // 4) * (8 if head[4] == 0 else 16)
        need = min(need, max(0, rec["size"] - 21))
        return head + f.read(need)


# ---------------------------------------------------------------- copia de seguridad / edicion directa
_BACKED = set()   # VPK que ya tienen copia .bak en esta sesion


def _bak_name(vpk):
    n = vpk + ".bak"
    k = 1
    while os.path.exists(n):
        n = "%s.%d.bak" % (vpk, k)
        k += 1
    return n


def backup_copy(vpk):
    """Hace una copia .bak del VPK antes del primer cambio directo de la sesion."""
    key = os.path.realpath(vpk)
    if key in _BACKED:
        return None
    bak = _bak_name(vpk)
    pr = Progress(os.path.getsize(vpk), 1)
    label = "Copia de seguridad: " + os.path.basename(bak)
    with open(vpk, "rb") as fi, open(bak, "wb") as fo:
        while True:
            c = fi.read(COPY_BUF)
            if not c:
                break
            fo.write(c)
            pr.add(len(c), label)
    pr.file_done()
    pr.finish()
    _BACKED.add(key)
    print(tr("be_backup", bak))
    return bak


def cmd_replace(vpk, rec, srcfile):
    """Reemplazo en el sitio (ver replace_in_vpk) con copia .bak automatica."""
    backup_copy(vpk)
    w, orig, new = replace_in_vpk(vpk, rec, srcfile)
    if new == orig:
        caso = tr("be_same")
    elif new > orig:
        caso = tr("be_bigger", w, new)
    else:
        caso = tr("be_smaller", orig - new)
    print(tr("be_replaced", rec_display(rec), srcfile, caso))


def _toc_bytes(r):
    nm, dr = r["name"], r["dir"]
    b = struct.pack("<I", len(nm) + 1) + nm + b"\0"
    b += struct.pack("<I", len(dr) + 1 if dr else 0) + (dr + b"\0" if dr else b"")
    return b + struct.pack("<iIIIII", r["flag"], r["size"], r["size"], r["off"], r["tag"], r["type"])


def plan_add(recs, target, files=(), folder=None):
    """Prepara lo que se va a anadir dentro de la carpeta interna 'target' (bytes con \\ final).
    Devuelve (adds, conflictos): conflictos = archivos que ya existen (mismo nombre)."""
    adds = []
    existing = {(r["dir"].upper(), r["name"].upper()) for r in recs if r["type"] == 2}
    for p in files:
        adds.append(dict(kind="f", dir=target, name=fs_to_raw(os.path.basename(p)), src=p))

    def add_dir(path, parent):
        nm = fs_to_raw(os.path.basename(os.path.normpath(path)))
        adds.append(dict(kind="d", dir=parent, name=nm, src=None))
        child = parent + nm + b"\\"
        for e in sorted(os.scandir(path), key=lambda e: e.name.upper()):
            if e.is_dir():
                add_dir(e.path, child)
            elif e.name != MANIFEST:
                adds.append(dict(kind="f", dir=child, name=fs_to_raw(e.name), src=e.path))
    if folder:
        add_dir(folder, target)
    conflicts = [a for a in adds if a["kind"] == "f" and (a["dir"].upper(), a["name"].upper()) in existing]
    return adds, conflicts


def modify_vpk(vpk, remove_keys=(), adds=()):
    """Edita el VPK: elimina registros (clave = (dir, nombre, tipo)) y anade o reemplaza archivos
    y carpetas. Reescribe el VPK completo en un archivo temporal (datos contiguos, sin restos),
    deja el original como copia .bak (una vez por sesion) y pone el nuevo en su lugar."""
    with open(vpk, "rb") as f0:
        t = read_toc(f0)
    old = t["recs"]
    remove_keys = set(remove_keys)
    keep = [r for r in old if (r["dir"], r["name"], r["type"]) not in remove_keys]
    removed = len(old) - len(keep)
    index = {(r["dir"].upper(), r["name"].upper(), r["type"]): r for r in keep}
    new_recs, n_new, n_rep = [], 0, 0
    for a in adds:
        typ = 1 if a["kind"] == "d" else 2
        k = (a["dir"].upper(), a["name"].upper(), typ)
        if k in index:
            if typ == 2:
                index[k]["src"] = a["src"]
                n_rep += 1
            continue
        top = (a["dir"] == b"")
        r = dict(name=a["name"], dir=a["dir"], flag=-1 if (top and typ == 1) else 0, size=0,
                 size2=0, off=0, type=typ, src=a["src"],
                 tag=(TAG_ROOT if top else TAG_DIR) if typ == 1 else TAG_FILE)
        new_recs.append(r)
        index[k] = r
        if typ == 2:
            n_new += 1
    allr = keep + new_recs
    # orden de la tabla: por carpeta, sus entradas y luego cada subcarpeta (como el original)
    kids = {}
    for r in allr:
        kids.setdefault(r["dir"], []).append(r)
    out, seen_dirs = [], set()

    def emit(d):
        if d in seen_dirs:
            return
        seen_dirs.add(d)
        items = kids.get(d, [])
        out.extend(items)
        for r in items:
            if r["type"] == 1:
                emit(r["dir"] + r["name"] + b"\\")
    emit(b"")
    ids = {id(r) for r in out}
    out.extend(r for r in allr if id(r) not in ids)   # huerfanos (por si acaso)

    files = [r for r in out if r["type"] == 2]
    sizes = [os.path.getsize(r["src"]) if r.get("src") else r["size"] for r in files]
    pr = Progress(sum(sizes), len(files))
    tmp = vpk + ".tmp"
    bak = None
    try:
        with open(vpk, "rb") as fi, open(tmp, "wb") as o:
            o.write(b"\0" * HEADER_SIZE)
            toc = bytearray()
            for r in out:
                if r["type"] == 2:
                    off = o.tell()
                    label = rec_display(r)
                    if r.get("src"):
                        with open(r["src"], "rb") as fs_:
                            while True:
                                c = fs_.read(COPY_BUF)
                                if not c:
                                    break
                                o.write(c)
                                pr.add(len(c), label)
                    else:
                        fi.seek(r["off"])
                        left = r["size"]
                        while left:
                            c = fi.read(min(COPY_BUF, left))
                            if not c:
                                raise SystemExit(tr("e_vpktrunc", label))
                            o.write(c)
                            left -= len(c)
                            pr.add(len(c), label)
                    if o.tell() >= 0xFFFFFFFF:
                        raise SystemExit(tr("e_4gb_vpk"))
                    r["off"], r["size"] = off, o.tell() - off
                    pr.file_done()
                toc += _toc_bytes(r)
            toc_off = o.tell()
            o.write(toc)
            o.seek(0)
            o.write(MAGIC + t["hdr_extra"] + struct.pack("<III", HEADER_SIZE, len(out), toc_off))
        pr.finish()
        key = os.path.realpath(vpk)
        if key not in _BACKED:
            bak = _bak_name(vpk)
            os.replace(vpk, bak)
            _BACKED.add(key)
        try:
            os.replace(tmp, vpk)
        except Exception:
            if bak:
                os.replace(bak, vpk)
                _BACKED.discard(key)
                bak = None
            raise
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    if bak:
        print(tr("be_backup", bak))
    print(tr("be_modified", n_new, n_rep, removed))


def cmd_pack(src, out):
    src = os.path.abspath(src)
    if not os.path.isdir(src):
        raise SystemExit(tr("e_nofolder", src))
    rank, hdr_extra, flags = {}, DEFAULT_HDR_EXTRA, {}
    mpath = os.path.join(src, MANIFEST)
    if os.path.isfile(mpath):
        with open(mpath, encoding="utf-8") as m:
            man = json.load(m)
        hdr_extra = bytes.fromhex(man["hdr_extra"])
        for i, (k, rel, fl) in enumerate(man["order"]):
            rank[(k, rel.lower())] = i
            flags[rel.lower()] = fl

    def sort_key(kind, rel, name):
        return (rank.get((kind, rel.lower()), 1 << 30), fs_to_raw(name).upper())

    # Orden de la tabla (igual al original): por cada carpeta se escriben sus
    # entradas (subcarpetas y archivos mezclados, orden alfabetico sin distinguir
    # mayusculas) y luego se entra en cada subcarpeta.
    entries = []   # (tipo, ruta relativa)

    def emit(rel):
        base = os.path.join(src, *rel.split("/")) if rel else src
        items = []
        for e in os.scandir(base):
            if rel == "" and e.name == MANIFEST:
                continue
            r2 = (rel + "/" + e.name) if rel else e.name
            kind = "d" if e.is_dir() else "f"
            items.append((sort_key(kind, r2, e.name), kind, r2))
        items.sort(key=lambda x: x[0])
        for _, kind, r2 in items:
            entries.append((kind, r2))
        for _, kind, r2 in items:
            if kind == "d":
                emit(r2)
    emit("")
    n_dirs = sum(1 for k, _ in entries if k == "d")
    n_files = len(entries) - n_dirs

    def raw_dir(rel):
        parts = rel.split("/")[:-1]
        return b"".join(fs_to_raw(p) + b"\\" for p in parts)

    toc = bytearray()

    def add(name, dr, flag, size, off, tag, typ):
        toc.extend(struct.pack("<I", len(name) + 1)); toc.extend(name + b"\0")
        toc.extend(struct.pack("<I", len(dr) + 1 if dr else 0))
        if dr:
            toc.extend(dr + b"\0")
        toc.extend(struct.pack("<iIIIII", flag, size, size, off, tag, typ))

    tmp = out + ".tmp"
    fsizes = [os.path.getsize(os.path.join(src, *rel.split("/")))
              for k, rel in entries if k == "f"]
    pr = Progress(sum(fsizes), len(fsizes))
    with open(tmp, "wb") as o:
        o.write(b"\0" * HEADER_SIZE)
        for kind, rel in entries:
            nm = fs_to_raw(rel.split("/")[-1])
            if kind == "d":
                top = "/" not in rel
                add(nm, raw_dir(rel), -1 if top else 0, 0, 0,
                    TAG_ROOT if top else TAG_DIR, 1)
                continue
            p = os.path.join(src, *rel.split("/"))
            off = o.tell()
            with open(p, "rb") as fin:
                while True:
                    chunk = fin.read(COPY_BUF)
                    if not chunk:
                        break
                    o.write(chunk)
                    pr.add(len(chunk), rel)
            pr.file_done()
            size = o.tell() - off
            if o.tell() >= 0xFFFFFFFF:
                raise SystemExit(tr("e_4gb_file"))
            add(nm, raw_dir(rel), 0, size, off, TAG_FILE, 2)
        toc_off = o.tell()
        o.write(toc)
        o.seek(0)
        o.write(MAGIC + hdr_extra + struct.pack("<III", HEADER_SIZE,
                n_dirs + n_files, toc_off))
    os.replace(tmp, out)
    pr.finish()
    print(tr("be_created", out, n_files, n_dirs, os.path.getsize(out)))


# ---------------------------------------------------------------- TEX <-> DDS
# Conversion de texturas .tex de Torrente Online (formato 'TeX2') <-> .dds (DXT1/DXT5).
def mips(w, h, bpb, size):
    n, tot = 0, 0
    while tot < size:
        tot += max(w // 4, 1) * max(h // 4, 1) * bpb
        w, h, n = max(w // 2, 1), max(h // 2, 1), n + 1
    return n


def tex2dds(b):
    if b[:4] != b'TeX2':
        raise ValueError('no es un TeX2')
    fmt = b[4]
    w, h, sz = struct.unpack('<III', b[9:21])
    fourcc = {0: b'DXT1', 1: b'DXT5'}[fmt]
    bpb = 8 if fmt == 0 else 16
    n = mips(w, h, bpb, sz)
    flags = 0x81007 | (0x20000 if n > 1 else 0)
    caps = 0x1000 | (0x400008 if n > 1 else 0)
    hdr = (b'DDS ' + struct.pack('<7I', 124, flags, h, w, sz, 0, n) + b'\0' * 44 +
           struct.pack('<II4s5I', 32, 4, fourcc, 0, 0, 0, 0, 0) +
           struct.pack('<5I', caps, 0, 0, 0, 0))
    return hdr + b[21:21 + sz]


def dds2tex(b):
    """Acepta DXT1/DXT5 (tambien BC1/BC3 con cabecera DX10). Se queda SOLO con el nivel
    principal: los .tex originales casi nunca llevan mipmaps y el juego se cuelga si
    el tamano de datos no coincide con lo que espera."""
    if b[:4] != b'DDS ':
        raise ValueError('no es un DDS')
    h, w = struct.unpack('<II', b[12:20])
    fc = b[84:88]
    off = 128
    if fc == b'DX10':
        dxgi = struct.unpack('<I', b[128:132])[0]
        off = 148
        fc = {70: b'DXT1', 71: b'DXT1', 72: b'DXT1', 76: b'DXT5', 77: b'DXT5',
              78: b'DXT5'}.get(dxgi, b'DX10/%d' % dxgi)
    fmt = {b'DXT1': 0, b'DXT5': 1}.get(fc)
    if fmt is None:
        raise ValueError('formato %r no soportado: guardalo como DXT1 (sin alfa) o DXT5 (con alfa)' % fc)
    bpb = 8 if fmt == 0 else 16
    sz = max(w // 4, 1) * max(h // 4, 1) * bpb
    data = b[off:off + sz]
    if len(data) != sz:
        raise ValueError('el DDS esta incompleto')
    return b'TeX2' + bytes([fmt]) + struct.pack('<I', 1) + struct.pack('<III', w, h, sz) + data


# ---- PNG <-> RGBA (sin librerias externas) y compresion DXT1/DXT5
_PNG_SIG = b"\x89PNG\r\n\x1a\n"


def rgba_to_png(w, h, rgba):
    """RGBA (bytes) -> PNG. Si no hay transparencia se guarda como RGB (mas liviano)."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    if min(rgba[3::4]) == 255:
        rgb = bytearray(w * h * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = rgba[0::4], rgba[1::4], rgba[2::4]
        ct, bpp, px = 2, 3, rgb
    else:
        ct, bpp, px = 6, 4, rgba
    raw = bytearray()
    for y in range(h):
        raw += b"\0" + px[y * w * bpp:(y + 1) * w * bpp]
    return (_PNG_SIG + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, ct, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def _png_unfilter(raw, pos, ph, rowbytes, bpp):
    rows, prev = [], bytearray(rowbytes)
    for _ in range(ph):
        ft = raw[pos]
        line = bytearray(raw[pos + 1:pos + 1 + rowbytes])
        pos += 1 + rowbytes
        if len(line) < rowbytes:
            raise ValueError("PNG")
        if ft == 1:
            for i in range(bpp, rowbytes):
                line[i] = (line[i] + line[i - bpp]) & 255
        elif ft == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, prev))
        elif ft == 3:
            for i in range(rowbytes):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(rowbytes):
                a = line[i - bpp] if i >= bpp else 0
                c = prev[i - bpp] if i >= bpp else 0
                b = prev[i]
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        elif ft != 0:
            raise ValueError("PNG")
        rows.append(line)
        prev = line
    return rows, pos


def _png_row_rgba(line, pw, ct, bd, pal4, trns):
    """Una fila de PNG -> pw*4 bytes RGBA."""
    out = bytearray(pw * 4)
    if bd == 16:                       # nos quedamos con el byte alto de cada muestra
        line, bd = line[0::2], 8
    if bd < 8:                         # muestras de 1, 2 o 4 bits
        mask, per = (1 << bd) - 1, 8 // bd
        sm = [(line[x // per] >> (8 - bd * (x % per + 1))) & mask for x in range(pw)]
    else:
        sm = line
    if ct == 3:
        out[:] = b"".join(pal4[i] if i < len(pal4) else b"\0\0\0\xff" for i in sm[:pw])
        return out
    sc = 255 // ((1 << bd) - 1) if bd < 8 else 1
    if ct == 0:
        g = bytes(v * sc for v in sm[:pw]) if bd < 8 else bytes(sm[:pw])
        out[0::4] = out[1::4] = out[2::4] = g
        out[3::4] = b"\xff" * pw
        if trns and len(trns) >= 2:
            tv = trns[1] if bd == 8 else (trns[1] * sc)
            for x in range(pw):
                if g[x] == tv:
                    out[x * 4 + 3] = 0
    elif ct == 2:
        out[0::4], out[1::4], out[2::4] = sm[0:pw * 3:3], sm[1:pw * 3:3], sm[2:pw * 3:3]
        out[3::4] = b"\xff" * pw
        if trns and len(trns) >= 6:
            tr_, tg, tb = trns[1], trns[3], trns[5]
            for x in range(pw):
                if (out[x * 4], out[x * 4 + 1], out[x * 4 + 2]) == (tr_, tg, tb):
                    out[x * 4 + 3] = 0
    elif ct == 4:
        g = sm[0:pw * 2:2]
        out[0::4] = out[1::4] = out[2::4] = g
        out[3::4] = sm[1:pw * 2:2]
    else:                              # 6: RGBA
        out[:] = sm[:pw * 4]
    return out


def png_to_rgba(data):
    """PNG (todos los tipos de color, 1-16 bits, entrelazado Adam7) -> (ancho, alto, bytearray RGBA)."""
    try:
        if data[:8] != _PNG_SIG:
            raise ValueError("PNG")
        pos, idat, plte, trns, hdr = 8, [], None, None, None
        while pos + 8 <= len(data):
            ln, typ = struct.unpack(">I4s", data[pos:pos + 8])
            body = data[pos + 8:pos + 8 + ln]
            pos += 12 + ln
            if typ == b"IHDR":
                hdr = struct.unpack(">IIBBBBB", body)
            elif typ == b"PLTE":
                plte = body
            elif typ == b"tRNS":
                trns = body
            elif typ == b"IDAT":
                idat.append(body)
            elif typ == b"IEND":
                break
        w, h, bd, ct, _cm, _fl, il = hdr
        if ct not in (0, 2, 3, 4, 6) or bd not in (1, 2, 4, 8, 16) or w < 1 or h < 1:
            raise ValueError("PNG")
        raw = zlib.decompress(b"".join(idat))
        nch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ct]
        pbits = nch * bd
        bpp = max(1, pbits // 8)
        pal4 = []
        if ct == 3:
            for i in range(len(plte) // 3):
                al = trns[i] if trns and i < len(trns) else 255
                pal4.append(bytes((plte[i * 3], plte[i * 3 + 1], plte[i * 3 + 2], al)))
        out = bytearray(w * h * 4)
        if il == 0:
            passes = [(0, 0, 1, 1)]
        else:
            passes = [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
                      (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]
        rp = 0
        for xs, ys, dx, dy in passes:
            pw, ph = (w - xs + dx - 1) // dx, (h - ys + dy - 1) // dy
            if pw <= 0 or ph <= 0:
                continue
            rowbytes = (pw * pbits + 7) // 8
            rows, rp = _png_unfilter(raw, rp, ph, rowbytes, bpp)
            for y2, line in enumerate(rows):
                px = _png_row_rgba(line, pw, ct, bd, pal4, trns)
                y = ys + y2 * dy
                if dx == 1:
                    out[y * w * 4:(y + 1) * w * 4] = px
                else:
                    for x2 in range(pw):
                        o = (y * w + xs + x2 * dx) * 4
                        out[o:o + 4] = px[x2 * 4:x2 * 4 + 4]
        return w, h, out
    except (ValueError, KeyError, TypeError, IndexError, zlib.error, struct.error):
        raise ValueError(tr("png_bad"))


def _q565(r, g, b):
    return (((r * 31 + 127) // 255) << 11) | (((g * 63 + 127) // 255) << 5) | ((b * 31 + 127) // 255)


def _dxt_color_block(px, allpx=None):
    """px: tuplas (r, g, b) que definen los dos colores; allpx: los 16 pixeles a indexar (por defecto px).
    Devuelve 8 bytes (dos colores 565 + 16 indices de 2 bits)."""
    allpx = allpx or px
    n = len(px)
    rs, gs, bs = [p[0] for p in px], [p[1] for p in px], [p[2] for p in px]
    mnr, mxr, mng, mxg, mnb, mxb = min(rs), max(rs), min(gs), max(gs), min(bs), max(bs)
    if (mnr, mng, mnb) == (mxr, mxg, mxb):
        q = _q565(mxr, mxg, mxb)
        return struct.pack("<HHI", q, q, 0)
    ir, ig, ib = (mxr - mnr) >> 4, (mxg - mng) >> 4, (mxb - mnb) >> 4     # recorte del cuadro
    hi = [mxr - ir, mxg - ig, mxb - ib]
    lo = [mnr + ir, mng + ig, mnb + ib]
    mr, mg, mb = sum(rs) / float(n), sum(gs) / float(n), sum(bs) / float(n)
    cg = sum((r - mr) * (g - mg) for r, g in zip(rs, gs))
    cb = sum((r - mr) * (b - mb) for r, b in zip(rs, bs))
    if cg < 0:                         # la diagonal del cuadro baja en ese canal
        hi[1], lo[1] = lo[1], hi[1]
    if cb < 0:
        hi[2], lo[2] = lo[2], hi[2]
    q0, q1 = _q565(*hi), _q565(*lo)
    if q0 < q1:
        q0, q1 = q1, q0
    if q0 == q1:
        return struct.pack("<HHI", q0, q1, 0)
    r0, g0, b0 = _rgb565(q0)
    r1, g1, b1 = _rgb565(q1)
    dr, dg, db = r1 - r0, g1 - g0, b1 - b0
    den = dr * dr + dg * dg + db * db
    bits = 0
    remap = (0, 2, 3, 1)
    for k, (r, g, b) in enumerate(allpx):
        dot = (r - r0) * dr + (g - g0) * dg + (b - b0) * db
        j = 0 if dot <= 0 else min(3, (dot * 6 + den) // (2 * den))
        bits |= remap[j] << (2 * k)
    return struct.pack("<HHI", q0, q1, bits)


def _dxt_alpha_block(al):
    amin, amax = min(al), max(al)
    if amin == amax:
        return bytes((amax, amax)) + bytes(6)
    span = amax - amin
    bits = 0
    for k, a in enumerate(al):
        j = ((amax - a) * 7 + span // 2) // span          # 0 = amax ... 7 = amin
        bits |= (0 if j == 0 else 1 if j == 7 else j + 1) << (3 * k)
    return bytes((amax, amin)) + bits.to_bytes(6, "little")


def encode_dxt(w, h, rgba, fmt):
    """RGBA -> DXT1 (fmt 0) o DXT5 (fmt 1), solo el nivel principal (sin mipmaps)."""
    bw, bh = max(w // 4, 1), max(h // 4, 1)
    out = bytearray()
    for by in range(bh):
        ys = [min(by * 4 + j, h - 1) for j in range(4)]
        for bx in range(bw):
            xs = [min(bx * 4 + i, w - 1) for i in range(4)]
            pix = []
            for y in ys:
                base = y * w
                for x in xs:
                    o = (base + x) * 4
                    pix.append((rgba[o], rgba[o + 1], rgba[o + 2], rgba[o + 3]))
            rgb = [p[:3] for p in pix]
            if fmt == 1:
                out += _dxt_alpha_block([p[3] for p in pix])
                vis = [p[:3] for p in pix if p[3] > 0] or rgb     # los transparentes no aportan color
                out += _dxt_color_block(vis, rgb)
            else:
                out += _dxt_color_block(rgb)
    return bytes(out)


def tex2png(b):
    if b[:4] != b'TeX2':
        raise ValueError('no es un TeX2')
    fmt = b[4]
    if fmt not in (0, 1):
        raise ValueError('formato %d no soportado' % fmt)
    w, h, sz = struct.unpack('<III', b[9:21])
    ow, oh, rgba = decode_dxt(w, h, fmt, b[21:21 + sz], 1)
    return rgba_to_png(ow, oh, rgba)


def png2tex(b):
    """PNG -> .tex (DXT1 si no tiene transparencia, DXT5 si la tiene). Ancho y alto multiplos de 4."""
    w, h, rgba = png_to_rgba(b)
    if (w >= 4 and w % 4) or (h >= 4 and h % 4):
        raise ValueError(tr("png_size", w, h))
    fmt = 1 if min(rgba[3::4]) < 255 else 0
    data = encode_dxt(w, h, rgba, fmt)
    return b'TeX2' + bytes([fmt]) + struct.pack('<I', 1) + struct.pack('<III', w, h, len(data)) + data


TEX_EXTS = ('.tex', '.dds', '.png')
TEX_AUTO = {'.tex': 'dds', '.dds': 'tex', '.png': 'tex'}


def convertir_textura(p, destino=None, target='auto'):
    """Convierte un .tex / .dds / .png al formato 'target' (tex, dds, png).
    'auto': .tex -> .dds, .dds -> .tex, .png -> .tex. Devuelve la ruta creada (None si no hay nada que hacer)."""
    ext = os.path.splitext(p)[1].lower()
    if ext not in TEX_EXTS:
        return None
    tgt = TEX_AUTO[ext] if target in (None, 'auto') else target
    if tgt == ext[1:]:
        return None
    src_dir = os.path.dirname(os.path.abspath(p))
    if destino:
        out_dir = destino
    else:
        out_dir = src_dir if os.path.basename(src_dir) == 'convertidos' else os.path.join(src_dir, 'convertidos')
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(p))[0]
    with open(p, 'rb') as fh:
        data = fh.read()
    tex = data if ext == '.tex' else (dds2tex(data) if ext == '.dds' else png2tex(data))
    res = tex if tgt == 'tex' else (tex2dds(tex) if tgt == 'dds' else tex2png(tex))
    out = os.path.join(out_dir, base + '.' + tgt)
    with open(out, 'wb') as fh:
        fh.write(res)
    return out


def _expandir(rutas):
    for p in rutas:
        if os.path.isdir(p):
            for f in sorted(os.listdir(p)):
                yield os.path.join(p, f)
        else:
            yield p


def cmd_texdds(rutas, destino=None, target='auto'):
    """Convierte texturas .tex / .dds / .png (segun 'target': auto, tex, dds o png).
    Acepta archivos y carpetas."""
    lista = [p for p in _expandir(rutas)
             if os.path.splitext(p)[1].lower() in TEX_EXTS and os.path.isfile(p)]
    if not lista:
        print(tr("be_notex"))
        return
    pr = Progress(sum(os.path.getsize(p) for p in lista), len(lista))
    ok, errores, omitidos = [], [], 0
    for p in lista:
        try:
            o = convertir_textura(p, destino, target)
            if o:
                ok.append(o)
            else:
                omitidos += 1
        except Exception as e:
            errores.append('%s: %s' % (os.path.basename(p), e))
        pr.add(os.path.getsize(p), os.path.basename(p))
        pr.file_done()
    pr.finish()
    print(tr("be_converted", len(ok)))
    if omitidos:
        print(tr("be_skipped", omitidos))
    if ok:
        print(tr("be_folder", os.path.dirname(ok[0])))
    if errores:
        print("\n" + tr("be_errors") + "\n" + "\n".join(errores))


# ---------------------------------------------------------------- menu
def _run_safe(fn, *args):
    try:
        fn(*args)
    except SystemExit as e:
        if e.code not in (None, 0):
            print("ERROR:", e.code)
    except Exception as e:  # noqa
        print("ERROR: %s: %s" % (type(e).__name__, e))


def console_menu():
    load_lang()
    while True:
        print("\n" + tr("c_menu_title"))
        for k in ("c_m1", "c_m2", "c_m3", "c_m4", "c_m5", "c_m0"):
            print(tr(k))
        op = input(tr("c_opt")).strip()
        if op == "1":
            _run_safe(cmd_list, input(tr("c_vpk_path")).strip().strip('"'))
        elif op == "2":
            v = input(tr("c_vpk_path")).strip().strip('"')
            d = input(tr("c_outdir")).strip().strip('"')
            _run_safe(cmd_unpack, v, d)
        elif op == "3":
            d = input(tr("c_srcdir")).strip().strip('"')
            v = input(tr("c_vpk_new")).strip().strip('"')
            if os.path.exists(v) and input(tr("c_overwrite")).lower() not in ("s", "y", "sim", "si", "yes"):
                continue
            _run_safe(cmd_pack, d, v)
        elif op == "4":
            r = input(tr("c_texfiles")).strip()
            rutas = [x.strip().strip('"') for x in r.split(";") if x.strip()]
            d = input(tr("c_texdest")).strip().strip('"')
            t = input(tr("c_target")).strip().lower()
            _run_safe(cmd_texdds, rutas, d or None, t if t in ("tex", "dds", "png") else "auto")
        elif op == "5":
            c = input(tr("c_lang_ask")).strip().lower()
            if c in [x for x, _ in LANGS]:
                _LANG["v"] = c
                save_lang()
        elif op == "0":
            return


def replace_in_vpk(vpk, rec, srcfile):
    """Reemplaza el contenido de un archivo DENTRO del VPK sin mover nada mas
    (como el 'Reemplazar' del UnpaKer original):
      igual tamano -> se reemplaza
      mayor        -> se escribe solo hasta el tamano original
      menor        -> se escribe y el resto se rellena con ceros (00)
    Devuelve (bytes_escritos, tamano_original, tamano_nuevo)."""
    with open(srcfile, "rb") as fh:
        data = fh.read()
    size = rec["size"]
    chunk = data[:size] + b"\0" * max(0, size - len(data))
    with open(vpk, "r+b") as f:
        f.seek(rec["off"])
        f.write(chunk)
    return min(len(data), size), size, len(data)


def open_url(url):
    """Abre una direccion en el navegador (funciona tambien dentro del .exe)."""
    try:
        if webbrowser.open(url):
            return True
    except Exception:  # noqa
        pass
    try:                       # respaldo en Windows
        os.startfile(url)      # noqa
        return True
    except Exception:  # noqa
        return False


def _find_ico():
    """Busca un .ico: en la carpeta 'icon' (junto al .exe o empaquetada dentro de el), o suelto
    junto al programa / al script."""
    bases = [getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(sys.argv[0] or ".")),
             os.path.dirname(os.path.abspath(__file__)), os.getcwd()]
    seen = set()
    for b0 in bases:
        if not b0:
            continue
        for b in (os.path.join(b0, "icon"), b0):
            if b in seen or not os.path.isdir(b):
                continue
            seen.add(b)
            icos = sorted(f for f in os.listdir(b) if f.lower().endswith(".ico"))
            pref = [f for f in icos if os.path.splitext(f)[0].lower() in
                    ("icon", "icono", "app", "vpk_tool", "unpaker", "main")]
            for f in pref + icos:
                return os.path.join(b, f)
    return None


def _png_rgba(w, h, rows):
    """rows: lista de filas (de arriba a abajo) de bytes RGBA."""
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def _dib_to_png(blob):
    """Imagen de un .ico guardada como DIB (BMP sin cabecera de archivo) -> PNG RGBA."""
    hs, w, h2, _pl, bpp, comp = struct.unpack("<IiiHHI", blob[:20])
    if comp != 0 or bpp not in (1, 4, 8, 24, 32):
        raise ValueError("DIB no soportado")
    h = h2 // 2
    ncol = struct.unpack("<I", blob[32:36])[0] or ((1 << bpp) if bpp <= 8 else 0)
    pal = []
    pos = hs
    if bpp <= 8:
        for i in range(ncol):
            b, g, r, _ = blob[pos + i * 4:pos + i * 4 + 4]
            pal.append((r, g, b))
        pos += ncol * 4
    stride = ((w * bpp + 31) // 32) * 4
    xor = blob[pos:pos + stride * h]
    pos += stride * h
    mstride = ((w + 31) // 32) * 4
    mask = blob[pos:pos + mstride * h]
    rows = []
    has_alpha = False
    for y in range(h):                       # filas guardadas de abajo hacia arriba
        row = xor[y * stride:(y + 1) * stride]
        out = bytearray()
        for x in range(w):
            if bpp == 32:
                b, g, r, a = row[x * 4:x * 4 + 4]
                has_alpha = has_alpha or a != 0
            elif bpp == 24:
                b, g, r = row[x * 3:x * 3 + 3]
                a = 255
            elif bpp == 8:
                r, g, b = pal[row[x]]
                a = 255
            elif bpp == 4:
                v = row[x // 2]
                r, g, b = pal[(v >> 4) if x % 2 == 0 else (v & 15)]
                a = 255
            else:
                r, g, b = pal[(row[x // 8] >> (7 - x % 8)) & 1]
                a = 255
            if a == 255 and mask and (mask[y * mstride + x // 8] >> (7 - x % 8)) & 1 and bpp != 32:
                a = 0
            out += bytes((r, g, b, a))
        rows.append(bytes(out))
    rows.reverse()
    if bpp == 32 and not has_alpha:          # 32 bits sin canal alfa: usar la mascara
        for y in range(h):
            r = bytearray(rows[y])
            for x in range(w):
                m = mask and (mask[(h - 1 - y) * mstride + x // 8] >> (7 - x % 8)) & 1
                r[x * 4 + 3] = 0 if m else 255
            rows[y] = bytes(r)
    return _png_rgba(w, h, rows)


def _ico_pngs(path, sizes=(16, 24, 32, 48, 64, 128, 256)):
    """Lee un .ico por su cuenta y devuelve [(ancho, bytes_png)] (no depende de Tk)."""
    with open(path, "rb") as fh:
        d = fh.read()
    _r, typ, n = struct.unpack("<HHH", d[:6])
    if typ != 1:
        raise ValueError("no es un .ico")
    out = {}
    for i in range(n):
        w, h, _c, _r2, _pl, _bpp, size, off = struct.unpack("<BBBBHHII", d[6 + i * 16:22 + i * 16])
        w = w or 256
        blob = d[off:off + size]
        try:
            png = blob if blob[:8] == b"\x89PNG\r\n\x1a\n" else _dib_to_png(blob)
        except Exception:  # noqa
            continue
        if w in sizes and (w not in out or len(png) > len(out[w])):
            out[w] = png
    return sorted(out.items())


def _win_app_id():
    """Windows: identidad propia para la barra de tareas (si no, se agrupa como 'python')."""
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Lahrenheit.UnpaKerToL.1")


def _icon_from_exe(root):
    """Windows: toma el icono incrustado en el propio .exe y se lo pone a la ventana y a la barra de tareas."""
    import ctypes
    from ctypes import wintypes
    root.update_idletasks()
    large, small = wintypes.HICON(), wintypes.HICON()
    shell32, user32 = ctypes.windll.shell32, ctypes.windll.user32
    shell32.ExtractIconExW.argtypes = [wintypes.LPCWSTR, ctypes.c_int,
                                       ctypes.POINTER(wintypes.HICON),
                                       ctypes.POINTER(wintypes.HICON), wintypes.UINT]
    if shell32.ExtractIconExW(sys.executable, 0, ctypes.byref(large), ctypes.byref(small), 1) < 1:
        return False
    user32.GetParent.restype = wintypes.HWND
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
    if large.value:
        user32.SendMessageW(hwnd, 0x80, 1, large.value)   # WM_SETICON, ICON_BIG
    if small.value:
        user32.SendMessageW(hwnd, 0x80, 0, small.value)   # WM_SETICON, ICON_SMALL
    return bool(large.value or small.value)


def set_app_icon(root):
    """Pone el icono de la aplicacion (ventana, barra de tareas, Alt+Tab) en lugar de la pluma
    de Tk. Orden: 1) el .ico leido por el propio programa y aplicado como imagen de ventana,
    2) iconbitmap de Tk, 3) el icono incrustado en el .exe. Sin fallar si nada funciona."""
    import tkinter as tk
    if os.name == "nt":
        try:
            _win_app_id()
        except Exception:  # noqa
            pass
    ok = False
    ico = _find_ico()
    if ico:
        try:
            imgs = [tk.PhotoImage(data=base64.b64encode(png).decode("ascii"))
                    for _w, png in _ico_pngs(ico)]
            if imgs:
                root.iconphoto(True, *imgs)
                root._icon_refs = imgs        # evita que Python libere las imagenes
                ok = True
        except Exception:  # noqa
            pass
        if not ok and os.name == "nt":
            try:
                root.iconbitmap(default=ico)
                ok = True
            except Exception:  # noqa
                pass
    if os.name == "nt" and getattr(sys, "frozen", False):
        def from_exe(*_):
            try:
                _icon_from_exe(root)
            except Exception:  # noqa
                pass
        if not ok:
            from_exe()
            try:   # Tk puede reponer su icono al mostrar la ventana: se reaplica
                root.after(200, from_exe)
            except Exception:  # noqa
                pass
        ok = True
    return ok


def rec_display(r):
    """Ruta tal como la muestra el UnpaKer (dir + nombre, con \\)."""
    return (r["dir"] + r["name"]).decode("cp1252", errors="replace")


def gui():
    import threading
    import contextlib
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    load_lang()   # idioma elegido la ultima vez

    root = tk.Tk()
    root.title("%s %s" % (APP_NAME, APP_VERSION))
    try:   # ventana ancha (arbol + lista + visor) sin pasarse de la pantalla
        root.geometry("%dx%d" % (min(1560, root.winfo_screenwidth() - 40),
                                 min(740, root.winfo_screenheight() - 80)))
    except Exception:  # noqa
        root.geometry("1560x720")
    root.minsize(1060, 560)
    set_app_icon(root)

    # panel del visor (derecha) y panel principal (izquierda)
    right = tk.Frame(root, width=470)
    right.pack(side="right", fill="y", padx=(0, 8), pady=8)
    right.pack_propagate(False)
    NAV_W = 270
    nav = tk.Frame(root, width=NAV_W)
    nav.pack(side="left", fill="y", padx=(8, 0), pady=8)
    nav.pack_propagate(False)
    left = tk.Frame(root)
    left.pack(side="left", fill="both", expand=True)

    # --- arbol de carpetas y archivos del VPK (izquierda)
    labels = []   # (widget, opcion, clave): se retraducen al cambiar de idioma

    def reg(w, key, opt="text"):
        w.config(**{opt: tr(key)})
        labels.append((w, opt, key))
        return w

    reg(tk.Label(nav, font=("MS Sans Serif", 10, "bold"), anchor="w"), "nav_title").pack(fill="x")
    navbox = tk.Frame(nav)
    navbox.pack(fill="both", expand=True, pady=(4, 0))
    ntree = ttk.Treeview(navbox, show="tree", selectmode="extended")
    ntree.column("#0", width=700, stretch=False)
    nxs = ttk.Scrollbar(navbox, orient="horizontal", command=ntree.xview)
    nys = ttk.Scrollbar(navbox, orient="vertical", command=ntree.yview)
    ntree.configure(xscrollcommand=nxs.set, yscrollcommand=nys.set)
    nxs.pack(side="bottom", fill="x")
    nys.pack(side="right", fill="y")
    ntree.pack(side="left", fill="both", expand=True)

    def _mk_icon(rects):
        im = tk.PhotoImage(width=16, height=16)
        for color, box_ in rects:
            im.put(color, to=box_)
        return im
    icons = {
        "dir": _mk_icon([("#b8860b", (1, 3, 7, 5)), ("#b8860b", (1, 5, 15, 14)),
                         ("#f4cf57", (2, 5, 14, 13)), ("#fbe28a", (2, 5, 14, 7))]),
        "file": _mk_icon([("#6b6b6b", (3, 1, 13, 15)), ("#ffffff", (4, 2, 12, 14)),
                          ("#9aa5b1", (5, 4, 11, 5)), ("#9aa5b1", (5, 7, 11, 8)),
                          ("#9aa5b1", (5, 10, 11, 11))]),
    }

    FONT = ("Courier New", 10, "bold")
    state = {"vpk": None, "recs": [], "rows": {}, "busy": False}
    buttons = []

    def box(parent, text, width, lw=0):
        """Etiqueta con borde + cuadro de valor, como los contadores del UnpaKer."""
        reg(tk.Label(parent, font=("Courier New", 11, "bold"), relief="raised",
                     bd=2, bg="#f0d9b5" if text == "box_extr" else "#f0f0f0",
                     padx=10, width=lw), text).pack(side="left", padx=(6, 2))
        v = tk.Label(parent, text="", font=FONT, relief="sunken", bd=2, bg="white",
                     width=width, anchor="w")
        v.pack(side="left", padx=(0, 6))
        return v

    def mkbtn(parent, key, cmd, w=9):
        b = tk.Button(parent, width=w, command=cmd, font=("MS Sans Serif", 9, "bold"))
        reg(b, key)
        buttons.append(b)
        return b

    # --- fila 1: Leer + contadores
    row1 = tk.Frame(left)
    row1.pack(fill="x", padx=6, pady=(8, 2))
    btn_leer = mkbtn(row1, "btn_leer", lambda: do_leer(), 14)
    btn_leer.pack(side="left")
    v_archivos = box(row1, "box_files", 6, 10)
    v_dirs = box(row1, "box_dirs", 5, 5)
    v_total = box(row1, "box_total", 6)
    v_extr = box(row1, "box_extr", 6, 10)
    v_extr.config(text="0")

    # --- fila 2: Desempaquetar, A\u00f1adir, Reemplazar (+ Empaquetar y TEX/DDS a la derecha)
    row2 = tk.Frame(left)
    row2.pack(fill="x", padx=6, pady=2)
    btn_extraer = mkbtn(row2, "btn_unpack", lambda: do_extraer(), 14)
    btn_extraer.pack(side="left")
    mkbtn(row2, "btn_add", lambda: do_anadir(), 10).pack(side="left", padx=4)
    btn_rep = mkbtn(row2, "btn_replace", lambda: do_reemplazar(), 12)
    btn_rep.pack(side="left")
    mkbtn(row2, "btn_texdds", lambda: do_texdds(), 13).pack(side="right", padx=2)
    mkbtn(row2, "btn_pack", lambda: do_pack(), 11).pack(side="right", padx=2)
    # version + enlace: en esta misma fila, entre Reemplazar y Empaquetar
    verbox = tk.Frame(row2)
    verbox.pack(side="left", expand=True, padx=8)
    tk.Label(verbox, text="", font=("MS Sans Serif", 8)).pack(side="left")   # sin enlace
    link = tk.Label(verbox, text=REPO_URL, fg="#0645ad", cursor="hand2",             # solo la URL es enlace
                    font=("MS Sans Serif", 8, "underline"))
    link.pack(side="left")
    link.bind("<Button-1>", lambda e: open_url(REPO_URL) or messagebox.showinfo(
        tr("link_title"), tr("link_fail") + "\n\n" + REPO_URL))

    # --- barra de progreso
    bar_frame = tk.Frame(left)
    bar_frame.pack(fill="x", padx=8, pady=(4, 2))
    bar = ttk.Progressbar(bar_frame, maximum=100, mode="determinate")
    bar.pack(fill="x")
    status = tk.Label(bar_frame, text=tr("status_init"), anchor="w")
    status.pack(fill="x")

    # --- lista
    mid = tk.Frame(left)   # se empaqueta al final: la lista se queda con el espacio sobrante
    cols = ("archivo", "sizeb", "size", "offset")
    tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended", height=6)
    for c, t, w, anc in (("archivo", "Archivo", 330, "w"), ("sizeb", "Size b.", 80, "w"),
                         ("size", "Size", 80, "w"), ("offset", "Offset", 80, "w")):
        tree.heading(c, text=tr("col_file") if c == "archivo" else t, anchor="w")
        tree.column(c, width=w, anchor=anc, stretch=(c == "archivo"))
    ysb = ttk.Scrollbar(mid, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=ysb.set)
    ysb.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)

    # --- Extraer / Eliminar y buscador
    rowx = tk.Frame(left)
    mkbtn(rowx, "btn_extract_sel", lambda: do_extraer_sel(), 29).pack(side="left")
    mkbtn(rowx, "btn_delete", lambda: do_eliminar(), 29).pack(side="left", padx=4)
    # botones para mostrar / ocultar el arbol y el visor (los dos activados por defecto)
    nav_on = tk.BooleanVar(value=True)
    view_on = tk.BooleanVar(value=True)
    for var_, key_, cmd_ in ((nav_on, "tg_nav", lambda: toggle_nav()),
                             (view_on, "tg_view", lambda: toggle_view())):
        reg(tk.Checkbutton(rowx, variable=var_, command=cmd_, indicatoron=False, padx=8,
                           selectcolor="#bfe0ff", font=("MS Sans Serif", 8, "bold")),
            key_).pack(side="left", padx=(0, 4))
    # selector de idioma, a la derecha de los botones anteriores
    reg(tk.Label(rowx, font=("MS Sans Serif", 9, "bold")), "lang_lbl").pack(side="left", padx=(8, 2))
    lang_cb = ttk.Combobox(rowx, state="readonly", width=10, values=[n for _, n in LANGS])
    lang_cb.current([c for c, _ in LANGS].index(_LANG["v"]))
    lang_cb.pack(side="left")
    rowb = tk.Frame(left)
    reg(tk.Label(rowb, font=("MS Sans Serif", 9, "bold")), "search").pack(side="left")
    search_var = tk.StringVar()
    tk.Entry(rowb, textvariable=search_var, font=("Courier New", 10)).pack(
        side="left", fill="x", expand=True, padx=(6, 0))

    # --- leyenda amarilla
    leg = tk.Frame(left, bg="#ffffc0", bd=2, relief="groove")
    reg(tk.Label(leg, bg="#ffffc0", justify="left", anchor="w", font=("Courier New", 9)),
        "legend").pack(fill="x", padx=4, pady=4)
    # Las filas de abajo se empaquetan primero (de abajo hacia arriba) y la lista al final:
    # con cualquier tamano de ventana el orden de los botones es siempre el mismo.
    leg.pack(side="bottom", fill="x", padx=6, pady=(4, 2))
    rowb.pack(side="bottom", fill="x", padx=6, pady=(6, 0))
    rowx.pack(side="bottom", fill="x", padx=6, pady=(4, 0))
    mid.pack(side="top", fill="both", expand=True, padx=6, pady=2)

    def update_min():
        """Ancho minimo = panel principal + los paneles que esten visibles."""
        try:
            root.update_idletasks()
            need = left.winfo_reqwidth() + 40
            if nav_on.get():
                need += NAV_W + 8
            if view_on.get():
                need += 470 + 8
            root.minsize(min(max(700, need), root.winfo_screenwidth() - 20), 560)
        except Exception:  # noqa
            pass
    update_min()

    def toggle_nav():
        if nav_on.get():
            nav.pack(side="left", fill="y", padx=(8, 0), pady=8, before=left)
            mirror_to_nav()
        else:
            nav.pack_forget()
        update_min()

    def toggle_view():
        if view_on.get():
            right.pack(side="right", fill="y", padx=(0, 8), pady=8, before=left)
            on_select()
        else:
            right.pack_forget()
        update_min()

    def apply_lang(*_):
        _LANG["v"] = LANGS[lang_cb.current()][0]
        for w, opt, key in labels:
            w.config(**{opt: tr(key)})
        tree.heading("archivo", text=tr("col_file"))
        if vs.get("hint"):
            img_lbl.config(text=tr("viewer_hint"))
        if not state["vpk"] and not state["busy"]:
            say(tr("status_init"))
        save_lang()
        update_min()
    lang_cb.bind("<<ComboboxSelected>>", apply_lang)

    # ------------------------------------------------------------ logica
    def set_buttons(st):
        for b in buttons:
            b.config(state=st)

    def say(txt):
        status.config(text=txt)

    def gui_progress(done, total, fdone, ftotal, name):
        pct = 100.0 if total == 0 else done * 100.0 / total

        def _u():
            bar["value"] = pct
            status.config(text=tr("progress", pct, fdone, ftotal, name))
            if state.get("count_extr"):
                v_extr.config(text=str(fdone))
        root.after(0, _u)

    globals()["progress_cb"] = gui_progress

    def run(fn, *args, count_extr=False, on_done=None):
        if state["busy"]:
            return
        state["busy"] = True
        state["count_extr"] = count_extr
        bar["value"] = 0
        set_buttons("disabled")
        buf = []

        class W:
            def write(self, t):
                buf.append(t)
                return len(t)

            def flush(self):
                pass

        def work():
            w = W()
            with contextlib.redirect_stdout(w), contextlib.redirect_stderr(w):
                _run_safe(fn, *args)
            text = "".join(buf).strip()

            def fin():
                state["busy"] = False
                set_buttons("normal")
                if on_done:
                    on_done(text)
            root.after(0, fin)
        threading.Thread(target=work, daemon=True).start()

    def populate():
        """Llena la lista aplicando el filtro de 'Buscar:' (sin distinguir mayusculas)."""
        q = search_var.get().strip().lower()
        tree.delete(*tree.get_children())
        n = 0
        for iid, vals in state.get("all", []):
            if q and q not in vals[0].lower():
                continue
            tree.insert("", "end", iid=iid, values=vals)
            n += 1
        return n

    def on_search(*_):
        if not state.get("all"):
            return
        n = populate()
        q = search_var.get().strip()
        say(tr("matches", n, len(state["all"])) if q else tr("showing_all", len(state["all"])))
    search_var.trace_add("write", on_search)

    def build_nav(recs):
        """Arma el arbol de carpetas: carpetas primero y luego archivos (orden alfabetico)."""
        ntree.delete(*ntree.get_children())
        pmap = {}
        for i, r in enumerate(recs):
            if r["type"] == 1:
                pmap[r["dir"] + r["name"] + b"\\"] = str(i)
        kids = {}
        for i, r in enumerate(recs):
            par = pmap.get(r["dir"], "") if r["dir"] else ""
            if par == str(i):
                par = ""
            kids.setdefault(par, []).append(i)
        stack = [""]
        while stack:
            par = stack.pop()
            items = sorted(kids.get(par, []), key=lambda i: (recs[i]["type"] != 1,
                                                              recs[i]["name"].upper()))
            for i in items:
                r = recs[i]
                ntree.insert(par, "end", iid=str(i), open=False,
                             text=r["name"].decode("cp1252", errors="replace"),
                             image=icons["dir" if r["type"] == 1 else "file"])
                if r["type"] == 1:
                    stack.append(str(i))

    def nav_select(*_):
        """Elegir algo en el arbol = elegirlo tambien en la lista (los botones actuan sobre la lista)."""
        sel = list(ntree.selection())
        if not sel or not state.get("all"):
            return
        present = set(tree.get_children())
        if any(i not in present for i in sel) and search_var.get():
            search_var.set("")   # el filtro de 'Buscar:' ocultaba algo del arbol: se quita
            present = set(tree.get_children())
        ids = [i for i in sel if i in present]
        if set(tree.selection()) != set(ids):
            tree.selection_set(ids)
        if ids:
            tree.see(ids[0])

    def mirror_to_nav():
        """Elegir algo en la lista = marcarlo en el arbol (abriendo sus carpetas)."""
        if not nav_on.get():
            return
        ids = [i for i in tree.selection() if ntree.exists(i)]
        if set(ntree.selection()) == set(ids):
            return
        for i in ids:
            p = ntree.parent(i)
            while p:
                ntree.item(p, open=True)
                p = ntree.parent(p)
        ntree.selection_set(ids)
        if ids:
            ntree.see(ids[0])
    ntree.bind("<<TreeviewSelect>>", nav_select)

    def cargar(path):
        try:
            with open(path, "rb") as f:
                t = read_toc(f)
        except SystemExit as e:
            messagebox.showerror(tr("btn_leer"), str(e))
            return
        except Exception as e:  # noqa
            messagebox.showerror(tr("btn_leer"), "%s: %s" % (type(e).__name__, e))
            return
        state["vpk"], state["recs"], state["rows"], state["all"] = path, t["recs"], {}, []
        nf = nd = 0
        for i, r in enumerate(t["recs"]):
            if r["type"] == 2:
                nf += 1
            else:
                nd += 1
            iid = str(i)
            state["all"].append((iid, (rec_display(r), r["size"], "%08X" % r["size"],
                                       "%08X" % r["off"])))
            state["rows"][iid] = r
        populate()
        build_nav(t["recs"])
        v_archivos.config(text=str(nf))
        v_dirs.config(text=str(nd))
        v_total.config(text=str(len(t["recs"])))
        v_extr.config(text="0")
        bar["value"] = 0
        root.title("%s %s - %s" % (APP_NAME, APP_VERSION, os.path.basename(path)))
        say(tr("loaded", path))

    def do_leer():
        v = filedialog.askopenfilename(title=tr("pick_vpk"),
                                       filetypes=[("VPK", "*.vpk"), (tr("ft_all"), "*.*")])
        if v:
            cargar(v)

    def need_vpk():
        if not state["vpk"]:
            do_leer()
        return state["vpk"]

    def do_extraer():
        v = need_vpk()
        if not v:
            return
        d = filedialog.askdirectory(title=tr("unpack_dir"), mustexist=False,
                                    initialdir=os.path.dirname(os.path.abspath(v)))
        if not d:
            return
        v_extr.config(text="0")

        def done(text):
            say(text.splitlines()[-1] if text else "")
            if "ERROR" in text:
                messagebox.showwarning(tr("btn_unpack"), text)
            else:
                messagebox.showinfo(tr("btn_unpack"), tr("unpack_done") + text)
        run(cmd_unpack, v, d, count_extr=True, on_done=done)

    def do_extraer_sel():
        if not state["vpk"]:
            messagebox.showinfo(tr("btn_extract_sel"), tr("need_vpk"))
            return
        sel = tree.selection()
        if not sel:
            messagebox.showinfo(tr("btn_extract_sel"), tr("sel_item"))
            return
        chosen = [state["rows"][i] for i in sel]
        r = chosen[0]
        d = filedialog.askdirectory(title=tr("extract_dir", (
            rec_display(r) if len(chosen) == 1 else tr("n_items", len(chosen)))),
                                    mustexist=False,
                                    initialdir=os.path.dirname(os.path.abspath(state["vpk"])))
        if not d:
            return
        items = select_many(state["recs"], chosen)
        v_extr.config(text="0")

        def done(text):
            say(text.splitlines()[-1] if text else "")
            if "ERROR" in text:
                messagebox.showwarning(tr("btn_extract_sel"), text)
            else:
                messagebox.showinfo(tr("btn_extract_sel"), tr("extract_done") + text)
        run(cmd_extract_items, state["vpk"], items, d, count_extr=True, on_done=done)

    def do_pack():
        d = filedialog.askdirectory(title=tr("pack_dir"), mustexist=True)
        if not d:
            return
        o = filedialog.asksaveasfilename(title=tr("save_vpk"), defaultextension=".vpk",
                                         initialfile="demo.vpk",
                                         filetypes=[("VPK", "*.vpk"), (tr("ft_all"), "*.*")])
        if not o:
            return

        def done(text):
            say(text.splitlines()[-1] if text else "")
            if "ERROR" in text:
                messagebox.showwarning(tr("btn_pack"), text)
            else:
                messagebox.showinfo(tr("btn_pack"), text)
                cargar(o)
        run(cmd_pack, d, o, on_done=done)

    def ask_target():
        """Pregunta a que formato convertir. Devuelve auto / tex / dds / png (None = cancelado)."""
        win = tk.Toplevel(root)
        win.title(tr("cv_title"))
        try:
            win.resizable(False, False)
            win.transient(root)
        except Exception:  # noqa
            pass
        var = tk.StringVar(value="auto")
        res = {"v": None}
        tk.Label(win, text=tr("cv_ask"), font=("MS Sans Serif", 9, "bold"), anchor="w").pack(
            fill="x", padx=14, pady=(12, 4))
        for val, key in (("auto", "cv_auto"), ("tex", "cv_tex"), ("dds", "cv_dds"), ("png", "cv_png")):
            tk.Radiobutton(win, text=tr(key), variable=var, value=val, anchor="w",
                           font=("MS Sans Serif", 9)).pack(fill="x", padx=22)

        def ok():
            res["v"] = var.get()
            win.destroy()
        bf = tk.Frame(win)
        bf.pack(pady=12)
        tk.Button(bf, text=tr("cv_ok"), width=10, command=ok).pack(side="left", padx=4)
        tk.Button(bf, text=tr("cv_cancel"), width=10, command=win.destroy).pack(side="left", padx=4)
        win.protocol("WM_DELETE_WINDOW", win.destroy)
        try:
            win.grab_set()
            win.focus_set()
        except Exception:  # noqa
            pass
        root.wait_window(win)
        return res["v"]

    def do_texdds():
        rutas = filedialog.askopenfilenames(
            title=tr("tex_pick"),
            filetypes=[(tr("ft_tex"), "*.tex *.dds *.png"), ("TeX2", "*.tex"), ("DDS", "*.dds"),
                       ("PNG", "*.png"), (tr("ft_all"), "*.*")])
        if not rutas:
            return
        target = ask_target()
        if not target:
            return
        primera = os.path.dirname(os.path.abspath(rutas[0]))
        d = filedialog.askdirectory(
            title=tr("tex_dest"),
            initialdir=primera, mustexist=False) or None

        def done(text):
            say(text.splitlines()[0] if text else "")
            if tr("be_errors") in text or "ERROR" in text:
                messagebox.showwarning(tr("btn_texdds"), text)
            else:
                messagebox.showinfo(tr("btn_texdds"), text)
        run(cmd_texdds, list(rutas), d, target, on_done=done)

    def do_reemplazar():
        if not state["vpk"]:
            messagebox.showinfo(tr("btn_replace"), tr("need_vpk"))
            return
        sel = tree.selection()
        if not sel:
            messagebox.showinfo(tr("btn_replace"), tr("rep_sel"))
            return
        if len(sel) != 1:
            messagebox.showinfo(tr("btn_replace"), tr("rep_one"))
            return
        r = state["rows"][sel[0]]
        if r["type"] != 2:
            messagebox.showinfo(tr("btn_replace"), tr("rep_isdir"))
            return
        f = filedialog.askopenfilename(title=tr("rep_pick", rec_display(r)))
        if not f:
            return
        if not messagebox.askyesno(
                tr("btn_replace"),
                tr("rep_confirm", os.path.basename(state["vpk"]), rec_display(r), f)):
            return
        def done(text):
            say(tr("rep_status", os.path.basename(rec_display(r))))
            if "ERROR" in text:
                messagebox.showerror(tr("btn_replace"), text)
            else:
                messagebox.showinfo(tr("btn_replace"), text)
        run(cmd_replace, state["vpk"], r, f, on_done=done)

    def target_dir():
        sel = tree.selection()
        if not sel:
            return None
        r = state["rows"][sel[0]]
        return (r["dir"] + r["name"] + b"\\") if r["type"] == 1 else r["dir"]

    def after_edit(titulo):
        def done(text):
            say(text.splitlines()[-1] if text else "")
            if "ERROR" in text:
                messagebox.showwarning(titulo, text)
            else:
                messagebox.showinfo(titulo, text)
            cargar(state["vpk"])
        return done

    def do_anadir():
        if not state["vpk"]:
            messagebox.showinfo(tr("btn_add"), tr("need_vpk"))
            return
        target = target_dir()
        if target is None:
            messagebox.showinfo(tr("btn_add"), tr("add_need_dir"))
            return
        dest = target.decode("cp1252", errors="replace") or tr("root_name")
        q = messagebox.askyesnocancel(tr("btn_add"), tr("add_ask", dest))
        if q is None:
            return
        try:
            if q:
                files = filedialog.askopenfilenames(title=tr("add_files", dest))
                if not files:
                    return
                adds, conf = plan_add(state["recs"], target, files=list(files))
            else:
                folder = filedialog.askdirectory(title=tr("add_folder", dest), mustexist=True)
                if not folder:
                    return
                adds, conf = plan_add(state["recs"], target, folder=folder)
        except SystemExit as e:
            messagebox.showerror(tr("btn_add"), str(e))
            return
        if conf:
            lista = "\n".join("  " + (c["dir"] + c["name"]).decode("cp1252", errors="replace")
                              for c in conf[:10]) + ("\n  ..." if len(conf) > 10 else "")
            a = messagebox.askyesnocancel(tr("btn_replace"), tr("add_conflict", len(conf), lista))
            if a is None:
                return
            if not a:
                skip = {id(c) for c in conf}
                adds = [x for x in adds if id(x) not in skip]
        if not any(x["kind"] == "f" for x in adds):
            messagebox.showinfo(tr("btn_add"), tr("add_none"))
            return
        run(modify_vpk, state["vpk"], [], adds, on_done=after_edit(tr("btn_add")))

    def do_eliminar():
        if not state["vpk"]:
            messagebox.showinfo(tr("btn_delete"), tr("need_vpk"))
            return
        sel = tree.selection()
        if not sel:
            messagebox.showinfo(tr("btn_delete"), tr("del_sel"))
            return
        chosen = [state["rows"][i] for i in sel]
        items = select_many(state["recs"], chosen)
        nf = sum(1 for k, _, _ in items if k == "f")
        nd = sum(1 for k, _, _ in items if k == "d")
        lista = "\n".join("  " + rec_display(r) for r in chosen[:8]) + (
            "\n  ..." if len(chosen) > 8 else "")
        if not messagebox.askyesno(tr("btn_delete"), tr("del_confirm", lista, nf, nd)):
            return
        keys = {(x["dir"], x["name"], x["type"]) for _, x, _ in items}
        run(modify_vpk, state["vpk"], keys, [], on_done=after_edit(tr("btn_delete")))

    # ------------------------------------------------------------ visor de texturas
    reg(tk.Label(right, font=("MS Sans Serif", 10, "bold"), anchor="w"), "tg_view").pack(fill="x")
    viewer = tk.Frame(right, width=450, height=450, bg="#2b2b2b")
    viewer.pack(pady=(4, 4))
    viewer.pack_propagate(False)
    img_lbl = tk.Label(viewer, bg="#2b2b2b", fg="white", wraplength=420,
                       text=tr("viewer_hint"))
    img_lbl.pack(expand=True)
    info_lbl = tk.Label(right, text="", anchor="w", justify="left", wraplength=450)
    info_lbl.pack(fill="x")
    ign_var = tk.BooleanVar(value=False)
    vs = {"token": 0, "img": None, "rec": None, "hint": True}

    def show_tex(r):
        vs["token"] += 1
        tok = vs["token"]
        vs["rec"] = r
        vpk, ign = state["vpk"], ign_var.get()
        vs["hint"] = False
        img_lbl.config(image="", text=tr("loading"))

        def work():
            try:
                png, info = tex_preview(read_tex_bytes(vpk, r), 440, ign)
                res = (png, info, None)
            except Exception as e:  # noqa
                res = (None, None, str(e) or type(e).__name__)

            def apply():
                if tok != vs["token"]:
                    return
                name = os.path.basename(rec_display(r).replace("\\", "/"))
                if res[2]:
                    vs["img"] = None
                    img_lbl.config(image="", text=tr("cant_show") + res[2])
                    info_lbl.config(text=name)
                else:
                    im = tk.PhotoImage(data=base64.b64encode(res[0]).decode("ascii"))
                    vs["img"] = im
                    img_lbl.config(image=im, text="")
                    info_lbl.config(text="%s    %s" % (name, res[1]))
            root.after(0, apply)
        threading.Thread(target=work, daemon=True).start()

    def on_select(*_):
        mirror_to_nav()
        if not view_on.get():
            return
        sel = tree.selection()
        if not sel:
            return
        r = state["rows"].get(sel[0])
        if r is not None and r["type"] == 2 and r["name"].lower().endswith(b".tex"):
            show_tex(r)
        else:
            vs["token"] += 1
            vs["img"] = None
            vs["hint"] = True
            img_lbl.config(image="", text=tr("viewer_hint"))
            info_lbl.config(text="")
    tree.bind("<<TreeviewSelect>>", on_select)
    reg(tk.Checkbutton(right, variable=ign_var, anchor="w",
                       command=lambda: vs["rec"] is not None and on_select()),
        "ign_alpha").pack(fill="x")

    say(tr("status_init"))
    update_min()
    root.mainloop()


def main(argv):
    load_lang()
    if len(argv) == 1:
        try:
            import tkinter  # noqa: F401
        except ImportError:
            console_menu()
        else:
            gui()
        return 0
    if len(argv) >= 3 and argv[1] == "list":
        cmd_list(argv[2])
    elif len(argv) == 4 and argv[1] == "unpack":
        cmd_unpack(argv[2], argv[3])
    elif len(argv) == 4 and argv[1] == "pack":
        cmd_pack(argv[2], argv[3])
    elif argv[1] == "extract" and len(argv) == 5:
        with open(argv[2], "rb") as fh:
            recs = read_toc(fh)["recs"]
        want = argv[3].replace("/", "\\").strip("\\").lower()
        hit = [r for r in recs if rec_display(r).lower().strip("\\") == want
               or (r["type"] == 1 and rec_display(r).lower() == want)]
        if not hit:
            raise SystemExit(tr("c_notfound", argv[3]))
        cmd_extract_items(argv[2], select_items(recs, hit[0]), argv[4])
    elif argv[1] == "texdds" and len(argv) >= 3:
        args, destino, target = argv[2:], None, "auto"
        if "--salida" in args:
            i = args.index("--salida")
            destino = args[i + 1]
            del args[i:i + 2]
        if "--a" in args:
            i = args.index("--a")
            target = args[i + 1].lower().lstrip(".")
            del args[i:i + 2]
            if target not in ("auto", "tex", "dds", "png"):
                raise SystemExit("--a tex|dds|png|auto")
        cmd_texdds(args, destino, target)
    elif argv[1] == "menu":
        console_menu()
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
