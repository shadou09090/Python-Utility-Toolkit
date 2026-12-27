import io
import os
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import pymupdf
except ImportError:
    pymupdf = None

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

CARPETA_BASE = Path(__file__).resolve().parent
CARPETA_SALIDA_DEF = CARPETA_BASE / "pdfs_comprimidos"
CARPETA_SALIDA_DEF.mkdir(parents=True, exist_ok=True)

PERFILES_COMPRESION: Dict[str, Dict] = {
    "1": {
        "nombre": "Ligera (Alta Nitidez)",
        "desc": "220 DPI máx. | Calidad 85% | Ideal para impresión y lectura técnica",
        "dpi_max": 220,
        "calidad": 85,
        "escala_grises": False,
        "subset_fonts": True,
        "limpiar_metadatos": False,
    },
    "2": {
        "nombre": "Equilibrada (Recomendada)",
        "desc": "150 DPI máx. | Calidad 72% | Gran ahorro sin pérdida visual notable",
        "dpi_max": 150,
        "calidad": 72,
        "escala_grises": False,
        "subset_fonts": True,
        "limpiar_metadatos": False,
    },
    "3": {
        "nombre": "Fuerte (Web y Correo)",
        "desc": "100 DPI máx. | Calidad 55% | Optimizado para envíos y formularios web",
        "dpi_max": 100,
        "calidad": 55,
        "escala_grises": False,
        "subset_fonts": True,
        "limpiar_metadatos": True,
    },
    "4": {
        "nombre": "Extrema (Tamaño Mínimo)",
        "desc": "72 DPI máx. | Calidad 40% | Escala de grises + limpieza profunda",
        "dpi_max": 72,
        "calidad": 40,
        "escala_grises": True,
        "subset_fonts": True,
        "limpiar_metadatos": True,
    },
}


def limpiar_pantalla():
    os.system("cls" if os.name == "nt" else "clear")


def limpiar_ruta(ruta: str) -> str:
    return ruta.strip().strip('"').strip("'")


def formatear_tamano(bytes_cant: float) -> str:
    for unidad in ("B", "KB", "MB", "GB"):
        if bytes_cant < 1024.0:
            return f"{bytes_cant:.2f} {unidad}"
        bytes_cant /= 1024.0
    return f"{bytes_cant:.2f} TB"


def abrir_archivo_o_carpeta(ruta: Path):
    try:
        if os.name == "nt":
            os.startfile(str(ruta))
        elif sys.platform == "darwin":
            subprocess.run(["open", str(ruta)], check=False)
        else:
            subprocess.run(["xdg-open", str(ruta)], check=False)
    except Exception as e:
        print(f"{ROJO}[!] No se pudo abrir automáticamente: {e}{RESET}")


def comprimir_documento_pdf(
    doc: "pymupdf.Document",
    config: Dict,
) -> bytes:
    """Aplica compresión, reescritura de imágenes, subsetting de fuentes y limpieza sobre un documento PyMuPDF."""
    dpi_max = int(config.get("dpi_max", 150))
    calidad = int(config.get("calidad", 72))
    escala_grises = bool(config.get("escala_grises", False))
    subset_fonts = bool(config.get("subset_fonts", True))
    limpiar_metadatos = bool(config.get("limpiar_metadatos", False))

    if hasattr(doc, "rewrite_images"):
        doc.rewrite_images(
            dpi_threshold=dpi_max + 20,
            dpi_target=dpi_max,
            quality=calidad,
            lossy=True,
            lossless=True,
            set_to_gray=escala_grises,
        )

    if subset_fonts and hasattr(doc, "subset_fonts"):
        try:
            doc.subset_fonts()
        except Exception:
            pass

    if limpiar_metadatos:
        try:
            doc.set_metadata({})
            if hasattr(doc, "scrub"):
                doc.scrub(
                    metadata=True,
                    xml_metadata=True,
                    thumbnails=True,
                    embedded_files=False,
                    reset_fields=False,
                    reset_responses=False,
                )
        except Exception:
            pass

    buffer = io.BytesIO()
    doc.save(
        buffer,
        garbage=4,
        clean=True,
        deflate=True,
        deflate_images=True,
        deflate_fonts=True,
        use_objstms=True,
        preserve_metadata=0 if limpiar_metadatos else 1,
    )
    return buffer.getvalue()


