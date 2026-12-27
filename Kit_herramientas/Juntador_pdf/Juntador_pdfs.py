import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime

try:
    from pypdf import PdfReader, PdfWriter
except ImportError:
    PdfReader, PdfWriter = None, None

if os.name == "nt":
    os.system("")

# Paleta de terminal. Respeta NO_COLOR y los informes redirigidos.
CYAN = "\033[38;2;66;204;186m"
VERDE = "\033[38;2;113;207;158m"
AMARILLO = "\033[38;2;240;186;101m"
ROJO = "\033[38;2;245;125;133m"
MAGENTA = "\033[38;2;140;169;221m"
AZUL = "\033[38;2;103;143;171m"
BLANCO = "\033[39m"
NEGRITA = "\033[1m"
RESET = "\033[0m"
if "NO_COLOR" in os.environ or not getattr(sys.stdout, "isatty", lambda: False)():
    CYAN = VERDE = AMARILLO = ROJO = MAGENTA = AZUL = BLANCO = NEGRITA = RESET = ""


def abrir_archivo_o_carpeta(ruta: Path):
    try:
        if os.name == "nt":
            os.startfile(str(ruta))
        elif sys.platform == "darwin":
            subprocess.run(["open", str(ruta)], check=False)
        else:
            subprocess.run(["xdg-open", str(ruta)], check=False)
    except Exception:
        pass


def obtener_pdfs(directorio: Path):
    if not directorio.is_dir():
        return []
    return sorted([f for f in directorio.iterdir() if f.is_file() and f.suffix.lower() == ".pdf"])


def parsear_rangos_paginas(texto: str, total_paginas: int):
    """Convierte una cadena como '1-3, 5, 7-9' en índices de página (base 0) ordenados según la entrada."""
    texto = texto.strip()
    if not texto:
        raise ValueError("No se ingresó ningún rango de páginas.")

    indices = []
    vistos = set()

    for parte in texto.split(","):
        parte = parte.strip()
        if not parte:
            continue

        if "-" in parte:
            extremos = parte.split("-")
            if len(extremos) != 2:
                raise ValueError(f"Rango inválido: '{parte}'.")
            inicio_str, fin_str = extremos[0].strip(), extremos[1].strip()
            if not inicio_str.isdigit() or not fin_str.isdigit():
                raise ValueError(f"Los valores del rango deben ser números positivos: '{parte}'.")
            inicio, fin = int(inicio_str), int(fin_str)
            if inicio < 1 or fin < 1 or inicio > total_paginas or fin > total_paginas:
                raise ValueError(f"Rango fuera de límites (1-{total_paginas}): '{parte}'.")
            paso = 1 if inicio <= fin else -1
            for pag in range(inicio, fin + paso, paso):
                idx = pag - 1
                if idx not in vistos:
                    vistos.add(idx)
                    indices.append(idx)
        else:
            if not parte.isdigit():
                raise ValueError(f"Número de página inválido: '{parte}'.")
            pag = int(parte)
            if pag < 1 or pag > total_paginas:
                raise ValueError(f"Página fuera de límites (1-{total_paginas}): {pag}.")
            idx = pag - 1
            if idx not in vistos:
                vistos.add(idx)
                indices.append(idx)

    if not indices:
        raise ValueError("No se seleccionaron páginas válidas.")
    return indices


def _seleccionar_archivo_pdf(archivos):
    print(f"\n{CYAN}PDFs disponibles:{RESET}")
    for idx, p in enumerate(archivos, start=1):
        tam_kb = round(p.stat().st_size / 1024, 1)
        print(f"  {VERDE}[{idx}]{RESET} {BLANCO}{p.name}{RESET} ({CYAN}{tam_kb} KB{RESET})")

    eleccion = input(f"\n{CYAN}Seleccione el número del PDF (Enter para cancelar): {RESET}").strip()
    if not eleccion:
        return None
    if not eleccion.isdigit() or not (1 <= int(eleccion) <= len(archivos)):
        print(f"\n{ROJO}[!] Selección no válida.{RESET}")
        return None
    return archivos[int(eleccion) - 1]


