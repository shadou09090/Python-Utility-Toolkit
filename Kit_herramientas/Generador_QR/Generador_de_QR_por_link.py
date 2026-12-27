import io
import os
import re
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import qrcode
    import qrcode.image.svg
    from PIL import Image, ImageDraw
    from qrcode.image.styledpil import StyledPilImage
    from qrcode.image.styles.colormasks import (
        HorizontalGradiantColorMask,
        RadialGradiantColorMask,
        SolidFillColorMask,
        SquareGradiantColorMask,
        VerticalGradiantColorMask,
    )
    from qrcode.image.styles.moduledrawers.pil import (
        CircleModuleDrawer,
        GappedSquareModuleDrawer,
        HorizontalBarsDrawer,
        RoundedModuleDrawer,
        SquareModuleDrawer,
        VerticalBarsDrawer,
    )
except ImportError:
    qrcode = None
    Image = None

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
CARPETA_SALIDA = CARPETA_BASE / "qrs_generados"
CARPETA_SALIDA.mkdir(parents=True, exist_ok=True)


def limpiar_pantalla():
    os.system("cls" if os.name == "nt" else "clear")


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


def formatear_tamano(bytes_cant: int) -> str:
    for unidad in ["B", "KB", "MB", "GB"]:
        if bytes_cant < 1024.0:
            return f"{bytes_cant:.1f} {unidad}"
        bytes_cant /= 1024.0
    return f"{bytes_cant:.1f} TB"


def hex_a_rgb(hex_str: str, default: Tuple[int, int, int] = (0, 0, 0)) -> Tuple[int, int, int]:
    s = hex_str.strip().lstrip("#")
    if len(s) == 3:
        s = "".join([c * 2 for c in s])
    if len(s) != 6:
        return default
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except ValueError:
        return default