def comprimir_archivo_pdf(
    ruta_entrada: Path,
    ruta_salida: Path,
    config: Dict,
    conservar_mejor: bool = True,
) -> Dict:
    """Comprime un archivo PDF en disco y retorna estadísticas detalladas del resultado."""
    if pymupdf is None:
        return {"ok": False, "error": "La librería 'pymupdf' no está instalada. Ejecute: pip install pymupdf"}

    if not ruta_entrada.is_file():
        return {"ok": False, "error": f"El archivo no existe: {ruta_entrada}"}

    tamano_orig = ruta_entrada.stat().st_size

    try:
        doc = pymupdf.open(str(ruta_entrada))
    except Exception as e:
        return {"ok": False, "error": f"No se pudo abrir el PDF: {e}"}

    if doc.needs_pass:
        doc.close()
        return {"ok": False, "error": "El PDF está protegido con contraseña. Desbloquéelo primero."}

    num_paginas = len(doc)
    try:
        pdf_bytes = comprimir_documento_pdf(doc, config)
    except Exception as e:
        doc.close()
        return {"ok": False, "error": f"Error durante la compresión: {e}"}
    finally:
        doc.close()

    tamano_comp = len(pdf_bytes)
    ahorro_bytes = tamano_orig - tamano_comp
    porcentaje = (ahorro_bytes / tamano_orig * 100.0) if tamano_orig > 0 else 0.0

    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    copiado_original = False

    if conservar_mejor and tamano_comp >= tamano_orig:
        with open(ruta_entrada, "rb") as f_src, open(ruta_salida, "wb") as f_dst:
            f_dst.write(f_src.read())
        tamano_comp = tamano_orig
        ahorro_bytes = 0
        porcentaje = 0.0
        copiado_original = True
    else:
        with open(ruta_salida, "wb") as f_out:
            f_out.write(pdf_bytes)

    return {
        "ok": True,
        "entrada": ruta_entrada,
        "salida": ruta_salida,
        "paginas": num_paginas,
        "tamano_orig": tamano_orig,
        "tamano_comp": tamano_comp,
        "ahorro_bytes": ahorro_bytes,
        "porcentaje": porcentaje,
        "copiado_original": copiado_original,
    }


def seleccionar_perfil_cli() -> Dict:
    print(f"\n{AZUL}{NEGRITA}┌────────────────────────────────────────────────────────────────────────────────────┐{RESET}")
    print(f"{AZUL}{NEGRITA}│                       ⚙️  SELECCIONE NIVEL DE COMPRESIÓN                           │{RESET}")
    print(f"{AZUL}{NEGRITA}├────────────────────────────────────────────────────────────────────────────────────┤{RESET}")
    for k, p in PERFILES_COMPRESION.items():
        print(f"│  {VERDE}[{k}]{RESET} {BLANCO}{NEGRITA}{p['nombre']:<28}{RESET} {GRIS}{p['desc']:<49}{RESET}│")
    print(f"│  {MAGENTA}[5]{RESET} {BLANCO}{NEGRITA}{'Personalizada':<28}{RESET} {GRIS}{'Ajustar DPI, calidad, escala de grises y limpieza':<49}{RESET}│")
    print(f"{AZUL}{NEGRITA}└────────────────────────────────────────────────────────────────────────────────────┘{RESET}")

    opc = input(f"\n{VERDE}Seleccione nivel (1-5) [2 por defecto]: {RESET}").strip() or "2"
    if opc in PERFILES_COMPRESION:
        return dict(PERFILES_COMPRESION[opc])

    if opc == "5":
        print(f"\n{CYAN}--- Configuración Personalizada ---{RESET}")
        dpi_in = input(f"{BLANCO}DPI máximo para imágenes (50-300) [150]: {RESET}").strip()
        dpi_val = int(dpi_in) if dpi_in.isdigit() and 50 <= int(dpi_in) <= 300 else 150

        cal_in = input(f"{BLANCO}Calidad JPEG interna (10-95) [72]: {RESET}").strip()
        cal_val = int(cal_in) if cal_in.isdigit() and 10 <= int(cal_in) <= 95 else 72

        gris_in = input(f"{BLANCO}¿Convertir imágenes a escala de grises? (s/N): {RESET}").strip().lower()
        sub_in = input(f"{BLANCO}¿Optimizar y recortar fuentes embebidas? (S/n): {RESET}").strip().lower()
        meta_in = input(f"{BLANCO}¿Eliminar metadatos y miniaturas ocultas? (s/N): {RESET}").strip().lower()

        return {
            "nombre": "Personalizada",
            "dpi_max": dpi_val,
            "calidad": cal_val,
            "escala_grises": gris_in in ("s", "si", "y", "yes"),
            "subset_fonts": sub_in not in ("n", "no"),
            "limpiar_metadatos": meta_in in ("s", "si", "y", "yes"),
        }

    return dict(PERFILES_COMPRESION["2"])