def fusionar_pdfs(directorio: Path, nombre_salida: str = "", archivos=None):
    if PdfWriter is None or PdfReader is None:
        print(f"\n{ROJO}❌ Error: La librería 'pypdf' no está instalada. Ejecute: pip install pypdf{RESET}")
        return None

    if archivos is None:
        archivos = obtener_pdfs(directorio)
    if not archivos:
        print(f"\n{AMARILLO}[!] No se encontraron archivos PDF en: {directorio}{RESET}")
        return None

    if not nombre_salida:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_salida = f"pdf_unificado_{timestamp}.pdf"
    elif not nombre_salida.lower().endswith(".pdf"):
        nombre_salida += ".pdf"

    ruta_salida = directorio / nombre_salida

    print(f"\n{CYAN}{NEGRITA}Iniciando fusión de {len(archivos)} documentos PDF:{RESET}")
    print(f"{AZUL}{'─' * 70}{RESET}")

    writer = PdfWriter()
    total_paginas = 0

    for idx, arc in enumerate(archivos, start=1):
        try:
            reader = PdfReader(str(arc))
            num_pags = len(reader.pages)
            for page in reader.pages:
                writer.add_page(page)
            total_paginas += num_pags
            print(f"  {VERDE}[{idx}/{len(archivos)}]{RESET} {BLANCO}{arc.name}{RESET} ({CYAN}{num_pags} pág(s){RESET})")
        except Exception as e:
            print(f"  {ROJO}[!] Error al leer '{arc.name}': {e}{RESET}")

    if total_paginas == 0:
        print(f"\n{ROJO}❌ No se pudo agregar ninguna página. Operación cancelada.{RESET}")
        return None

    try:
        with open(ruta_salida, "wb") as f_out:
            writer.write(f_out)

        tamano_mb = round(ruta_salida.stat().st_size / (1024 * 1024), 2)
        print(f"{AZUL}{'─' * 70}{RESET}")
        print(f"{VERDE}{NEGRITA}✓ [ÉXITO] Documentos fusionados correctamente:{RESET}")
        print(f"  {CYAN}📄 Archivo generado :{RESET} {BLANCO}{ruta_salida.name}{RESET}")
        print(f"  {CYAN}📁 Ruta completa    :{RESET} {ruta_salida}")
        print(f"  {AMARILLO}📊 Total de páginas :{RESET} {total_paginas} páginas")
        print(f"  {AMARILLO}📦 Tamaño final     :{RESET} {tamano_mb} MB")

        abrir = input(f"\n{BLANCO}¿Desea abrir el PDF unificado ahora mismo? (S/n): {RESET}").strip().lower()
        if abrir not in ("n", "no"):
            abrir_archivo_o_carpeta(ruta_salida)

        return ruta_salida
    except Exception as e:
        print(f"\n{ROJO}❌ Error al guardar el archivo unificado: {e}{RESET}")
        return None