def rgb_a_hex(rgb: Tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def sanitizar_nombre_archivo(nombre: str) -> str:
    limpio = re.sub(r'[\\/*?:"<>|]', "", nombre)
    limpio = limpio.replace(" ", "_").strip(" ._")
    return limpio or "codigo_qr"


PRESETS_TEMATICOS = {
    "1": {
        "nombre": "Minimalista Clásico",
        "desc": "Negro puro sobre Blanco, alta legibilidad industrial",
        "drawer": "square",
        "eye": "square",
        "mode": "solid",
        "front": "#000000",
        "back": "#FFFFFF",
        "grad": "#000000",
        "error": "M",
        "border": 2,
    },
    "2": {
        "nombre": "Modo Oscuro (Dark Invert)",
        "desc": "Blanco puro sobre Carbón profundo con bordes redondeados",
        "drawer": "rounded",
        "eye": "rounded",
        "mode": "solid",
        "front": "#FFFFFF",
        "back": "#121212",
        "grad": "#FFFFFF",
        "error": "M",
        "border": 2,
    },
    "3": {
        "nombre": "Hacker Matrix",
        "desc": "Verde neón terminal sobre fondo oscuro con puntos circulares",
        "drawer": "circle",
        "eye": "circle",
        "mode": "solid",
        "front": "#00FF66",
        "back": "#0A0E14",
        "grad": "#00FF66",
        "error": "Q",
        "border": 2,
    },
    "4": {
        "nombre": "Cyberpunk Neón",
        "desc": "Gradiente Radial Magenta Neón a Cian Eléctrico sobre fondo oscuro",
        "drawer": "rounded",
        "eye": "circle",
        "mode": "radial",
        "front": "#FF007F",
        "back": "#050510",
        "grad": "#00F0FF",
        "error": "Q",
        "border": 2,
    },
    "5": {
        "nombre": "Deep Ocean Blue",
        "desc": "Gradiente Vertical Azul Zafiro a Celeste Neón sobre fondo puro",
        "drawer": "rounded",
        "eye": "rounded",
        "mode": "vertical",
        "front": "#0052D4",
        "back": "#FFFFFF",
        "grad": "#4364F7",
        "error": "M",
        "border": 2,
    },
    "6": {
        "nombre": "Sunset Flare (Atardecer)",
        "desc": "Gradiente Horizontal Rosa Fuego a Naranja Oro cálido",
        "drawer": "rounded",
        "eye": "rounded",
        "mode": "horizontal",
        "front": "#FF416C",
        "back": "#FFFFFF",
        "grad": "#FF4B2B",
        "error": "M",
        "border": 2,
    },
    "7": {
        "nombre": "Royal Gold & Luxury",
        "desc": "Dorado Imperial con módulos espaciados sobre Negro Grafito",
        "drawer": "gapped",
        "eye": "square",
        "mode": "solid",
        "front": "#D4AF37",
        "back": "#1A1A1A",
        "grad": "#D4AF37",
        "error": "Q",
        "border": 2,
    },
    "8": {
        "nombre": "Corporate Tech",
        "desc": "Azul Marino Corporativo con esquinas redondeadas profesionales",
        "drawer": "rounded",
        "eye": "rounded",
        "mode": "vertical",
        "front": "#0D47A1",
        "back": "#F8F9FA",
        "grad": "#1976D2",
        "error": "Q",
        "border": 2,
    },
    "9": {
        "nombre": "Bosque Esmeralda",
        "desc": "Gradiente Verde Bosque a Verde Jade sobre fondo menta suave",
        "drawer": "circle",
        "eye": "circle",
        "mode": "horizontal",
        "front": "#1B5E20",
        "back": "#F1F8E9",
        "grad": "#4CAF50",
        "error": "M",
        "border": 2,
    },
    "10": {
        "nombre": "Amatista & Púrpura Neón",
        "desc": "Gradiente Radial Púrpura Imperial a Violeta Místico sobre blanco",
        "drawer": "rounded",
        "eye": "circle",
        "mode": "radial",
        "front": "#9C27B0",
        "back": "#FAFAFA",
        "grad": "#673AB7",
        "error": "M",
        "border": 2,
    },
}

PALETAS_COLOR_RAPIDAS = {
    "1": ("Clásico (Negro / Blanco)", "#000000", "#FFFFFF"),
    "2": ("Dark Invert (Blanco / Carbón #121212)", "#FFFFFF", "#121212"),
    "3": ("Verde Matrix (#00FF66 / Negro #0A0E14)", "#00FF66", "#0A0E14"),
    "4": ("Azul Zafiro (#0D47A1 / Blanco)", "#0D47A1", "#FFFFFF"),
    "5": ("Púrpura Neón (#8E24AA / Blanco)", "#8E24AA", "#FFFFFF"),
    "6": ("Ámbar Dorado (#FFA300 / Blanco)", "#FFA300", "#FFFFFF"),
    "7": ("Rojo Crimson (#D32F2F / Blanco)", "#D32F2F", "#FFFFFF"),
    "8": ("Cian Cyber (#00BCD4 / Fondo #0F172A)", "#00BCD4", "#0F172A"),
}


def obtener_drawer_modulo(nombre: str):
    nombre = (nombre or "").lower()
    if nombre == "circle":
        return CircleModuleDrawer()
    elif nombre == "rounded":
        return RoundedModuleDrawer()
    elif nombre == "gapped":
        return GappedSquareModuleDrawer()
    elif nombre == "vertical_bars":
        return VerticalBarsDrawer()
    elif nombre == "horizontal_bars":
        return HorizontalBarsDrawer()
    return SquareModuleDrawer()


def obtener_drawer_ojos(nombre: str):
    nombre = (nombre or "").lower()
    if nombre == "circle":
        return CircleModuleDrawer()
    elif nombre == "rounded":
        return RoundedModuleDrawer()
    return SquareModuleDrawer()


def obtener_mascara_color(modo: str, frontal_hex: str, fondo_hex: str, gradiente_hex: str):
    modo = (modo or "solid").lower()
    fc = hex_a_rgb(frontal_hex, (0, 0, 0))
    bc = hex_a_rgb(fondo_hex, (255, 255, 255))
    gc = hex_a_rgb(gradiente_hex, (0, 150, 255))

    if modo == "radial":
        return RadialGradiantColorMask(back_color=bc, center_color=fc, edge_color=gc)
    elif modo == "square":
        return SquareGradiantColorMask(back_color=bc, center_color=fc, edge_color=gc)
    elif modo == "horizontal":
        return HorizontalGradiantColorMask(back_color=bc, left_color=fc, right_color=gc)
    elif modo == "vertical":
        return VerticalGradiantColorMask(back_color=bc, top_color=fc, bottom_color=gc)
    return SolidFillColorMask(front_color=fc, back_color=bc)


def obtener_constante_error(nivel: str):
    nivel = (nivel or "M").upper()
    if nivel == "L":
        return qrcode.constants.ERROR_CORRECT_L
    elif nivel == "Q":
        return qrcode.constants.ERROR_CORRECT_Q
    elif nivel == "H":
        return qrcode.constants.ERROR_CORRECT_H
    return qrcode.constants.ERROR_CORRECT_M


def incrustar_logo_en_qr(
    base_img: Image.Image,
    logo_path: str,
    logo_ratio: float = 0.23,
    con_fondo_protector: bool = True,
    color_fondo_protector: Tuple[int, int, int, int] = (255, 255, 255, 255),
    radio_borde: int = 14,
) -> Image.Image:
    if not logo_path or not os.path.isfile(logo_path):
        return base_img

    try:
        qr_rgba = base_img.convert("RGBA")
        total_w, total_h = qr_rgba.size

        ratio_seguro = max(0.15, min(logo_ratio, 0.30))
        max_box = int(total_w * ratio_seguro)
        pad = 8 if con_fondo_protector else 0
        logo_area_size = max(12, max_box - pad * 2)

        logo_img = Image.open(logo_path).convert("RGBA")
        logo_img.thumbnail((logo_area_size, logo_area_size), Image.Resampling.LANCZOS)

        lw, lh = logo_img.size
        badge_w = lw + pad * 2
        badge_h = lh + pad * 2

        badge = Image.new("RGBA", (badge_w, badge_h), (0, 0, 0, 0))
        if con_fondo_protector:
            draw = ImageDraw.Draw(badge)
            draw.rounded_rectangle([(0, 0), (badge_w, badge_h)], radius=radio_borde, fill=color_fondo_protector)

        badge.paste(logo_img, (pad, pad), mask=logo_img)
        pos = ((total_w - badge_w) // 2, (total_h - badge_h) // 2)
        qr_rgba.paste(badge, pos, mask=badge)
        return qr_rgba
    except Exception as e:
        print(f"{AMARILLO}[!] Advertencia: no se pudo incrustar el logo ({e}). Se continúa sin logo.{RESET}")
        return base_img


def renderizar_qr_en_consola(qr_obj: qrcode.QRCode):
    try:
        matrix = qr_obj.get_matrix()
        filas = len(matrix)
        columnas = len(matrix[0]) if filas > 0 else 0
        if filas == 0 or columnas == 0:
            return

        borde_superior = f"  {BLANCO}╔{'═' * columnas}╗{RESET}"
        borde_inferior = f"  {BLANCO}╚{'═' * columnas}╝{RESET}"

        print(f"\n{AMARILLO}  [VISTA PREVIA EN PANTALLA - ESCANÉALO CON TU MÓVIL]{RESET}")
        print(borde_superior)
        for r in range(0, filas, 2):
            chars = []
            for c in range(columnas):
                arriba = matrix[r][c]
                abajo = matrix[r + 1][c] if r + 1 < filas else False
                if arriba and abajo:
                    chars.append(" ")
                elif arriba and not abajo:
                    chars.append("▄")
                elif not arriba and abajo:
                    chars.append("▀")
                else:
                    chars.append("█")
            print(f"  {BLANCO}║{''.join(chars)}║{RESET}")
        print(borde_inferior)
    except Exception:
        pass


def generar_qr_personalizado(config: Dict, interactivo: bool = True) -> Optional[Path]:
    if qrcode is None:
        print(f"\n{ROJO}❌ Error: Librerías 'qrcode' o 'Pillow' no instaladas. Ejecute: pip install qrcode[pil]{RESET}")
        return None

    payload = config.get("payload", "").strip()
    if not payload:
        print(f"{ROJO}❌ Error: No se ha especificado ningún contenido o enlace para el QR.{RESET}")
        return None

    formato = config.get("formato", "png").lower().strip(".")
    if formato not in ("png", "jpg", "jpeg", "pdf", "svg"):
        formato = "png"

    nombre_archivo = config.get("nombre_archivo", "").strip()
    if not nombre_archivo:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        tipo_pref = config.get("tipo_payload", "qr").lower().replace(" ", "_")
        nombre_archivo = f"{tipo_pref}_{ts}.{formato}"
    elif not nombre_archivo.lower().endswith(f".{formato}"):
        nombre_archivo = f"{sanitizar_nombre_archivo(nombre_archivo)}.{formato}"
    else:
        nombre_archivo = sanitizar_nombre_archivo(Path(nombre_archivo).stem) + f".{formato}"

    ruta_salida = CARPETA_SALIDA / nombre_archivo

    nivel_err = config.get("error", "M").upper()
    logo_path = config.get("logo_path", "")
    if logo_path and os.path.isfile(logo_path) and nivel_err in ("L", "M"):
        nivel_err = "H"

    err_const = obtener_constante_error(nivel_err)
    box_size = int(config.get("box_size", 12))
    border = int(config.get("border", 2))

    try:
        qr = qrcode.QRCode(
            version=None,
            error_correction=err_const,
            box_size=box_size,
            border=border,
        )
        qr.add_data(payload)
        qr.make(fit=True)

        if formato == "svg":
            svg_factory = qrcode.image.svg.SvgPathImage
            svg_fill = config.get("front", "#000000")
            svg_back = config.get("back", "#FFFFFF")
            img_svg = qr.make_image(image_factory=svg_factory, fill_color=svg_fill, back_color=svg_back)
            img_svg.save(str(ruta_salida))
            qr_final_img = None
        else:
            mod_drawer = obtener_drawer_modulo(config.get("drawer", "square"))
            eye_drawer = obtener_drawer_ojos(config.get("eye", "square"))
            color_mask = obtener_mascara_color(
                config.get("mode", "solid"),
                config.get("front", "#000000"),
                config.get("back", "#FFFFFF"),
                config.get("grad", "#000000"),
            )

            styled_img = qr.make_image(
                image_factory=StyledPilImage,
                module_drawer=mod_drawer,
                eye_drawer=eye_drawer,
                color_mask=color_mask,
            )

            base_pil = styled_img._img if hasattr(styled_img, "_img") else styled_img

            if logo_path and os.path.isfile(logo_path):
                logo_ratio = float(config.get("logo_ratio", 0.23))
                badge = bool(config.get("logo_badge", True))
                base_pil = incrustar_logo_en_qr(
                    base_pil,
                    logo_path=logo_path,
                    logo_ratio=logo_ratio,
                    con_fondo_protector=badge,
                    color_fondo_protector=(255, 255, 255, 255),
                    radio_borde=14,
                )

            if formato in ("jpg", "jpeg"):
                rgb_img = base_pil.convert("RGB")
                rgb_img.save(str(ruta_salida), "JPEG", quality=95)
            elif formato == "pdf":
                rgb_img = base_pil.convert("RGB")
                rgb_img.save(str(ruta_salida), "PDF", resolution=100.0)
            else:
                base_pil.save(str(ruta_salida), "PNG")

            qr_final_img = base_pil

        tamano_bytes = ruta_salida.stat().st_size
        ancho, alto = qr_final_img.size if qr_final_img else ("Vectorial", "Vectorial")

        print()
        print(f"  {CYAN}{NEGRITA}¡CÓDIGO QR GENERADO CON ÉXITO!{RESET}")
        print(f"  {CYAN}📄 Archivo:{RESET}    {BLANCO}{ruta_salida.name}{RESET}")
        print(f"  {CYAN}📁 Ruta:{RESET}       {BLANCO}{ruta_salida}{RESET}")
        print(f"  {CYAN}📊 Dimensiones:{RESET}{BLANCO}{ancho} x {alto} px | Peso: {formatear_tamano(tamano_bytes)}{RESET}")
        print(f"  {CYAN}🎨 Estilo:{RESET}     {BLANCO}Módulos: {config.get('drawer', 'square')} | Color: {config.get('mode', 'solid')} ({config.get('front')} / {config.get('back')}){RESET}")
        print(f"  {CYAN}🛡️ Error:{RESET}      {BLANCO}Nivel {nivel_err} | Quiet Zone: {border} módulos{RESET}")
        if logo_path and os.path.isfile(logo_path):
            print(f"  {MAGENTA}🖼️ Logo:{RESET}       {BLANCO}{Path(logo_path).name} incrustado en el centro{RESET}")

        renderizar_qr_en_consola(qr)

        if interactivo:
            abrir = input(f"\n{BLANCO}¿Desea abrir y visualizar el archivo generado ahora? (S/n): {RESET}").strip().lower()
            if abrir not in ("n", "no"):
                abrir_archivo_o_carpeta(ruta_salida)

        return ruta_salida

    except Exception as e:
        print(f"\n{ROJO}❌ Error al generar el código QR: {e}{RESET}")
        return None


def asistente_wifi() -> Tuple[str, str]:
    print(f"\n{CYAN}{NEGRITA}┌────────────────────────────────────────────────────────────────────────────────────┐{RESET}")
    print(f"{CYAN}{NEGRITA}│                        📶 ASISTENTE DE CONEXIÓN WI-FI                              │{RESET}")
    print(f"{CYAN}{NEGRITA}│  Genera un código QR para que cualquier móvil se conecte automáticamente a la red  │{RESET}")
    print(f"{CYAN}{NEGRITA}└────────────────────────────────────────────────────────────────────────────────────┘{RESET}\n")

    ssid = input(f"{BLANCO}Nombre de la Red Wi-Fi (SSID): {RESET}").strip()
    if not ssid:
        return "", ""

    print(f"\n{CYAN}Tipo de seguridad / cifrado:{RESET}")
    print(f"  {VERDE}[1]{RESET} WPA / WPA2 / WPA3 (Estándar recomendada)")
    print(f"  {VERDE}[2]{RESET} WEP (Antigua)")
    print(f"  {VERDE}[3]{RESET} Sin contraseña (Red Abierta)")

    opc_t = input(f"{VERDE}Seleccione tipo (1-3) [1 por defecto]: {RESET}").strip()
    auth = "WPA"
    if opc_t == "2":
        auth = "WEP"
    elif opc_t == "3":
        auth = "nopass"

    password = ""
    if auth != "nopass":
        password = input(f"{BLANCO}Contraseña de la Red: {RESET}").strip()

    oculta_in = input(f"{BLANCO}¿Es una red con SSID oculto? (s/N): {RESET}").strip().lower()
    hidden = "true" if oculta_in in ("s", "si", "y", "yes") else "false"

    ssid_esc = ssid.replace("\\", "\\\\").replace(";", "\\;").replace(":", "\\:").replace('"', '\\"')
    pass_esc = password.replace("\\", "\\\\").replace(";", "\\;").replace(":", "\\:").replace('"', '\\"')

    payload = f"WIFI:S:{ssid_esc};T:{auth};P:{pass_esc};H:{hidden};;"
    nombre_sugerido = f"wifi_{sanitizar_nombre_archivo(ssid)}"
    return payload, nombre_sugerido


def asistente_vcard() -> Tuple[str, str]:
    print(f"\n{CYAN}{NEGRITA}┌────────────────────────────────────────────────────────────────────────────────────┐{RESET}")
    print(f"{CYAN}{NEGRITA}│                  👤 ASISTENTE DE TARJETA DE CONTACTO (vCard 3.0)                   │{RESET}")
    print(f"{CYAN}{NEGRITA}│  Al escanear el QR, los teléfonos ofrecen guardar el contacto en la agenda         │{RESET}")
    print(f"{CYAN}{NEGRITA}└────────────────────────────────────────────────────────────────────────────────────┘{RESET}\n")

    nombre = input(f"{BLANCO}Nombre(s): {RESET}").strip()
    apellidos = input(f"{BLANCO}Apellido(s): {RESET}").strip()
    empresa = input(f"{BLANCO}Organización / Empresa (opcional): {RESET}").strip()
    cargo = input(f"{BLANCO}Cargo / Puesto (opcional): {RESET}").strip()
    celular = input(f"{BLANCO}Teléfono Móvil (ej. +549...): {RESET}").strip()
    tel_oficina = input(f"{BLANCO}Teléfono de Oficina (opcional): {RESET}").strip()
    email = input(f"{BLANCO}Correo Electrónico (opcional): {RESET}").strip()
    web = input(f"{BLANCO}Sitio Web (opcional): {RESET}").strip()
    direccion = input(f"{BLANCO}Dirección / Ciudad (opcional): {RESET}").strip()

    if not nombre and not apellidos and not celular and not email:
        return "", ""

    nombre_completo = f"{nombre} {apellidos}".strip()
    vcard_lines = [
        "BEGIN:VCARD",
        "VERSION:3.0",
        f"N:{apellidos};{nombre};;;",
        f"FN:{nombre_completo}",
    ]
    if empresa:
        vcard_lines.append(f"ORG:{empresa}")
    if cargo:
        vcard_lines.append(f"TITLE:{cargo}")
    if celular:
        vcard_lines.append(f"TEL;TYPE=CELL,VOICE:{celular}")
    if tel_oficina:
        vcard_lines.append(f"TEL;TYPE=WORK,VOICE:{tel_oficina}")
    if email:
        vcard_lines.append(f"EMAIL;TYPE=PREF,INTERNET:{email}")
    if web:
        vcard_lines.append(f"URL:{web}")
    if direccion:
        vcard_lines.append(f"ADR;TYPE=WORK:;;{direccion};;;;")
    vcard_lines.append("END:VCARD")

    payload = "\n".join(vcard_lines)
    sug = sanitizar_nombre_archivo(nombre_completo or empresa or "contacto")
    return payload, f"vcard_{sug}"


def asistente_whatsapp() -> Tuple[str, str]:
    print(f"\n{CYAN}{NEGRITA}┌────────────────────────────────────────────────────────────────────────────────────┐{RESET}")
    print(f"{CYAN}{NEGRITA}│                     💬 ASISTENTE DE ENLACE DIRECTO A WHATSAPP                      │{RESET}")
    print(f"{CYAN}{NEGRITA}│  Abre automáticamente una conversación de chat con un mensaje preconfigurado        │{RESET}")
    print(f"{CYAN}{NEGRITA}└────────────────────────────────────────────────────────────────────────────────────┘{RESET}\n")

    tel = input(f"{BLANCO}Número con código de país (ej. +34612345678 o 5491112345678): {RESET}").strip()
    tel_limpio = re.sub(r"[^\d]", "", tel)
    if not tel_limpio:
        return "", ""

    msg = input(f"{BLANCO}Mensaje predeterminado a enviar (opcional): {RESET}").strip()
    if msg:
        payload = f"https://wa.me/{tel_limpio}?text={urllib.parse.quote(msg)}"
    else:
        payload = f"https://wa.me/{tel_limpio}"

    return payload, f"whatsapp_{tel_limpio[-6:]}"


def asistente_email() -> Tuple[str, str]:
    print(f"\n{CYAN}{NEGRITA}┌────────────────────────────────────────────────────────────────────────────────────┐{RESET}")
    print(f"{CYAN}{NEGRITA}│                      ✉️ ASISTENTE DE CORREO ELECTRÓNICO (MAILTO)                    │{RESET}")
    print(f"{CYAN}{NEGRITA}│  Abre el cliente de correo del usuario con el destinatario y asunto completados     │{RESET}")
    print(f"{CYAN}{NEGRITA}└────────────────────────────────────────────────────────────────────────────────────┘{RESET}\n")

    email = input(f"{BLANCO}Dirección de correo de destino: {RESET}").strip()
    if not email:
        return "", ""

    asunto = input(f"{BLANCO}Asunto del correo (opcional): {RESET}").strip()
    cuerpo = input(f"{BLANCO}Cuerpo del mensaje (opcional): {RESET}").strip()

    params = []
    if asunto:
        params.append(f"subject={urllib.parse.quote(asunto)}")
    if cuerpo:
        params.append(f"body={urllib.parse.quote(cuerpo)}")

    query_str = f"?{'&'.join(params)}" if params else ""
    payload = f"mailto:{email}{query_str}"
    return payload, f"email_{sanitizar_nombre_archivo(email.split('@')[0])}"


def asistente_telefono() -> Tuple[str, str]:
    print(f"\n{CYAN}{NEGRITA}┌────────────────────────────────────────────────────────────────────────────────────┐{RESET}")
    print(f"{CYAN}{NEGRITA}│                     📞 ASISTENTE DE LLAMADA TELEFÓNICA (TEL)                       │{RESET}")
    print(f"{CYAN}{NEGRITA}└────────────────────────────────────────────────────────────────────────────────────┘{RESET}\n")

    tel = input(f"{BLANCO}Número de teléfono a marcar: {RESET}").strip()
    if not tel:
        return "", ""
    return f"tel:{tel}", f"tel_{re.sub(r'[^0-9]', '', tel)}"


def asistente_geo() -> Tuple[str, str]:
    print(f"\n{CYAN}{NEGRITA}┌────────────────────────────────────────────────────────────────────────────────────┐{RESET}")
    print(f"{CYAN}{NEGRITA}│                  📍 ASISTENTE DE UBICACIÓN GEOGRÁFICA (MAPS / GPS)                 │{RESET}")
    print(f"{CYAN}{NEGRITA}└────────────────────────────────────────────────────────────────────────────────────┘{RESET}\n")

    lat = input(f"{BLANCO}Latitud (ej. 40.416775): {RESET}").strip()
    lon = input(f"{BLANCO}Longitud (ej. -3.703790): {RESET}").strip()
    if not lat or not lon:
        return "", ""

    payload = f"https://www.google.com/maps/search/?api=1&query={lat},{lon}"
    return payload, f"geo_{sanitizar_nombre_archivo(lat)}_{sanitizar_nombre_archivo(lon)}"


def galeria_qrs_generados():
    limpiar_pantalla()
    archivos = sorted(
        [p for p in CARPETA_SALIDA.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".pdf", ".svg")],
        key=lambda x: x.stat().st_mtime,
        reverse=True,
    )

    print()
    print(f"  {CYAN}{NEGRITA}GALERÍA DE CÓDIGOS QR GENERADOS{RESET}")
    print(f"  {CYAN}📁 Carpeta:{RESET} {CARPETA_SALIDA}")
    print(f"  {CYAN}Total de archivos:{RESET} {len(archivos)}\n")

    if not archivos:
        print(f"  {AMARILLO}No se han generado códigos QR todavía en esta carpeta.{RESET}")
        input(f"\n{BLANCO}Presione Enter para volver...{RESET}")
        return

    print(f"  {NEGRITA}{'#':<4} {'NOMBRE DEL ARCHIVO':<40} {'FORMATO':<9} {'TAMAÑO':<10} {'FECHA':<16}{RESET}")
    print(f"  {GRIS}{'─' * 81}{RESET}")

    for idx, arch in enumerate(archivos[:25], start=1):
        stat = arch.stat()
        fecha_str = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
        tam = formatear_tamano(stat.st_size)
        fmt = arch.suffix.upper().lstrip(".")
        print(f"  {VERDE}[{idx:2}]{RESET} {BLANCO}{arch.name[:38]:<40}{RESET} {CYAN}{fmt:<9}{RESET} {tam:<10} {fecha_str:<16}")

    print(f"\n  {CYAN}[A]{RESET} Abrir carpeta completa en el Explorador")
    print(f"  {ROJO}[0]{RESET} Volver al menú principal\n")

    sel = input(f"{VERDE}Seleccione el número de archivo para previsualizar/abrir (o A/0): {RESET}").strip().lower()
    if sel == "a":
        abrir_archivo_o_carpeta(CARPETA_SALIDA)
    elif sel.isdigit() and 1 <= int(sel) <= len(archivos):
        target = archivos[int(sel) - 1]
        print(f"\n{VERDE}✓ Abriendo:{RESET} {target.name}")
        abrir_archivo_o_carpeta(target)
        time.sleep(1)


def estudio_diseno_avanzado(config_actual: Dict):
    while True:
        limpiar_pantalla()
        payload_preview = config_actual.get("payload", "(Sin definir)")
        if len(payload_preview) > 55:
            payload_preview = payload_preview[:52] + "..."

        logo_nom = Path(config_actual.get("logo_path", "")).name if config_actual.get("logo_path") else "Ninguno"

        print()
        print(f"  {CYAN}{NEGRITA}ESTUDIO DE PERSONALIZACIÓN AVANZADA{RESET}")
        print(f"  {CYAN}{NEGRITA}Configura módulos, ojos, colores, gradientes, logotipos y geometría{RESET}")
        print(f"  {AZUL}{'─' * 54}{RESET}")
        print(f"  {CYAN}{NEGRITA} 1{RESET}   Contenido / Carga Útil:{RESET}    {VERDE}{payload_preview:<53}{RESET}")
        print(f"  {CYAN}{NEGRITA} 2{RESET}   Forma de Módulos (Píxeles):{RESET}{AMARILLO}{config_actual.get('drawer', 'square'):<53}{RESET}")
        print(f"  {CYAN}{NEGRITA} 3{RESET}   Estilo de Ojos (Esquinas):{RESET} {AMARILLO}{config_actual.get('eye', 'square'):<53}{RESET}")
        print(f"  {CYAN}{NEGRITA} 4{RESET}   Colores y Gradientes:{RESET}      {MAGENTA}Modo: {config_actual.get('mode', 'solid')} ({config_actual.get('front')} / {config_actual.get('back')}){' ' * (29 - len(config_actual.get('mode', 'solid')))} {RESET}")
        print(f"  {CYAN}{NEGRITA} 5{RESET}   Logotipo Central:{RESET}          {BLANCO}{logo_nom:<53}{RESET}")
        print(f"  {CYAN}{NEGRITA} 6{RESET}   Corrección de Errores:{RESET}     {BLANCO}Nivel {config_actual.get('error', 'M')} (L=7%, M=15%, Q=25%, H=30%){' ' * 21}{RESET}")
        print(f"  {CYAN}{NEGRITA} 7{RESET}   Dimensiones & Margen:{RESET}      {BLANCO}Caja: {config_actual.get('box_size', 12)} px | Borde: {config_actual.get('border', 2)} módulos{' ' * 24}{RESET}")
        print(f"  {CYAN}{NEGRITA} 8{RESET}   Formato de Exportación:{RESET}    {BLANCO}{config_actual.get('formato', 'png').upper():<53}{RESET}")
        print(f"  {CYAN}{NEGRITA} 9{RESET}   Nombre del Archivo:{RESET}        {BLANCO}{(config_actual.get('nombre_archivo') or '(Automático por timestamp)'):<53}{RESET}")
        print(f"  {AZUL}{'─' * 54}{RESET}")
        print(f"  {VERDE}{NEGRITA}[G] 🚀 GENERAR CÓDIGO QR CON ESTA CONFIGURACIÓN{RESET}")
        print(f"  {CYAN}{NEGRITA} R{RESET}   Restablecer a Valores Predeterminados{RESET}")
        print(f"  {CYAN}{NEGRITA} 0{RESET}   Volver al Menú Principal{RESET}")
        print()

        opc = input(f"{VERDE}Seleccione opción a modificar o [G] para generar: {RESET}").strip().upper()

        if opc == "1":
            print(f"\n{CYAN}Seleccione el método de entrada de contenido:{RESET}")
            print(f"  {VERDE}[1]{RESET} Texto plano o Enlace Web (URL)")
            print(f"  {VERDE}[2]{RESET} Asistente de Conexión Wi-Fi")
            print(f"  {VERDE}[3]{RESET} Asistente de Tarjeta de Contacto vCard")
            print(f"  {VERDE}[4]{RESET} Asistente de Mensaje WhatsApp")
            print(f"  {VERDE}[5]{RESET} Asistente de Correo Electrónico (Mailto)")
            print(f"  {VERDE}[6]{RESET} Asistente de Llamada Telefónica (Tel)")
            print(f"  {VERDE}[7]{RESET} Asistente de Ubicación Geográfica (Maps)")

            sub = input(f"{VERDE}Opción (1-7): {RESET}").strip()
            if sub == "1":
                txt = input(f"\n{BLANCO}Ingrese la URL o texto a codificar: {RESET}").strip()
                if txt:
                    config_actual["payload"] = txt
                    config_actual["tipo_payload"] = "link"
            elif sub == "2":
                pay, sug = asistente_wifi()
                if pay:
                    config_actual["payload"] = pay
                    config_actual["tipo_payload"] = "wifi"
                    if not config_actual.get("nombre_archivo"):
                        config_actual["nombre_archivo"] = sug
            elif sub == "3":
                pay, sug = asistente_vcard()
                if pay:
                    config_actual["payload"] = pay
                    config_actual["tipo_payload"] = "vcard"
                    if not config_actual.get("nombre_archivo"):
                        config_actual["nombre_archivo"] = sug
            elif sub == "4":
                pay, sug = asistente_whatsapp()
                if pay:
                    config_actual["payload"] = pay
                    config_actual["tipo_payload"] = "whatsapp"
                    if not config_actual.get("nombre_archivo"):
                        config_actual["nombre_archivo"] = sug
            elif sub == "5":
                pay, sug = asistente_email()
                if pay:
                    config_actual["payload"] = pay
                    config_actual["tipo_payload"] = "email"
                    if not config_actual.get("nombre_archivo"):
                        config_actual["nombre_archivo"] = sug
            elif sub == "6":
                pay, sug = asistente_telefono()
                if pay:
                    config_actual["payload"] = pay
                    config_actual["tipo_payload"] = "tel"
                    if not config_actual.get("nombre_archivo"):
                        config_actual["nombre_archivo"] = sug
            elif sub == "7":
                pay, sug = asistente_geo()
                if pay:
                    config_actual["payload"] = pay
                    config_actual["tipo_payload"] = "geo"
                    if not config_actual.get("nombre_archivo"):
                        config_actual["nombre_archivo"] = sug

        elif opc == "2":
            print(f"\n{CYAN}Seleccione la forma / estilo de los módulos (píxeles):{RESET}")
            print(f"  {VERDE}[1]{RESET} {BLANCO}Square (Cuadrados clásicos){RESET}")
            print(f"  {VERDE}[2]{RESET} {BLANCO}Rounded (Bordes suaves redondeados){RESET}")
            print(f"  {VERDE}[3]{RESET} {BLANCO}Circle (Puntos circulares elegantes){RESET}")
            print(f"  {VERDE}[4]{RESET} {BLANCO}Gapped Square (Cuadrados con microespaciado moderno){RESET}")
            print(f"  {VERDE}[5]{RESET} {BLANCO}Vertical Bars (Barras verticales estilizadas){RESET}")
            print(f"  {VERDE}[6]{RESET} {BLANCO}Horizontal Bars (Barras horizontales estilizadas){RESET}")
            d_sel = input(f"{VERDE}Seleccione estilo (1-6) [2]: {RESET}").strip()
            drawers_map = {
                "1": "square",
                "2": "rounded",
                "3": "circle",
                "4": "gapped",
                "5": "vertical_bars",
                "6": "horizontal_bars",
            }
            config_actual["drawer"] = drawers_map.get(d_sel, "rounded")

        elif opc == "3":
            print(f"\n{CYAN}Seleccione el estilo de las esquinas / ojos (Finder Eyes):{RESET}")
            print(f"  {VERDE}[1]{RESET} {BLANCO}Square (Cuadrados estándar){RESET}")
            print(f"  {VERDE}[2]{RESET} {BLANCO}Rounded (Bordes redondeados armoniosos){RESET}")
            print(f"  {VERDE}[3]{RESET} {BLANCO}Circle (Ojos circulares concéntricos){RESET}")
            e_sel = input(f"{VERDE}Seleccione estilo de ojos (1-3) [2]: {RESET}").strip()
            eye_map = {"1": "square", "2": "rounded", "3": "circle"}
            config_actual["eye"] = eye_map.get(e_sel, "rounded")

        elif opc == "4":
            print(f"\n{CYAN}Modo de color / efecto:{RESET}")
            print(f"  {VERDE}[1]{RESET} Color Sólido estándar")
            print(f"  {VERDE}[2]{RESET} Gradiente Radial (Centro a bordes)")
            print(f"  {VERDE}[3]{RESET} Gradiente Cuadrado (Centro a esquinas)")
            print(f"  {VERDE}[4]{RESET} Gradiente Horizontal (Izquierda a derecha)")
            print(f"  {VERDE}[5]{RESET} Gradiente Vertical (Arriba a abajo)")
            print(f"  {AMARILLO}[P]{RESET} Cargar Paleta Rápida predefinida")

            c_mod = input(f"{VERDE}Seleccione modo (1-5 o P): {RESET}").strip().upper()
            if c_mod == "P":
                print(f"\n{CYAN}Paletas temáticas rápidas:{RESET}")
                for k, (nom, fc, bc) in PALETAS_COLOR_RAPIDAS.items():
                    print(f"  {VERDE}[{k}]{RESET} {nom}")
                p_sel = input(f"{VERDE}Seleccione paleta (1-8): {RESET}").strip()
                if p_sel in PALETAS_COLOR_RAPIDAS:
                    _, fc, bc = PALETAS_COLOR_RAPIDAS[p_sel]
                    config_actual["mode"] = "solid"
                    config_actual["front"] = fc
                    config_actual["back"] = bc
            else:
                mod_map = {"1": "solid", "2": "radial", "3": "square", "4": "horizontal", "5": "vertical"}
                config_actual["mode"] = mod_map.get(c_mod, "solid")

                fc_in = input(f"{BLANCO}Color frontal / primario Hex (ej. #FF007F) [{config_actual.get('front')}]: {RESET}").strip()
                if fc_in:
                    config_actual["front"] = fc_in

                bc_in = input(f"{BLANCO}Color de fondo Hex (ej. #FFFFFF) [{config_actual.get('back')}]: {RESET}").strip()
                if bc_in:
                    config_actual["back"] = bc_in

                if config_actual["mode"] != "solid":
                    gc_in = input(f"{BLANCO}Color secundario del gradiente Hex (ej. #00F0FF) [{config_actual.get('grad')}]: {RESET}").strip()
                    if gc_in:
                        config_actual["grad"] = gc_in

        elif opc == "5":
            print(f"\n{CYAN}Configuración de Logotipo Central:{RESET}")
            actual_l = config_actual.get("logo_path", "")
            if actual_l:
                print(f"  {AMARILLO}Logo actual:{RESET} {actual_l}")
                quitar = input(f"{ROJO}¿Desea quitar el logo actual? (s/N): {RESET}").strip().lower()
                if quitar in ("s", "si", "y", "yes"):
                    config_actual["logo_path"] = ""
                    continue

            ruta_img = input(f"{BLANCO}Ingrese la ruta absoluta de la imagen PNG/JPG del logo: {RESET}").strip().strip('"').strip("'")
            if ruta_img and os.path.isfile(ruta_img):
                config_actual["logo_path"] = ruta_img
                config_actual["error"] = "H"
                ratio_in = input(f"{BLANCO}Tamaño del logo relativo (15-30%) [23]: {RESET}").strip()
                try:
                    r_val = float(ratio_in) / 100.0 if ratio_in else 0.23
                    config_actual["logo_ratio"] = max(0.15, min(r_val, 0.30))
                except ValueError:
                    config_actual["logo_ratio"] = 0.23

                badge_in = input(f"{BLANCO}¿Añadir marco protector blanco redondeado detrás del logo? (S/n): {RESET}").strip().lower()
                config_actual["logo_badge"] = badge_in not in ("n", "no")
                print(f"{VERDE}✓ Logo configurado correctamente. Nivel de error ajustado a H (30%) automáticamente.{RESET}")
                time.sleep(1.2)
            elif ruta_img:
                print(f"{ROJO}❌ El archivo no existe o no es accesible: {ruta_img}{RESET}")
                time.sleep(1.5)

        elif opc == "6":
            print(f"\n{CYAN}Nivel de Corrección de Errores (Redundancia Reed-Solomon):{RESET}")
            print(f"  {VERDE}[L]{RESET} Low (~7% de redundancia - ideal para códigos limpios de alta densidad)")
            print(f"  {VERDE}[M]{RESET} Medium (~15% de redundancia - equilibrio estándar)")
            print(f"  {VERDE}[Q]{RESET} Quartile (~25% de redundancia - resistente a daños moderados)")
            print(f"  {VERDE}[H]{RESET} High (~30% de redundancia - máxima robustez, indispensable con logos)")
            n_sel = input(f"{VERDE}Seleccione nivel (L, M, Q, H) [{config_actual.get('error', 'M')}]: {RESET}").strip().upper()
            if n_sel in ("L", "M", "Q", "H"):
                config_actual["error"] = n_sel

        elif opc == "7":
            print(f"\n{CYAN}Dimensiones geométricas:{RESET}")
            bs = input(f"{BLANCO}Tamaño de caja / píxel por módulo (ej. 8, 12, 16, 24) [{config_actual.get('box_size', 12)}]: {RESET}").strip()
            if bs.isdigit() and 4 <= int(bs) <= 40:
                config_actual["box_size"] = int(bs)

            bd = input(f"{BLANCO}Margen de borde / Quiet Zone (ej. 0, 1, 2, 4) [{config_actual.get('border', 2)}]: {RESET}").strip()
            if bd.isdigit() and 0 <= int(bd) <= 10:
                config_actual["border"] = int(bd)

        elif opc == "8":
            print(f"\n{CYAN}Formato de archivo de salida:{RESET}")
            print(f"  {VERDE}[1]{RESET} PNG (Estándar de alta fidelidad con transparencia)")
            print(f"  {VERDE}[2]{RESET} JPG / JPEG (Compresión fotográfica ligera)")
            print(f"  {VERDE}[3]{RESET} PDF (Documento listo para impresión)")
            print(f"  {VERDE}[4]{RESET} SVG (Gráfico vectorial escalable)")
            f_sel = input(f"{VERDE}Seleccione formato (1-4) [1]: {RESET}").strip()
            f_map = {"1": "png", "2": "jpg", "3": "pdf", "4": "svg"}
            config_actual["formato"] = f_map.get(f_sel, "png")

        elif opc == "9":
            nom_in = input(f"\n{BLANCO}Ingrese nombre de archivo personalizado (Enter para automático): {RESET}").strip()
            config_actual["nombre_archivo"] = nom_in

        elif opc == "G":
            if not config_actual.get("payload"):
                print(f"{ROJO}❌ Debe definir el contenido del QR antes de generarlo.{RESET}")
                time.sleep(1.2)
                continue
            generar_qr_personalizado(config_actual)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opc == "R":
            config_actual.clear()
            config_actual.update(
                {
                    "payload": "",
                    "tipo_payload": "link",
                    "drawer": "rounded",
                    "eye": "rounded",
                    "mode": "solid",
                    "front": "#000000",
                    "back": "#FFFFFF",
                    "grad": "#000000",
                    "error": "M",
                    "box_size": 12,
                    "border": 2,
                    "formato": "png",
                    "nombre_archivo": "",
                    "logo_path": "",
                    "logo_ratio": 0.23,
                    "logo_badge": True,
                }
            )
            print(f"{VERDE}✓ Configuración restablecida a valores predeterminados.{RESET}")
            time.sleep(1)

        elif opc == "0":
            break


def galeria_presets_tematicos(config_actual: Dict):
    limpiar_pantalla()
    print()
    print(f"  {CYAN}{NEGRITA}PLANTILLAS Y PRESETS DE DISEÑO PROFESIONAL{RESET}")
    print()

    for k, p in PRESETS_TEMATICOS.items():
        print(f"  {VERDE}[{k:>2}]{RESET} {BLANCO}{NEGRITA}{p['nombre']:<30}{RESET} {GRIS}→ {p['desc']}{RESET}")

    print(f"\n  {ROJO}[ 0]{RESET} Volver al menú principal\n")

    sel = input(f"{VERDE}Seleccione una plantilla de diseño (1-10): {RESET}").strip()
    if sel in PRESETS_TEMATICOS:
        preset = PRESETS_TEMATICOS[sel]
        print(f"\n{VERDE}✓ Plantilla seleccionada:{RESET} {NEGRITA}{preset['nombre']}{RESET}")

        link = input(f"\n{CYAN}Ingrese la URL o texto a codificar: {RESET}").strip()
        if not link:
            print(f"{ROJO}❌ Debe ingresar un enlace o texto válido.{RESET}")
            time.sleep(1.2)
            return

        nombre = input(f"{AMARILLO}Nombre de archivo (Enter para automático): {RESET}").strip()

        cfg = dict(preset)
        cfg["payload"] = link
        cfg["tipo_payload"] = "preset_" + preset["nombre"].lower().replace(" ", "_")
        cfg["box_size"] = 12
        cfg["border"] = preset.get("border", 2)
        cfg["formato"] = "png"
        cfg["nombre_archivo"] = nombre
        cfg["logo_path"] = config_actual.get("logo_path", "")
        cfg["logo_ratio"] = config_actual.get("logo_ratio", 0.23)
        cfg["logo_badge"] = config_actual.get("logo_badge", True)

        generar_qr_personalizado(cfg)
        input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")


def creador_rapido_estilizado():
    print(f"\n{AZUL}{NEGRITA}┌────────────────────────────────────────────────────────────────────────────────────┐{RESET}")
    print(f"{AZUL}{NEGRITA}│                        ⚡ GENERADOR RÁPIDO ESTILIZADO                              │{RESET}")
    print(f"{AZUL}{NEGRITA}└────────────────────────────────────────────────────────────────────────────────────┘{RESET}\n")

    link = input(f"{CYAN}Ingrese la URL o texto para el código QR: {RESET}").strip()
    if not link:
        print(f"{ROJO}❌ Debe ingresar un enlace o texto válido.{RESET}")
        return

    print(f"\n{CYAN}Seleccione paleta de color:{RESET}")
    for k, (nom, fc, bc) in PALETAS_COLOR_RAPIDAS.items():
        print(f"  {VERDE}[{k}]{RESET} {BLANCO}{nom}{RESET}")
    print(f"  {MAGENTA}[9]{RESET} {BLANCO}Personalizado (Escribir códigos Hexadecimales){RESET}")

    sel_col = input(f"\n{VERDE}Seleccione paleta (1-9) [1]: {RESET}").strip() or "1"
    if sel_col in PALETAS_COLOR_RAPIDAS:
        _, fc, bc = PALETAS_COLOR_RAPIDAS[sel_col]
    elif sel_col == "9":
        fc = input(f"{BLANCO}Código Hex del QR (ej. #FF5722): {RESET}").strip() or "#000000"
        bc = input(f"{BLANCO}Código Hex del Fondo (ej. #FFFFFF): {RESET}").strip() or "#FFFFFF"
    else:
        fc, bc = "#000000", "#FFFFFF"

    print(f"\n{CYAN}Estilo de módulos (píxeles):{RESET}")
    print(f"  {VERDE}[1]{RESET} Redondeados modernos (Recomendado)")
    print(f"  {VERDE}[2]{RESET} Cuadrados clásicos")
    print(f"  {VERDE}[3]{RESET} Puntos circulares")
    est_in = input(f"{VERDE}Seleccione estilo (1-3) [1]: {RESET}").strip() or "1"
    drawer_name = "rounded" if est_in == "1" else ("square" if est_in == "2" else "circle")

    nombre = input(f"\n{AMARILLO}Nombre de archivo (Enter para automático): {RESET}").strip()

    cfg = {
        "payload": link,
        "tipo_payload": "link",
        "drawer": drawer_name,
        "eye": drawer_name,
        "mode": "solid",
        "front": fc,
        "back": bc,
        "grad": fc,
        "error": "M",
        "box_size": 12,
        "border": 2,
        "formato": "png",
        "nombre_archivo": nombre,
        "logo_path": "",
    }
    generar_qr_personalizado(cfg)
    input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")


def lanzar_streamlit_desde_cli():
    print(f"\n{CYAN}[*] Iniciando interfaz interactiva Web en Streamlit...{RESET}")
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
        page_title="Generador & Estudio de Códigos QR",
        page_icon="🎨",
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

    st.title("Estudio de códigos QR")
    st.caption("Personalización total de códigos QR: Módulos redondeados, gradientes, logotipos, conexión Wi-Fi y vCard.")

    col_izq, col_der = st.columns([1, 1], gap="large")

    with col_izq:
        st.subheader("1. Contenido")
        tipo_data = st.selectbox(
            "Tipo de contenido",
            ["🌐 Enlace Web / Texto Libre", "📶 Conexión Wi-Fi", "👤 Tarjeta de Contacto vCard", "💬 Mensaje WhatsApp", "✉️ Correo Electrónico"],
        )

        payload_final = ""
        nombre_sug = "qr_codigo"

        if tipo_data == "🌐 Enlace Web / Texto Libre":
            payload_final = st.text_input("URL o Texto a codificar:", value="https://google.com")
            nombre_sug = "qr_web"
        elif tipo_data == "📶 Conexión Wi-Fi":
            ssid = st.text_input("Nombre de la Red (SSID):", value="MiRed_WiFi")
            auth = st.selectbox("Seguridad:", ["WPA", "WEP", "nopass"])
            pwd = st.text_input("Contraseña:", type="password" if auth != "nopass" else "default")
            hid = st.checkbox("¿Red con SSID oculto?")
            payload_final = f"WIFI:S:{ssid};T:{auth};P:{pwd};H:{'true' if hid else 'false'};;"
            nombre_sug = f"wifi_{ssid}"
        elif tipo_data == "👤 Tarjeta de Contacto vCard":
            nom = st.text_input("Nombre:", value="Juan")
            ape = st.text_input("Apellidos:", value="Pérez")
            tel = st.text_input("Teléfono móvil:", value="+34612345678")
            mail = st.text_input("Correo electrónico:", value="juan@ejemplo.com")
            org = st.text_input("Empresa / Cargo (opcional):", value="Tecnología")
            payload_final = f"BEGIN:VCARD\nVERSION:3.0\nN:{ape};{nom};;;\nFN:{nom} {ape}\nORG:{org}\nTEL;TYPE=CELL:{tel}\nEMAIL:{mail}\nEND:VCARD"
            nombre_sug = f"vcard_{nom}_{ape}"
        elif tipo_data == "💬 Mensaje WhatsApp":
            num = st.text_input("Número con código de país (ej. 34612345678):", value="34612345678")
            msg = st.text_area("Mensaje inicial:", value="¡Hola! Me gustaría más información.")
            payload_final = f"https://wa.me/{re.sub(r'[^0-9]', '', num)}?text={urllib.parse.quote(msg)}"
            nombre_sug = f"whatsapp_{num}"
        elif tipo_data == "✉️ Correo Electrónico":
            dest = st.text_input("Destinatario:", value="contacto@empresa.com")
            asunt = st.text_input("Asunto:", value="Consulta")
            body = st.text_area("Cuerpo del mensaje:", value="Hola...")
            payload_final = f"mailto:{dest}?subject={urllib.parse.quote(asunt)}&body={urllib.parse.quote(body)}"
            nombre_sug = f"email_{dest.split('@')[0]}"

        st.subheader("2. 🎨 Estilo Visual & Módulos")
        est_modulo = st.selectbox(
            "Forma de los Módulos:",
            ["Rounded (Esquinas redondeadas)", "Square (Cuadrados clásicos)", "Circle (Puntos circulares)", "Gapped (Cuadrados espaciados)", "Vertical Bars", "Horizontal Bars"],
            index=0,
        )
        drawer_key = {
            "Rounded (Esquinas redondeadas)": "rounded",
            "Square (Cuadrados clásicos)": "square",
            "Circle (Puntos circulares)": "circle",
            "Gapped (Cuadrados espaciados)": "gapped",
            "Vertical Bars": "vertical_bars",
            "Horizontal Bars": "horizontal_bars",
        }[est_modulo]

        est_ojo = st.selectbox("Estilo de las Esquinas (Ojos):", ["Rounded", "Circle", "Square"], index=0)
        eye_key = est_ojo.lower()

        modo_color = st.selectbox("Modo de Color:", ["Sólido", "Gradiente Radial", "Gradiente Horizontal", "Gradiente Vertical"], index=0)
        color_front = st.color_picker("Color Frontal / Primario:", value="#0D47A1")
        color_back = st.color_picker("Color de Fondo:", value="#FFFFFF")
        color_grad = color_front
        if modo_color != "Sólido":
            color_grad = st.color_picker("Color Secundario del Gradiente:", value="#00F0FF")

        st.subheader("3. 🖼️ Logotipo Central (Opcional)")
        logo_file = st.file_uploader("Subir imagen PNG o JPG para el centro:", type=["png", "jpg", "jpeg"])
        logo_ratio = st.slider("Tamaño relativo del logo:", min_value=15, max_value=30, value=23) / 100.0
        logo_badge = st.checkbox("Añadir fondo blanco redondeado detrás del logo", value=True)

        st.subheader("4. ⚙️ Geometría & Exportación")
        box_size = st.slider("Tamaño de caja (px por módulo):", min_value=6, max_value=24, value=12)
        border = st.slider("Margen de borde (quiet zone):", min_value=0, max_value=6, value=2)
        error_lvl = st.selectbox("Corrección de Errores:", ["H (30% - Máxima redundancia / Logos)", "Q (25% - Alta)", "M (15% - Estándar)", "L (7% - Ligero)"], index=0 if logo_file else 2)
        err_char = error_lvl[0]

    with col_der:
        st.subheader("👁️ Vista Previa en Tiempo Real")
        if not payload_final:
            st.warning("Ingrese un enlace o contenido en el panel izquierdo para generar la vista previa.")
        else:
            try:
                temp_logo_path = None
                if logo_file:
                    temp_logo_path = str(CARPETA_SALIDA / f"temp_logo_{logo_file.name}")
                    with open(temp_logo_path, "wb") as f:
                        f.write(logo_file.getbuffer())

                cfg = {
                    "payload": payload_final,
                    "tipo_payload": nombre_sug,
                    "drawer": drawer_key,
                    "eye": eye_key,
                    "mode": "solid" if modo_color == "Sólido" else ("radial" if modo_color == "Gradiente Radial" else ("horizontal" if modo_color == "Gradiente Horizontal" else "vertical")),
                    "front": color_front,
                    "back": color_back,
                    "grad": color_grad,
                    "error": "H" if logo_file else err_char,
                    "box_size": box_size,
                    "border": border,
                    "formato": "png",
                    "nombre_archivo": f"{nombre_sug}_preview.png",
                    "logo_path": temp_logo_path or "",
                    "logo_ratio": logo_ratio,
                    "logo_badge": logo_badge,
                }

                err_const = obtener_constante_error(cfg["error"])
                qr = qrcode.QRCode(version=None, error_correction=err_const, box_size=box_size, border=border)
                qr.add_data(payload_final)
                qr.make(fit=True)

                mod_drawer = obtener_drawer_modulo(cfg["drawer"])
                eye_drawer = obtener_drawer_ojos(cfg["eye"])
                c_mask = obtener_mascara_color(cfg["mode"], cfg["front"], cfg["back"], cfg["grad"])

                styled_img = qr.make_image(
                    image_factory=StyledPilImage,
                    module_drawer=mod_drawer,
                    eye_drawer=eye_drawer,
                    color_mask=c_mask,
                )
                pil_img = styled_img._img if hasattr(styled_img, "_img") else styled_img

                if temp_logo_path and os.path.isfile(temp_logo_path):
                    pil_img = incrustar_logo_en_qr(
                        pil_img,
                        logo_path=temp_logo_path,
                        logo_ratio=logo_ratio,
                        con_fondo_protector=logo_badge,
                    )

                st.image(pil_img, caption="Código QR renderizado con estilo", use_container_width=True)

                buf_png = io.BytesIO()
                pil_img.save(buf_png, format="PNG")
                png_bytes = buf_png.getvalue()

                buf_pdf = io.BytesIO()
                pil_img.convert("RGB").save(buf_pdf, format="PDF")
                pdf_bytes = buf_pdf.getvalue()

                st.download_button(
                    label="💾 Descargar en formato PNG (Alta Resolución)",
                    data=png_bytes,
                    file_name=f"{nombre_sug}.png",
                    mime="image/png",
                )
                st.download_button(
                    label="📄 Descargar en formato PDF (Listo para Imprimir)",
                    data=pdf_bytes,
                    file_name=f"{nombre_sug}.pdf",
                    mime="application/pdf",
                )

                if temp_logo_path and os.path.isfile(temp_logo_path):
                    try:
                        os.remove(temp_logo_path)
                    except Exception:
                        pass

            except Exception as e:
                st.error(f"Error al generar vista previa: {e}")


def main():
    if is_running_in_streamlit():
        run_streamlit_ui()
        return

    if len(sys.argv) > 1 and sys.argv[1].lower() in ("web", "--web", "-w"):
        lanzar_streamlit_desde_cli()
        return

    config_actual = {
        "payload": "",
        "tipo_payload": "link",
        "drawer": "rounded",
        "eye": "rounded",
        "mode": "solid",
        "front": "#000000",
        "back": "#FFFFFF",
        "grad": "#000000",
        "error": "M",
        "box_size": 12,
        "border": 2,
        "formato": "png",
        "nombre_archivo": "",
        "logo_path": "",
        "logo_ratio": 0.23,
        "logo_badge": True,
    }

    while True:
        limpiar_pantalla()
        print()
        print(f"  {CYAN}{NEGRITA}GENERADOR & ESTUDIO DE DISEÑO DE CÓDIGOS QR{RESET}")
        print(f"  {CYAN}{NEGRITA}Personalización Total: Módulos, Ojos, Gradientes y Logos{RESET}")
        print(f"  {CYAN}📁 Carpeta de salida:{RESET} {CARPETA_SALIDA}")
        print(f"  {AZUL}{'─' * 54}{RESET}")
        print(f"  {CYAN}{NEGRITA} 1{RESET}   Creador Rápido Estilizado (URL o Texto plano con Paleta){RESET}")
        print(f"  {CYAN}{NEGRITA} 2{RESET}   Asistente de Red Wi-Fi (Conexión automática para teléfonos){RESET}")
        print(f"  {CYAN}{NEGRITA} 3{RESET}   Asistente de Tarjeta de Contacto vCard (Guardar en agenda){RESET}")
        print(f"  {CYAN}{NEGRITA} 4{RESET}   Asistente de Enlace Directo a WhatsApp (Chat inmediato){RESET}")
        print(f"  {CYAN}{NEGRITA} 5{RESET}   Asistente de Correo Electrónico (Mailto con asunto y cuerpo){RESET}")
        print(f"  {CYAN}{NEGRITA} 6{RESET}   Estudio de Diseño Avanzado (Personalizar Todos los Parámetros){RESET}")
        print(f"  {CYAN}{NEGRITA} 7{RESET}   Galería de Presets Temáticos (Matrix, Cyberpunk, Royal Gold, etc.){RESET}")
        print(f"  {CYAN}{NEGRITA} 8{RESET}   Ver y Previsualizar Códigos QR Generados (Galería Local){RESET}")
        print(f"  {CYAN}{NEGRITA} 9{RESET}   Abrir Carpeta de Códigos QR en el Explorador{RESET}")
        print(f"  {CYAN}{NEGRITA}10{RESET}   Iniciar Estudio Gráfico Web en el Navegador (Streamlit){RESET}")
        print(f"  {CYAN}{NEGRITA} 0{RESET}   Salir del Programa{RESET}")
        print()

        opcion = input(f"{VERDE}{NEGRITA}Seleccione una opción (0-10): {RESET}").strip()

        if opcion == "1":
            creador_rapido_estilizado()

        elif opcion == "2":
            pay, sug = asistente_wifi()
            if pay:
                print(f"\n{CYAN}Estilo visual para el QR de Wi-Fi:{RESET}")
                print(f"  {VERDE}[1]{RESET} Modo Oscuro (#FFFFFF sobre #121212) con módulos redondeados")
                print(f"  {VERDE}[2]{RESET} Azul Tecnológico (#0D47A1 sobre #FFFFFF) con módulos redondeados")
                print(f"  {VERDE}[3]{RESET} Clásico estándar (Negro sobre Blanco)")
                c_sel = input(f"{VERDE}Seleccione estilo (1-3) [2]: {RESET}").strip() or "2"
                front = "#0D47A1" if c_sel == "2" else ("#FFFFFF" if c_sel == "1" else "#000000")
                back = "#121212" if c_sel == "1" else "#FFFFFF"

                cfg = {
                    "payload": pay,
                    "tipo_payload": "wifi",
                    "drawer": "rounded",
                    "eye": "rounded",
                    "mode": "solid",
                    "front": front,
                    "back": back,
                    "grad": front,
                    "error": "M",
                    "box_size": 12,
                    "border": 2,
                    "formato": "png",
                    "nombre_archivo": sug,
                }
                generar_qr_personalizado(cfg)
                input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "3":
            pay, sug = asistente_vcard()
            if pay:
                cfg = {
                    "payload": pay,
                    "tipo_payload": "vcard",
                    "drawer": "rounded",
                    "eye": "circle",
                    "mode": "vertical",
                    "front": "#0D47A1",
                    "back": "#FAFAFA",
                    "grad": "#1976D2",
                    "error": "Q",
                    "box_size": 12,
                    "border": 2,
                    "formato": "png",
                    "nombre_archivo": sug,
                }
                generar_qr_personalizado(cfg)
                input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "4":
            pay, sug = asistente_whatsapp()
            if pay:
                cfg = {
                    "payload": pay,
                    "tipo_payload": "whatsapp",
                    "drawer": "rounded",
                    "eye": "rounded",
                    "mode": "solid",
                    "front": "#25D366",
                    "back": "#121B22",
                    "grad": "#25D366",
                    "error": "M",
                    "box_size": 12,
                    "border": 2,
                    "formato": "png",
                    "nombre_archivo": sug,
                }
                generar_qr_personalizado(cfg)
                input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "5":
            pay, sug = asistente_email()
            if pay:
                cfg = {
                    "payload": pay,
                    "tipo_payload": "email",
                    "drawer": "rounded",
                    "eye": "square",
                    "mode": "solid",
                    "front": "#D44638",
                    "back": "#FFFFFF",
                    "grad": "#D44638",
                    "error": "M",
                    "box_size": 12,
                    "border": 2,
                    "formato": "png",
                    "nombre_archivo": sug,
                }
                generar_qr_personalizado(cfg)
                input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "6":
            estudio_diseno_avanzado(config_actual)

        elif opcion == "7":
            galeria_presets_tematicos(config_actual)

        elif opcion == "8":
            galeria_qrs_generados()

        elif opcion == "9":
            abrir_archivo_o_carpeta(CARPETA_SALIDA)

        elif opcion == "10":
            lanzar_streamlit_desde_cli()

        elif opcion in ("0", "q", "exit", "salir"):
            print(f"\n{CYAN}Saliendo del Generador de Códigos QR. ¡Hasta pronto!{RESET}\n")
            break
        else:
            print(f"\n{ROJO}[!] Opción no reconocida. Intente de nuevo.{RESET}")
            time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{AMARILLO}[*] Operación cancelada por el usuario.{RESET}\n")
        sys.exit(0)