def mostrar_resumen_resultado(res: Dict):
    if not res.get("ok"):
        print(f"\n{ROJO}❌ Error: {res.get('error')}{RESET}")
        return

    pct = res["porcentaje"]
    bloques = int(max(0, min(20, round(pct / 5))))
    barra = f"{VERDE}{'█' * bloques}{GRIS}{'░' * (20 - bloques)}{RESET}"

    print()
    print(f"  {CYAN}{NEGRITA}COMPRESIÓN COMPLETADA CON ÉXITO{RESET}")
    print(f"  {CYAN}📄 Archivo salida :{RESET} {BLANCO}{res['salida'].name}{RESET}")
    print(f"  {CYAN}📁 Ruta completa  :{RESET} {BLANCO}{res['salida']}{RESET}")
    print(f"  {CYAN}📑 Páginas        :{RESET} {BLANCO}{res['paginas']}{RESET}")
    print(f"  {AMARILLO}📦 Peso original  :{RESET} {BLANCO}{formatear_tamano(res['tamano_orig'])}{RESET}")
    print(f"  {VERDE}📉 Peso final     :{RESET} {BLANCO}{formatear_tamano(res['tamano_comp'])}{RESET}")
    print(f"  {MAGENTA}💾 Espacio ahorrado:{RESET} {BLANCO}{formatear_tamano(res['ahorro_bytes'])} ({pct:.1f}%){RESET}  [{barra}]")
    if res.get("copiado_original"):
        print(f"  {AMARILLO}ℹ Nota:{RESET} El PDF ya estaba altamente optimizado; se conservó el peso original.")


def flujo_comprimir_individual(carpeta_salida: Path):
    print(f"\n{CYAN}{NEGRITA}--- COMPRIMIR ARCHIVO PDF INDIVIDUAL ---{RESET}")
    ruta_in = limpiar_ruta(input(f"{BLANCO}Arrastre o pegue la ruta del archivo PDF: {RESET}"))
    if not ruta_in:
        return

    archivo_in = Path(ruta_in)
    if not archivo_in.is_file() or archivo_in.suffix.lower() != ".pdf":
        print(f"{ROJO}❌ Ruta inválida o el archivo no es un PDF.{RESET}")
        time.sleep(1.5)
        return

    config = seleccionar_perfil_cli()
    nombre_def = f"{archivo_in.stem}_comprimido.pdf"
    nombre_custom = input(f"\n{AMARILLO}Nombre de salida (Enter para '{nombre_def}'): {RESET}").strip()
    if nombre_custom:
        if not nombre_custom.lower().endswith(".pdf"):
            nombre_custom += ".pdf"
        nombre_salida = nombre_custom
    else:
        nombre_salida = nombre_def

    ruta_salida = carpeta_salida / nombre_salida
    print(f"\n{CYAN}[*] Procesando '{archivo_in.name}' con perfil '{config['nombre']}'...{RESET}")
    res = comprimir_archivo_pdf(archivo_in, ruta_salida, config)
    mostrar_resumen_resultado(res)

    if res.get("ok"):
        abrir = input(f"\n{BLANCO}¿Desea abrir el PDF comprimido ahora? (S/n): {RESET}").strip().lower()
        if abrir not in ("n", "no"):
            abrir_archivo_o_carpeta(ruta_salida)