def extraer_o_dividir_pdf(directorio: Path):
    if PdfWriter is None or PdfReader is None:
        print(f"\n{ROJO}❌ Error: La librería 'pypdf' no está instalada. Ejecute: pip install pypdf{RESET}")
        return None

    archivos = obtener_pdfs(directorio)
    if not archivos:
        print(f"\n{AMARILLO}[!] No se encontraron archivos PDF en: {directorio}{RESET}")
        return None

    archivo = _seleccionar_archivo_pdf(archivos)
    if archivo is None:
        return None

    try:
        reader = PdfReader(str(archivo))
        if reader.is_encrypted:
            print(f"\n{ROJO}❌ El archivo '{archivo.name}' está protegido con contraseña.{RESET}")
            return None
        total_paginas = len(reader.pages)
    except Exception as e:
        print(f"\n{ROJO}❌ Error al leer '{archivo.name}': {e}{RESET}")
        return None

    print(f"\n{CYAN}Archivo seleccionado:{RESET} {BLANCO}{archivo.name}{RESET} ({AMARILLO}{total_paginas} página(s){RESET})")
    print(f"  {VERDE}[1]{RESET} {BLANCO}Extraer páginas/rangos a un nuevo PDF (ej. 1-3, 5, 8){RESET}")
    print(f"  {CYAN}[2]{RESET} {BLANCO}Dividir en archivos individuales (1 página por PDF){RESET}")
    modo = input(f"\n{VERDE}{NEGRITA}Seleccione modo (1-2, Enter para cancelar): {RESET}").strip()

    if modo == "1":
        rangos_str = input(f"\n{CYAN}Ingrese las páginas a extraer (1-{total_paginas}, ej: 1-3, 5, 7-9): {RESET}").strip()
        try:
            indices = parsear_rangos_paginas(rangos_str, total_paginas)
        except ValueError as e:
            print(f"\n{ROJO}[!] {e}{RESET}")
            return None

        nombre_salida = input(f"{CYAN}Nombre del PDF resultante (Enter para automático): {RESET}").strip()
        if not nombre_salida:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            nombre_salida = f"{archivo.stem}_extraido_{timestamp}.pdf"
        elif not nombre_salida.lower().endswith(".pdf"):
            nombre_salida += ".pdf"

        ruta_salida = directorio / nombre_salida
        writer = PdfWriter()
        for idx in indices:
            writer.add_page(reader.pages[idx])

        try:
            with open(ruta_salida, "wb") as f_out:
                writer.write(f_out)

            tam_kb = round(ruta_salida.stat().st_size / 1024, 1)
            print(f"\n{VERDE}{NEGRITA}✓ [ÉXITO] Páginas extraídas correctamente:{RESET}")
            print(f"  {CYAN}📄 Archivo generado :{RESET} {BLANCO}{ruta_salida.name}{RESET}")
            print(f"  {AMARILLO}📊 Páginas incluidas:{RESET} {len(indices)} página(s)")
            print(f"  {AMARILLO}📦 Tamaño final     :{RESET} {tam_kb} KB")

            abrir = input(f"\n{BLANCO}¿Desea abrir el PDF extraído ahora mismo? (S/n): {RESET}").strip().lower()
            if abrir not in ("n", "no"):
                abrir_archivo_o_carpeta(ruta_salida)
            return ruta_salida
        except Exception as e:
            print(f"\n{ROJO}❌ Error al guardar el archivo extraído: {e}{RESET}")
            return None

    elif modo == "2":
        carpeta_salida = directorio / f"{archivo.stem}_paginas"
        try:
            carpeta_salida.mkdir(parents=True, exist_ok=True)
            print(f"\n{CYAN}Dividiendo '{archivo.name}' en {total_paginas} archivos...{RESET}")
            for i, page in enumerate(reader.pages, start=1):
                writer = PdfWriter()
                writer.add_page(page)
                ruta_pag = carpeta_salida / f"{archivo.stem}_pag_{i:03d}.pdf"
                with open(ruta_pag, "wb") as f_out:
                    writer.write(f_out)

            print(f"\n{VERDE}{NEGRITA}✓ [ÉXITO] PDF dividido en {total_paginas} archivos individuales:{RESET}")
            print(f"  {CYAN}📁 Carpeta de salida:{RESET} {carpeta_salida}")

            abrir = input(f"\n{BLANCO}¿Desea abrir la carpeta con los archivos generados? (S/n): {RESET}").strip().lower()
            if abrir not in ("n", "no"):
                abrir_archivo_o_carpeta(carpeta_salida)
            return carpeta_salida
        except Exception as e:
            print(f"\n{ROJO}❌ Error al dividir el PDF: {e}{RESET}")
            return None

    return None


