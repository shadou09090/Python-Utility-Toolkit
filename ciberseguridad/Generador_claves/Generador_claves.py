import json
import math
import os
import sys
import re
import secrets
import string
from datetime import datetime
from pathlib import Path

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

AMBIGUOS = set("0O1lI|`'\"")
SIMBOLOS_SEGUROS = "!@#$%^&*()-_=+[]{}.,;:?"

PALABRAS_BASE = [
    "abismo", "acero", "aguila", "aldea", "ancla", "arena", "astro", "bosque",
    "brisa", "bronce", "camino", "campo", "canon", "carta", "cauce", "cedro",
    "ceniza", "cielo", "cima", "clave", "cobre", "cometa", "coraza", "corona",
    "costa", "cristal", "cuarzo", "cumbre", "delta", "duna", "eclipse", "esfera",
    "espiga", "estrella", "faro", "flama", "flota", "forja", "fuego", "galaxia",
    "glaciar", "globo", "gruta", "halcon", "hielo", "hierro", "hoja", "isla",
    "jardin", "lago", "lanza", "lince", "llave", "lluvia", "loma", "luna",
    "mapa", "marea", "metal", "mira", "monte", "muro", "niebla", "nieve",
    "norte", "nube", "oasis", "oceano", "ola", "olivo", "orbita", "orilla",
    "pacto", "palma", "pardo", "paso", "piedra", "pino", "plata", "pluma",
    "polvo", "portal", "prado", "puente", "puerto", "pulso", "radar", "radio",
    "rama", "rayo", "reloj", "remolino", "ribera", "rio", "roble", "roca",
    "ronda", "rueda", "rumbo", "ruta", "sable", "salto", "selva", "senda",
    "sierra", "signo", "sombra", "surco", "taller", "techo", "templo", "tiempo",
    "tierra", "tigre", "torre", "trama", "trazo", "trebol", "trigo", "trono",
    "trueno", "tunel", "umbra", "valle", "vapor", "vela", "viento", "volcan",
    "zafiro", "zona",
]


def generar_contrasena(
    longitud: int = 16,
    usar_mayus: bool = True,
    usar_minus: bool = True,
    usar_numeros: bool = True,
    usar_simbolos: bool = True,
    evitar_ambiguos: bool = False,
) -> str:
    """Genera una contraseña criptográficamente segura usando secrets."""
    grupos = []
    if usar_mayus:
        grupos.append(string.ascii_uppercase)
    if usar_minus:
        grupos.append(string.ascii_lowercase)
    if usar_numeros:
        grupos.append(string.digits)
    if usar_simbolos:
        grupos.append(SIMBOLOS_SEGUROS)

    if not grupos:
        raise ValueError("Debe activar al menos un conjunto de caracteres.")

    if evitar_ambiguos:
        grupos = ["".join(c for c in g if c not in AMBIGUOS) for g in grupos]
        grupos = [g for g in grupos if g]
        if not grupos:
            raise ValueError("No quedaron caracteres disponibles al excluir ambiguos.")

    longitud = max(longitud, len(grupos))
    alfabeto = "".join(grupos)

    chars = [secrets.choice(g) for g in grupos]
    chars.extend(secrets.choice(alfabeto) for _ in range(longitud - len(chars)))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def generar_passphrase(num_palabras: int = 4, separador: str = "-", capitalizar: bool = True, con_numero: bool = True) -> str:
    """Genera una passphrase memorable con selección criptográfica."""
    num_palabras = max(2, min(num_palabras, 12))
    palabras = [secrets.choice(PALABRAS_BASE) for _ in range(num_palabras)]
    if capitalizar:
        palabras = [p.capitalize() for p in palabras]
    frase = separador.join(palabras)
    if con_numero:
        frase = f"{frase}{separador}{secrets.randbelow(900) + 100}"
    return frase


def _formatear_tiempo(segundos: float) -> str:
    if segundos < 1:
        return "instantáneo (< 1 s)"
    unidades = [
        ("siglo(s)", 60 * 60 * 24 * 365.25 * 100),
        ("año(s)", 60 * 60 * 24 * 365.25),
        ("día(s)", 60 * 60 * 24),
        ("hora(s)", 60 * 60),
        ("minuto(s)", 60),
        ("segundo(s)", 1),
    ]
    for nombre, divisor in unidades:
        if segundos >= divisor:
            valor = segundos / divisor
            if valor > 1e9:
                return f"> {valor:.2e} {nombre}"
            return f"{valor:.1f} {nombre}"
    return f"{segundos:.1f} s"