def flujo_comprimir_lote(carpeta_salida: Path):
    print(f"\n{CYAN}{NEGRITA}--- COMPRIMIR TODOS LOS PDFS DE UNA CARPETA (POR LOTES) ---{RESET}")
    ruta_dir_in = limpiar_ruta(input(f"{BLANCO}Pegue la ruta de la carpeta con PDFs (Enter para carpeta actual): {RESET}"))
    carpeta_origen = Path(ruta_dir_in) if ruta_dir_in else Path.cwd()

    if not carpeta_origen.is_dir():
        print(f"{ROJO}❌ La carpeta indicada no existe.{RESET}")
        time.sleep(1.5)
        return

    pdfs = sorted([f for f in carpeta_origen.iterdir() if f.is_file() and f.suffix.lower() == ".pdf"])
    if not pdfs:
        print(f"{AMARILLO}[!] No se encontraron archivos PDF en: {carpeta_origen}{RESET}")
        time.sleep(1.5)
        return

    print(f"\n{VERDE}Se detectaron {len(pdfs)} archivos PDF en la carpeta.{RESET}")
    config = seleccionar_perfil_cli()

    total_orig = 0
    total_comp = 0
    exitosos = 0

    print(f"\n{CYAN}[*] Iniciando compresión por lotes...{RESET}\n")
    for idx, pdf in enumerate(pdfs, start=1):
        ruta_out = carpeta_salida / f"{pdf.stem}_comprimido.pdf"
        res = comprimir_archivo_pdf(pdf, ruta_out, config)
        if res.get("ok"):
            exitosos += 1
            total_orig += res["tamano_orig"]
            total_comp += res["tamano_comp"]
            print(
                f"  {VERDE}[{idx}/{len(pdfs)}]{RESET} {BLANCO}{pdf.name:<35}{RESET} "
                f"{AMARILLO}{formatear_tamano(res['tamano_orig'])}{RESET} → "
                f"{VERDE}{formatear_tamano(res['tamano_comp'])}{RESET} "
                f"({CYAN}-{res['porcentaje']:.1f}%{RESET})"
            )
        else:
            print(f"  {ROJO}[{idx}/{len(pdfs)}] {pdf.name} → Error: {res.get('error')}{RESET}")

    ahorro_total = total_orig - total_comp
    pct_total = (ahorro_total / total_orig * 100.0) if total_orig > 0 else 0.0

    print(f"\n{AZUL}{'─' * 84}{RESET}")
    print(f"{VERDE}{NEGRITA}Resumen del Lote:{RESET} {exitosos}/{len(pdfs)} archivos procesados")
    print(f"  {CYAN}Peso total original :{RESET} {formatear_tamano(total_orig)}")
    print(f"  {VERDE}Peso total final    :{RESET} {formatear_tamano(total_comp)}")
    print(f"  {MAGENTA}Ahorro acumulado    :{RESET} {formatear_tamano(ahorro_total)} ({pct_total:.1f}%)")
    print(f"  {CYAN}Guardados en        :{RESET} {carpeta_salida}")

    abrir = input(f"\n{BLANCO}¿Desea abrir la carpeta de salida? (S/n): {RESET}").strip().lower()
    if abrir not in ("n", "no"):
        abrir_archivo_o_carpeta(carpeta_salida)