def fusionar_orden_personalizado(directorio: Path):
    archivos = obtener_pdfs(directorio)
    if not archivos:
        print(f"\n{AMARILLO}[!] No se encontraron archivos PDF en: {directorio}{RESET}")
        return None

    print(f"\n{CYAN}PDFs disponibles en {directorio}:{RESET}")
    for idx, p in enumerate(archivos, start=1):
        tam_kb = round(p.stat().st_size / 1024, 1)
        print(f"  {VERDE}[{idx}]{RESET} {BLANCO}{p.name}{RESET} ({CYAN}{tam_kb} KB{RESET})")

    orden_str = input(f"\n{CYAN}Ingrese los números en el orden deseado separados por comas (ej: 3, 1, 2): {RESET}").strip()
    if not orden_str:
        return None

    seleccionados = []
    for item in orden_str.split(","):
        item = item.strip()
        if not item.isdigit() or not (1 <= int(item) <= len(archivos)):
            print(f"\n{ROJO}[!] Índice inválido: '{item}'. Use números entre 1 y {len(archivos)}.{RESET}")
            return None
        seleccionados.append(archivos[int(item) - 1])

    if not seleccionados:
        print(f"\n{AMARILLO}[!] No se seleccionó ningún archivo.{RESET}")
        return None

    nombre = input(f"{CYAN}Nombre para el archivo fusionado (Enter para automático): {RESET}").strip()
    return fusionar_pdfs(directorio, nombre, archivos=seleccionados)


def rotar_paginas_pdf(directorio: Path):
    if PdfWriter is None or PdfReader is None:
        print(f"\n{ROJO}❌ Error: La librería 'pypdf' no está instalada. Ejecute: pip install pypdf{RESET}")
        return None

    archivos = obtener_pdfs(directorio)
    if not archivos:
        print(f"\n{AMARILLO}[!] No se encontraron archivos PDF en: {directorio}{RESET}")
        return None

    archivo = _seleccionar_archivo_pdf(archivos)
    if archivo is None:
        return None

    try:
        reader = PdfReader(str(archivo))
        if reader.is_encrypted:
            print(f"\n{ROJO}❌ El archivo '{archivo.name}' está protegido con contraseña.{RESET}")
            return None
        total_paginas = len(reader.pages)
    except Exception as e:
        print(f"\n{ROJO}❌ Error al leer '{archivo.name}': {e}{RESET}")
        return None

    print(f"\n{CYAN}Archivo seleccionado:{RESET} {BLANCO}{archivo.name}{RESET} ({AMARILLO}{total_paginas} página(s){RESET})")
    angulo_str = input(f"{CYAN}Ángulo de rotación en sentido horario (90, 180, 270): {RESET}").strip()
    if angulo_str not in ("90", "180", "270"):
        print(f"\n{ROJO}[!] Ángulo no válido. Use 90, 180 o 270.{RESET}")
        return None
    angulo = int(angulo_str)

    rangos_str = input(f"{CYAN}Páginas a rotar (ej: 1-3, 5 o Enter para TODAS): {RESET}").strip()
    if not rangos_str:
        indices_rotar = set(range(total_paginas))
    else:
        try:
            indices_rotar = set(parsear_rangos_paginas(rangos_str, total_paginas))
        except ValueError as e:
            print(f"\n{ROJO}[!] {e}{RESET}")
            return None

    nombre_salida = input(f"{CYAN}Nombre del PDF resultante (Enter para automático): {RESET}").strip()
    if not nombre_salida:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_salida = f"{archivo.stem}_rotado_{timestamp}.pdf"
    elif not nombre_salida.lower().endswith(".pdf"):
        nombre_salida += ".pdf"

    ruta_salida = directorio / nombre_salida
    writer = PdfWriter()
    for idx, page in enumerate(reader.pages):
        if idx in indices_rotar:
            page.rotate(angulo)
        writer.add_page(page)

    try:
        with open(ruta_salida, "wb") as f_out:
            writer.write(f_out)

        print(f"\n{VERDE}{NEGRITA}✓ [ÉXITO] PDF rotado correctamente:{RESET}")
        print(f"  {CYAN}📄 Archivo generado :{RESET} {BLANCO}{ruta_salida.name}{RESET}")
        print(f"  {AMARILLO}🔄 Páginas rotadas  :{RESET} {len(indices_rotar)} de {total_paginas} ({angulo}°)")

        abrir = input(f"\n{BLANCO}¿Desea abrir el PDF rotado ahora mismo? (S/n): {RESET}").strip().lower()
        if abrir not in ("n", "no"):
            abrir_archivo_o_carpeta(ruta_salida)
        return ruta_salida
    except Exception as e:
        print(f"\n{ROJO}❌ Error al guardar el archivo rotado: {e}{RESET}")
        return None