def auditar_contrasena(clave: str) -> dict:
    """Evalúa la entropía, nivel de fortaleza y debilidades comunes de una contraseña."""
    if not clave:
        raise ValueError("La contraseña no puede estar vacía.")

    pool = 0
    tiene_minus = any(c.islower() for c in clave)
    tiene_mayus = any(c.isupper() for c in clave)
    tiene_num = any(c.isdigit() for c in clave)
    tiene_sim = any(not c.isalnum() and not c.isspace() for c in clave)
    tiene_esp = any(c.isspace() for c in clave)

    if tiene_minus:
        pool += 26
    if tiene_mayus:
        pool += 26
    if tiene_num:
        pool += 10
    if tiene_sim:
        pool += 32
    if tiene_esp:
        pool += 1

    entropia = len(clave) * math.log2(pool) if pool > 0 else 0.0

    avisos = []
    if len(clave) < 8:
        avisos.append("Demasiado corta (se recomiendan al menos 12-16 caracteres).")
    elif len(clave) < 12:
        avisos.append("Longitud aceptable, pero 12+ caracteres ofrece mayor margen.")
    if sum([tiene_minus, tiene_mayus, tiene_num, tiene_sim]) < 3:
        avisos.append("Mezcle al menos 3 tipos: mayúsculas, minúsculas, números y símbolos.")
    if re.search(r"(.)\1\1", clave):
        avisos.append("Contiene caracteres repetidos consecutivos (ej. 'aaa' o '111').")
        entropia *= 0.85
    if re.search(r"(0123|1234|2345|3456|4567|5678|6789|abcd|bcde|qwerty|asdf|password|admin|clave)", clave.lower()):
        avisos.append("Contiene una secuencia o palabra muy común fácil de adivinar.")
        entropia *= 0.65

    if entropia < 28:
        nivel, color = "Muy débil", ROJO
    elif entropia < 45:
        nivel, color = "Débil", ROJO
    elif entropia < 60:
        nivel, color = "Moderada", AMARILLO
    elif entropia < 80:
        nivel, color = "Fuerte", VERDE
    else:
        nivel, color = "Muy fuerte", CYAN

    combinaciones = 2 ** min(entropia, 1000)
    return {
        "longitud": len(clave),
        "entropia_bits": round(entropia, 1),
        "nivel": nivel,
        "color": color,
        "tiempo_cpu": _formatear_tiempo(combinaciones / 1e6),
        "tiempo_gpu": _formatear_tiempo(combinaciones / 1e10),
        "avisos": avisos,
    }


def _leer_si_no(mensaje: str, defecto: bool = True) -> bool:
    sufijo = "(S/n)" if defecto else "(s/N)"
    resp = input(f"{CYAN}{mensaje} {sufijo}: {RESET}").strip().lower()
    if not resp:
        return defecto
    return resp in ("s", "si", "sí", "y", "yes")


def _leer_entero(mensaje: str, defecto: int, minimo: int, maximo: int) -> int:
    texto = input(f"{CYAN}{mensaje} [{defecto}]: {RESET}").strip()
    if not texto:
        return defecto
    if not texto.isdigit():
        print(f"{AMARILLO}[!] Valor inválido, usando {defecto}.{RESET}")
        return defecto
    val = int(texto)
    return max(minimo, min(val, maximo))


def exportar_lote(claves: list[str], directorio: Path):
    formato = input(f"\n{CYAN}¿Exportar lote? ([1] TXT, [2] JSON, Enter para omitir): {RESET}").strip()
    if formato not in ("1", "2"):
        return

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    try:
        if formato == "1":
            ruta = directorio / f"claves_{timestamp}.txt"
            with open(ruta, "w", encoding="utf-8") as f:
                f.write("\n".join(claves) + "\n")
        else:
            ruta = directorio / f"claves_{timestamp}.json"
            payload = {
                "fecha": datetime.now().isoformat(timespec="seconds"),
                "cantidad": len(claves),
                "claves": claves,
            }
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
        print(f"{VERDE}✓ Archivo guardado en:{RESET} {BLANCO}{ruta}{RESET}")
    except OSError as e:
        print(f"{ROJO}❌ Error al guardar el archivo: {e}{RESET}")