def ver_pdfs_comprimidos(carpeta_salida: Path):
    limpiar_pantalla()
    archivos = sorted(
        [p for p in carpeta_salida.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"],
        key=lambda x: x.stat().st_mtime,
        reverse=True,
    )

    print()
    print(f"  {CYAN}{NEGRITA}ARCHIVOS PDF COMPRIMIDOS EN SALIDA{RESET}")
    print(f"  {CYAN}📁 Carpeta:{RESET} {carpeta_salida}")
    print(f"  {CYAN}Total:{RESET} {len(archivos)} archivos\n")

    if not archivos:
        print(f"  {AMARILLO}No hay PDFs comprimidos todavía en esta carpeta.{RESET}")
        input(f"\n{BLANCO}Presione Enter para volver...{RESET}")
        return

    for idx, arc in enumerate(archivos[:25], start=1):
        stat = arc.stat()
        fecha = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
        print(f"  {VERDE}[{idx:2}]{RESET} {BLANCO}{arc.name[:45]:<47}{RESET} {AMARILLO}{formatear_tamano(stat.st_size):<12}{RESET} {GRIS}{fecha}{RESET}")

    print(f"\n  {CYAN}[A]{RESET} Abrir carpeta en el Explorador")
    print(f"  {ROJO}[0]{RESET} Volver al menú principal\n")

    sel = input(f"{VERDE}Número de archivo para abrir (o A/0): {RESET}").strip().lower()
    if sel == "a":
        abrir_archivo_o_carpeta(carpeta_salida)
    elif sel.isdigit() and 1 <= int(sel) <= len(archivos):
        abrir_archivo_o_carpeta(archivos[int(sel) - 1])


def lanzar_streamlit_desde_cli():
    print(f"\n{CYAN}[*] Iniciando interfaz gráfica Web en Streamlit...{RESET}")
    cmd = [sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve())]
    try:
        subprocess.run(cmd)
    except KeyboardInterrupt:
        print(f"\n{AMARILLO}[*] Servidor web detenido.{RESET}")


def is_running_in_streamlit() -> bool:
    try:
        from streamlit import runtime

        return runtime.exists()
    except Exception:
        return False