def eliminar_paginas_pdf(directorio: Path):
    if PdfWriter is None or PdfReader is None:
        print(f"\n{ROJO}❌ Error: La librería 'pypdf' no está instalada. Ejecute: pip install pypdf{RESET}")
        return None

    archivos = obtener_pdfs(directorio)
    if not archivos:
        print(f"\n{AMARILLO}[!] No se encontraron archivos PDF en: {directorio}{RESET}")
        return None

    archivo = _seleccionar_archivo_pdf(archivos)
    if archivo is None:
        return None

    try:
        reader = PdfReader(str(archivo))
        if reader.is_encrypted:
            print(f"\n{ROJO}❌ El archivo '{archivo.name}' está protegido con contraseña.{RESET}")
            return None
        total_paginas = len(reader.pages)
    except Exception as e:
        print(f"\n{ROJO}❌ Error al leer '{archivo.name}': {e}{RESET}")
        return None

    print(f"\n{CYAN}Archivo seleccionado:{RESET} {BLANCO}{archivo.name}{RESET} ({AMARILLO}{total_paginas} página(s){RESET})")
    rangos_str = input(f"{CYAN}Páginas a ELIMINAR (1-{total_paginas}, ej: 2, 4-5): {RESET}").strip()
    try:
        indices_eliminar = set(parsear_rangos_paginas(rangos_str, total_paginas))
    except ValueError as e:
        print(f"\n{ROJO}[!] {e}{RESET}")
        return None

    if len(indices_eliminar) >= total_paginas:
        print(f"\n{ROJO}[!] No se pueden eliminar todas las páginas del documento.{RESET}")
        return None

    nombre_salida = input(f"{CYAN}Nombre del PDF resultante (Enter para automático): {RESET}").strip()
    if not nombre_salida:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre_salida = f"{archivo.stem}_limpio_{timestamp}.pdf"
    elif not nombre_salida.lower().endswith(".pdf"):
        nombre_salida += ".pdf"

    ruta_salida = directorio / nombre_salida
    writer = PdfWriter()
    for idx, page in enumerate(reader.pages):
        if idx not in indices_eliminar:
            writer.add_page(page)

    try:
        with open(ruta_salida, "wb") as f_out:
            writer.write(f_out)

        restantes = total_paginas - len(indices_eliminar)
        print(f"\n{VERDE}{NEGRITA}✓ [ÉXITO] Páginas eliminadas correctamente:{RESET}")
        print(f"  {CYAN}📄 Archivo generado  :{RESET} {BLANCO}{ruta_salida.name}{RESET}")
        print(f"  {AMARILLO}🗑️  Páginas quitadas :{RESET} {len(indices_eliminar)}")
        print(f"  {AMARILLO}📊 Páginas restantes :{RESET} {restantes}")

        abrir = input(f"\n{BLANCO}¿Desea abrir el PDF resultante ahora mismo? (S/n): {RESET}").strip().lower()
        if abrir not in ("n", "no"):
            abrir_archivo_o_carpeta(ruta_salida)
        return ruta_salida
    except Exception as e:
        print(f"\n{ROJO}❌ Error al guardar el archivo modificado: {e}{RESET}")
        return None