def main():
    carpeta_actual = Path(__file__).resolve().parent

    while True:
        print()
        print(f"  {CYAN}{NEGRITA}GENERADOR Y AUDITOR DE CONTRASEÑAS / PASSPHRASES{RESET}")
        print(f"  {CYAN}{NEGRITA} 1{RESET}   Generar contraseña segura personalizada (CSPRNG){RESET}")
        print(f"  {CYAN}{NEGRITA} 2{RESET}   Generar passphrase memorable (ej. Bosque-Nube-Torre-482){RESET}")
        print(f"  {CYAN}{NEGRITA} 3{RESET}   Auditar fortaleza y entropía de una contraseña{RESET}")
        print(f"  {CYAN}{NEGRITA} 4{RESET}   Generar lote de contraseñas y exportar (TXT / JSON){RESET}")
        print(f"  {CYAN}{NEGRITA} 0{RESET}   Salir del programa{RESET}")
        print()

        opcion = input(f"{VERDE}{NEGRITA}Seleccione una opción (0-4): {RESET}").strip()

        if opcion == "1":
            longitud = _leer_entero("Longitud de la contraseña (6-128)", 16, 6, 128)
            mayus = _leer_si_no("¿Incluir mayúsculas?", True)
            minus = _leer_si_no("¿Incluir minúsculas?", True)
            nums = _leer_si_no("¿Incluir números?", True)
            sims = _leer_si_no("¿Incluir símbolos?", True)
            no_amb = _leer_si_no("¿Evitar caracteres ambiguos (0, O, 1, l, I)?", False)
            try:
                clave = generar_contrasena(longitud, mayus, minus, nums, sims, no_amb)
                info = auditar_contrasena(clave)
                print(f"\n{VERDE}{NEGRITA}Contraseña generada:{RESET} {BLANCO}{NEGRITA}{clave}{RESET}")
                print(f"  {CYAN}Fortaleza:{RESET} {info['color']}{info['nivel']}{RESET} ({info['entropia_bits']} bits)")
            except ValueError as e:
                print(f"\n{ROJO}[!] {e}{RESET}")
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "2":
            palabras = _leer_entero("Cantidad de palabras (2-10)", 4, 2, 10)
            sep = input(f"{CYAN}Separador [-]: {RESET}").strip() or "-"
            cap = _leer_si_no("¿Capitalizar cada palabra?", True)
            num = _leer_si_no("¿Añadir número de 3 dígitos?", True)
            frase = generar_passphrase(palabras, sep, cap, num)
            info = auditar_contrasena(frase)
            print(f"\n{VERDE}{NEGRITA}Passphrase generada:{RESET} {BLANCO}{NEGRITA}{frase}{RESET}")
            print(f"  {CYAN}Fortaleza:{RESET} {info['color']}{info['nivel']}{RESET} ({info['entropia_bits']} bits)")
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "3":
            clave = input(f"\n{CYAN}Ingrese la contraseña a evaluar: {RESET}")
            try:
                info = auditar_contrasena(clave)
                print(f"\n{AZUL}{'─' * 64}{RESET}")
                print(f"  {CYAN}Longitud        :{RESET} {BLANCO}{info['longitud']} caracteres{RESET}")
                print(f"  {CYAN}Entropía estim. :{RESET} {BLANCO}{info['entropia_bits']} bits{RESET}")
                print(f"  {CYAN}Nivel           :{RESET} {info['color']}{NEGRITA}{info['nivel']}{RESET}")
                print(f"  {CYAN}Crackeo CPU 1M/s:{RESET} {AMARILLO}{info['tiempo_cpu']}{RESET}")
                print(f"  {CYAN}Crackeo GPU 10G :{RESET} {AMARILLO}{info['tiempo_gpu']}{RESET}")
                if info["avisos"]:
                    print(f"\n  {AMARILLO}{NEGRITA}Recomendaciones:{RESET}")
                    for aviso in info["avisos"]:
                        print(f"    {AMARILLO}- {aviso}{RESET}")
                else:
                    print(f"\n  {VERDE}✓ No se detectaron patrones débiles evidentes.{RESET}")
                print(f"{AZUL}{'─' * 64}{RESET}")
            except ValueError as e:
                print(f"\n{ROJO}[!] {e}{RESET}")
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "4":
            cantidad = _leer_entero("¿Cuántas contraseñas generar? (1-100)", 10, 1, 100)
            longitud = _leer_entero("Longitud de cada contraseña (8-128)", 16, 8, 128)
            no_amb = _leer_si_no("¿Evitar caracteres ambiguos?", False)
            claves = [generar_contrasena(longitud, evitar_ambiguos=no_amb) for _ in range(cantidad)]
            print(f"\n{CYAN}Lote generado ({cantidad}):{RESET}")
            for i, c in enumerate(claves, start=1):
                print(f"  {VERDE}[{i:02d}]{RESET} {BLANCO}{c}{RESET}")
            exportar_lote(claves, carpeta_actual)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion in ("0", "q", "exit", "salir"):
            print(f"\n{CYAN}Saliendo del generador de claves. ¡Hasta luego!{RESET}\n")
            break
        else:
            print(f"\n{ROJO}[!] Opción no válida. Intente de nuevo.{RESET}")


if __name__ == "__main__":
    main()