def run_streamlit_ui():
    import streamlit as st

    st.set_page_config(
        page_title="Compresor Profesional de PDFs",
        page_icon="🗜️",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown("""
        <style>
        [data-testid="stMain"], .main {
            background: linear-gradient(#8098c014, #8098c008);
        }
        [data-testid="stAppViewContainer"] h1 {
            background: linear-gradient(110deg, #17243B, #176B61);
            color: white;
            font-size: clamp(1.45rem, 3vw, 2.1rem);
            letter-spacing: -.025em;
            border-radius: 16px;
            padding: 1.2rem 1.5rem;
        }
        [data-testid="stSidebar"] { border-right: 1px solid #8195ad40; }
        [data-testid="stMetric"], [data-testid="stFileUploaderDropzone"] {
            background: #729aab12;
            border: 1px solid #8195ad55;
            border-radius: 14px;
            padding: 1rem;
        }
        [data-testid="stFileUploaderDropzone"] { border-style: dashed; }
        button[kind="primary"]:enabled, button[kind="primaryFormSubmit"]:enabled {
            background: #176B61;
            border-color: #176B61;
            color: white;
        }
        button[kind="primary"]:enabled:hover { background: #10534c; }
        button[role="tab"][aria-selected="true"] {
            background: #176B61;
            color: white;
            border-radius: 9px 9px 0 0;
            padding-inline: .85rem;
        }
        [data-baseweb="tab-highlight"] { background: #41ad9c; }
        </style>
    """, unsafe_allow_html=True)

    st.title("Compresión de PDF")
    st.caption("Reduce el tamaño de tus archivos PDF optimizando imágenes, fuentes y estructura interna sin perder legibilidad.")

    if pymupdf is None:
        st.error("Falta la librería `pymupdf`. Ejecute: `pip install pymupdf`")
        return

    with st.sidebar:
        st.header("⚙️ Parámetros de Compresión")
        perfil_sel = st.selectbox(
            "Perfil predefinido:",
            [
                "Equilibrada (Recomendada)",
                "Ligera (Alta Nitidez)",
                "Fuerte (Web y Correo)",
                "Extrema (Tamaño Mínimo)",
                "Personalizada",
            ],
            index=0,
        )

        if perfil_sel == "Ligera (Alta Nitidez)":
            cfg_base = PERFILES_COMPRESION["1"]
        elif perfil_sel == "Equilibrada (Recomendada)":
            cfg_base = PERFILES_COMPRESION["2"]
        elif perfil_sel == "Fuerte (Web y Correo)":
            cfg_base = PERFILES_COMPRESION["3"]
        elif perfil_sel == "Extrema (Tamaño Mínimo)":
            cfg_base = PERFILES_COMPRESION["4"]
        else:
            cfg_base = PERFILES_COMPRESION["2"]

        if perfil_sel == "Personalizada":
            dpi_max = st.slider("DPI máximo de imágenes:", 50, 300, 150, step=10)
            calidad = st.slider("Calidad JPEG interna (%):", 10, 95, 72)
            escala_grises = st.checkbox("Convertir imágenes a escala de grises", value=False)
            subset_fonts = st.checkbox("Recortar fuentes no usadas (subset)", value=True)
            limpiar_meta = st.checkbox("Eliminar metadatos y miniaturas", value=False)
        else:
            dpi_max = cfg_base["dpi_max"]
            calidad = cfg_base["calidad"]
            escala_grises = cfg_base["escala_grises"]
            subset_fonts = cfg_base["subset_fonts"]
            limpiar_meta = cfg_base["limpiar_metadatos"]
            st.info(cfg_base["desc"])

        conservar_mejor = st.checkbox("Conservar original si el comprimido no reduce tamaño", value=True)

    archivos_subidos = st.file_uploader(
        "Sube uno o varios archivos PDF para comprimir:",
        type=["pdf"],
        accept_multiple_files=True,
    )

    if archivos_subidos and st.button("Comprimir PDF", type="primary"):
        config = {
            "dpi_max": dpi_max,
            "calidad": calidad,
            "escala_grises": escala_grises,
            "subset_fonts": subset_fonts,
            "limpiar_metadatos": limpiar_meta,
        }

        resultados: List[Tuple[str, bytes, int, int, int]] = []
        progreso = st.progress(0)

        for idx, file_obj in enumerate(archivos_subidos):
            raw_bytes = file_obj.getvalue()
            tam_orig = len(raw_bytes)
            try:
                doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
                if doc.needs_pass:
                    st.warning(f"'{file_obj.name}' está protegido con contraseña y fue omitido.")
                    doc.close()
                    continue
                paginas = len(doc)
                comp_bytes = comprimir_documento_pdf(doc, config)
                doc.close()

                if conservar_mejor and len(comp_bytes) >= tam_orig:
                    comp_bytes = raw_bytes

                resultados.append((file_obj.name, comp_bytes, tam_orig, len(comp_bytes), paginas))
            except Exception as e:
                st.error(f"Error al comprimir '{file_obj.name}': {e}")

            progreso.progress((idx + 1) / len(archivos_subidos))

        if resultados:
            st.success(f"✓ Se procesaron {len(resultados)} archivo(s) correctamente.")
            tot_orig = sum(r[2] for r in resultados)
            tot_comp = sum(r[3] for r in resultados)
            ahorro = tot_orig - tot_comp
            pct_global = (ahorro / tot_orig * 100.0) if tot_orig > 0 else 0.0

            c1, c2, c3 = st.columns(3)
            c1.metric("Peso Original Total", formatear_tamano(tot_orig))
            c2.metric("Peso Final Total", formatear_tamano(tot_comp))
            c3.metric("Reducción Lograda", f"{pct_global:.1f}%", f"-{formatear_tamano(ahorro)}")

            st.divider()
            for nom, data_bytes, t_orig, t_comp, pags in resultados:
                pct = ((t_orig - t_comp) / t_orig * 100.0) if t_orig > 0 else 0.0
                col_a, col_b = st.columns([3, 1])
                with col_a:
                    st.write(
                        f"📄 **{nom}** ({pags} pág.) — "
                        f"{formatear_tamano(t_orig)} → **{formatear_tamano(t_comp)}** (`-{pct:.1f}%`)"
                    )
                with col_b:
                    st.download_button(
                        label="💾 Descargar",
                        data=data_bytes,
                        file_name=f"{Path(nom).stem}_comprimido.pdf",
                        mime="application/pdf",
                        key=f"dl_{nom}_{t_comp}",
                    )

            if len(resultados) > 1:
                zip_buf = io.BytesIO()
                with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for nom, data_bytes, _, _, _ in resultados:
                        zf.writestr(f"{Path(nom).stem}_comprimido.pdf", data_bytes)
                st.download_button(
                    label="📦 Descargar Todos en ZIP",
                    data=zip_buf.getvalue(),
                    file_name=f"pdfs_comprimidos_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip",
                    mime="application/zip",
                )


def main():
    if is_running_in_streamlit():
        run_streamlit_ui()
        return

    if len(sys.argv) > 1 and sys.argv[1].lower() in ("web", "--web", "-w"):
        lanzar_streamlit_desde_cli()
        return

    if pymupdf is None:
        print(f"\n{ROJO}❌ Error: La librería 'pymupdf' no está instalada.{RESET}")
        print(f"{AMARILLO}Ejecute: pip install pymupdf{RESET}\n")
        return

    carpeta_salida = CARPETA_SALIDA_DEF

    while True:
        limpiar_pantalla()
        print()
        print(f"  {CYAN}{NEGRITA}COMPRESOR PROFESIONAL DE DOCUMENTOS PDF{RESET}")
        print(f"  {CYAN}{NEGRITA}Optimización de Imágenes, Fuentes, Flujos Deflate y Limpieza Interna{RESET}")
        print(f"  {CYAN}📁 Carpeta de salida:{RESET} {carpeta_salida}")
        print(f"  {AZUL}{'─' * 54}{RESET}")
        print(f"  {CYAN}{NEGRITA} 1{RESET}   Comprimir un archivo PDF individual{RESET}")
        print(f"  {CYAN}{NEGRITA} 2{RESET}   Comprimir todos los PDFs de una carpeta (Por Lotes){RESET}")
        print(f"  {CYAN}{NEGRITA} 3{RESET}   Ver y Abrir PDFs comprimidos en la carpeta de salida{RESET}")
        print(f"  {CYAN}{NEGRITA} 4{RESET}   Cambiar carpeta de salida / Restaurar predeterminada{RESET}")
        print(f"  {CYAN}{NEGRITA} 5{RESET}   Iniciar Interfaz Gráfica Web en el Navegador (Streamlit){RESET}")
        print(f"  {CYAN}{NEGRITA} 0{RESET}   Salir del Programa{RESET}")
        print()

        opcion = input(f"{VERDE}{NEGRITA}Seleccione una opción (0-5): {RESET}").strip()

        if opcion == "1":
            flujo_comprimir_individual(carpeta_salida)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "2":
            flujo_comprimir_lote(carpeta_salida)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "3":
            ver_pdfs_comprimidos(carpeta_salida)

        elif opcion == "4":
            print(f"\n{CYAN}Ruta actual:{RESET} {carpeta_salida}")
            nueva = limpiar_ruta(input(f"{BLANCO}Nueva carpeta de salida (o 'default' para restaurar): {RESET}"))
            if nueva.lower() == "default":
                carpeta_salida = CARPETA_SALIDA_DEF
                print(f"{VERDE}✓ Ruta restaurada a predeterminada.{RESET}")
            elif nueva:
                try:
                    p = Path(nueva)
                    p.mkdir(parents=True, exist_ok=True)
                    carpeta_salida = p
                    print(f"{VERDE}✓ Carpeta actualizada a:{RESET} {carpeta_salida}")
                except Exception as e:
                    print(f"{ROJO}❌ Error al crear carpeta: {e}{RESET}")
            time.sleep(1.3)

        elif opcion == "5":
            lanzar_streamlit_desde_cli()

        elif opcion in ("0", "q", "exit", "salir"):
            print(f"\n{CYAN}Saliendo del Compresor de PDFs. ¡Hasta pronto!{RESET}\n")
            break
        else:
            print(f"\n{ROJO}[!] Opción no válida. Intente de nuevo.{RESET}")
            time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{AMARILLO}[*] Operación cancelada por el usuario.{RESET}\n")
        sys.exit(0)