def gestionar_metadatos_pdf(directorio: Path):
    if PdfWriter is None or PdfReader is None:
        print(f"\n{ROJO}❌ Error: La librería 'pypdf' no está instalada. Ejecute: pip install pypdf{RESET}")
        return None

    archivos = obtener_pdfs(directorio)
    if not archivos:
        print(f"\n{AMARILLO}[!] No se encontraron archivos PDF en: {directorio}{RESET}")
        return None

    archivo = _seleccionar_archivo_pdf(archivos)
    if archivo is None:
        return None

    try:
        reader = PdfReader(str(archivo))
        if reader.is_encrypted:
            print(f"\n{ROJO}❌ El archivo '{archivo.name}' está protegido con contraseña.{RESET}")
            return None
        meta = reader.metadata or {}
        total_paginas = len(reader.pages)
    except Exception as e:
        print(f"\n{ROJO}❌ Error al leer '{archivo.name}': {e}{RESET}")
        return None

    print(f"\n{CYAN}{NEGRITA}Metadatos de '{archivo.name}' ({total_paginas} pág(s)):{RESET}")
    print(f"{AZUL}{'─' * 60}{RESET}")
    campos = [
        ("Título", "/Title"),
        ("Autor", "/Author"),
        ("Asunto", "/Subject"),
        ("Creador", "/Creator"),
        ("Productor", "/Producer"),
        ("Palabras clave", "/Keywords"),
        ("Creación", "/CreationDate"),
        ("Modificación", "/ModDate"),
    ]
    for etiqueta, clave in campos:
        valor = meta.get(clave)
        print(f"  {CYAN}{etiqueta:<15}:{RESET} {BLANCO}{valor if valor else '—'}{RESET}")

    print(f"\n  {VERDE}[1]{RESET} {BLANCO}Editar metadatos básicos (título, autor, asunto){RESET}")
    print(f"  {AMARILLO}[2]{RESET} {BLANCO}Limpiar todos los metadatos (privacidad){RESET}")
    print(f"  {CYAN}[Enter]{RESET} {BLANCO}Volver al menú{RESET}")
    accion = input(f"\n{VERDE}{NEGRITA}Seleccione una opción: {RESET}").strip()

    if accion not in ("1", "2"):
        return None

    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)

    if accion == "1":
        nuevo_titulo = input(f"{CYAN}Nuevo título (Enter para mantener): {RESET}").strip()
        nuevo_autor = input(f"{CYAN}Nuevo autor (Enter para mantener): {RESET}").strip()
        nuevo_asunto = input(f"{CYAN}Nuevo asunto (Enter para mantener): {RESET}").strip()
        nuevos_meta = {}
        for k, v in meta.items():
            if isinstance(k, str) and isinstance(v, str):
                nuevos_meta[k] = v
        if nuevo_titulo:
            nuevos_meta["/Title"] = nuevo_titulo
        if nuevo_autor:
            nuevos_meta["/Author"] = nuevo_autor
        if nuevo_asunto:
            nuevos_meta["/Subject"] = nuevo_asunto
        writer.add_metadata(nuevos_meta)
        sufijo = "metadatos"
    else:
        writer.add_metadata({})
        sufijo = "sin_metadatos"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta_salida = directorio / f"{archivo.stem}_{sufijo}_{timestamp}.pdf"

    try:
        with open(ruta_salida, "wb") as f_out:
            writer.write(f_out)
        print(f"\n{VERDE}{NEGRITA}✓ [ÉXITO] Copia guardada como:{RESET} {BLANCO}{ruta_salida.name}{RESET}")
        return ruta_salida
    except Exception as e:
        print(f"\n{ROJO}❌ Error al guardar el archivo: {e}{RESET}")
        return None


def main():
    carpeta_actual = Path(__file__).resolve().parent

    while True:
        pdfs_encontrados = obtener_pdfs(carpeta_actual)

        print()
        print(f"  {CYAN}{NEGRITA}JUNTADOR Y FUSIONADOR PROFESIONAL DE PDFS{RESET}")
        print(f"  {CYAN}📁 Carpeta activa:{RESET} {carpeta_actual}")
        print(f"  {CYAN}📄 PDFs detectados:{RESET} {VERDE}{len(pdfs_encontrados)} archivos{RESET}")
        print(f"  {AZUL}{'─' * 54}{RESET}")
        print(f"  {CYAN}{NEGRITA} 1{RESET}   Fusionar todos los PDFs de esta carpeta en uno solo{RESET}")
        print(f"  {CYAN}{NEGRITA} 2{RESET}   Fusionar PDFs en orden personalizado (elegir archivos y orden){RESET}")
        print(f"  {CYAN}{NEGRITA} 3{RESET}   Dividir o extraer páginas de un PDF (rangos o por hoja){RESET}")
        print(f"  {CYAN}{NEGRITA} 4{RESET}   Rotar páginas de un PDF (90°, 180°, 270°){RESET}")
        print(f"  {CYAN}{NEGRITA} 5{RESET}   Eliminar páginas específicas de un PDF{RESET}")
        print(f"  {CYAN}{NEGRITA} 6{RESET}   Ver, editar o limpiar metadatos de un PDF{RESET}")
        print(f"  {CYAN}{NEGRITA} 7{RESET}   Listar nombres, tamaño y páginas de los PDFs detectados{RESET}")
        print(f"  {CYAN}{NEGRITA} 8{RESET}   Cambiar carpeta de trabajo{RESET}")
        print(f"  {CYAN}{NEGRITA} 0{RESET}   Salir del programa{RESET}")
        print()

        opcion = input(f"{VERDE}{NEGRITA}Seleccione una opción (0-8): {RESET}").strip()

        if opcion == "1":
            if not pdfs_encontrados:
                print(f"\n{AMARILLO}[!] No hay archivos PDF en la carpeta actual para unir.{RESET}")
                input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")
                continue

            nombre = input(f"\n{CYAN}Nombre para el archivo fusionado (Enter para automático): {RESET}").strip()
            fusionar_pdfs(carpeta_actual, nombre)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "2":
            if not pdfs_encontrados:
                print(f"\n{AMARILLO}[!] No hay archivos PDF en la carpeta actual para unir.{RESET}")
            else:
                fusionar_orden_personalizado(carpeta_actual)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "3":
            if not pdfs_encontrados:
                print(f"\n{AMARILLO}[!] No hay archivos PDF en la carpeta actual para dividir.{RESET}")
            else:
                extraer_o_dividir_pdf(carpeta_actual)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "4":
            if not pdfs_encontrados:
                print(f"\n{AMARILLO}[!] No hay archivos PDF en la carpeta actual para rotar.{RESET}")
            else:
                rotar_paginas_pdf(carpeta_actual)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "5":
            if not pdfs_encontrados:
                print(f"\n{AMARILLO}[!] No hay archivos PDF en la carpeta actual.{RESET}")
            else:
                eliminar_paginas_pdf(carpeta_actual)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "6":
            if not pdfs_encontrados:
                print(f"\n{AMARILLO}[!] No hay archivos PDF en la carpeta actual.{RESET}")
            else:
                gestionar_metadatos_pdf(carpeta_actual)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "7":
            if not pdfs_encontrados:
                print(f"\n{AMARILLO}[!] No hay archivos PDF en la carpeta actual.{RESET}")
            else:
                print(f"\n{CYAN}PDFs encontrados en {carpeta_actual}:{RESET}")
                for idx, p in enumerate(pdfs_encontrados, start=1):
                    tam_kb = round(p.stat().st_size / 1024, 1)
                    info_pags = ""
                    if PdfReader is not None:
                        try:
                            reader = PdfReader(str(p))
                            if reader.is_encrypted:
                                info_pags = f" | {ROJO}Encriptado{RESET}"
                            else:
                                info_pags = f" | {AMARILLO}{len(reader.pages)} pág(s){RESET}"
                        except Exception:
                            info_pags = f" | {ROJO}Error al leer{RESET}"
                    print(f"  {VERDE}[{idx}]{RESET} {BLANCO}{p.name}{RESET} ({CYAN}{tam_kb} KB{RESET}{info_pags})")
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "8":
            nueva = input(f"\n{CYAN}Ingrese la nueva ruta absoluta de la carpeta: {RESET}").strip().strip('"').strip("'")
            if nueva:
                p_nueva = Path(nueva).expanduser().resolve()
                if p_nueva.is_dir():
                    carpeta_actual = p_nueva
                    print(f"\n{VERDE}✓ Carpeta cambiada a: {carpeta_actual}{RESET}")
                else:
                    print(f"\n{ROJO}❌ La ruta indicada no existe o no es un directorio válido.{RESET}")
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion in ("0", "q", "exit", "salir"):
            print(f"\n{CYAN}Saliendo del fusionador de PDFs. ¡Hasta luego!{RESET}\n")
            break
        else:
            print(f"\n{ROJO}[!] Opción no válida. Intente de nuevo.{RESET}")


if __name__ == "__main__":
    main()
