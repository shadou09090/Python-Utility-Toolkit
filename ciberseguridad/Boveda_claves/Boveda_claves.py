import argparse
import base64
import ctypes
import getpass
import hashlib
import hmac
import json
import math
import os
import secrets
import shutil
import string
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

try:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
except ImportError:
    InvalidTag = Exception
    hashes = AESGCM = HKDF = PBKDF2HMAC = Scrypt = None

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

# Formato binario v3:
# [52B AAD: 8B MAGIC | 1B VER | 1B FLAGS | 4B SCRYPT_N | 1B SCRYPT_R | 1B SCRYPT_P | 8B VAULT_ID | 16B SALT | 12B NONCE]
# [4B FAILED_ATTEMPTS (mutable, fuera de AAD)]
# [N B CIPHERTEXT + 16B GCM TAG]
MAGIC_V1 = b"BOVEDAv1"
MAGIC_V2 = b"BOVEDAv2"
MAGIC_V3 = b"BOVEDAv3"
VERSION_V3 = 3

FLAG_KEYFILE = 0x01

SCRYPT_N = 16384  # 2^14 -> 16 MiB RAM (compatible con maxmem por defecto de OpenSSL)
SCRYPT_R = 8
SCRYPT_P = 2

HEADER_FMT_V1 = ">8sBI16s12s"
HEADER_SIZE_V1 = struct.calcsize(HEADER_FMT_V1)
HEADER_FMT_V2 = ">8sBI8sI16s12s"
HEADER_SIZE_V2 = struct.calcsize(HEADER_FMT_V2)

HEADER_FMT_V3_AAD = ">8sBBIBB8s16s12s"
HEADER_SIZE_V3_AAD = struct.calcsize(HEADER_FMT_V3_AAD)  # 52 bytes
HEADER_FMT_V3_FAILS = ">I"
HEADER_SIZE_V3 = HEADER_SIZE_V3_AAD + 4  # 56 bytes

MAX_INTENTOS_FALLIDOS = 10
BLOQUEO_TEMPORAL_SEG = 15 * 60
MAX_BLOQUEO_SEG = 30
TIEMPO_AUTOBLOQUEO_SEG = 300
CLIPBOARD_TTL_SEG = 25

BASE_DIR = Path(__file__).resolve().parent
RESPALDOS_DIR = BASE_DIR / "respaldos"
RUTA_BOVEDA_DEFAULT = BASE_DIR / "boveda_claves.bin"
RUTA_ESTADO_SEGURIDAD = BASE_DIR / ".boveda_estado.json"
RUTA_LOG_SEGURIDAD = BASE_DIR / "seguridad_log.jsonl"
RUTA_WORDLIST_EFF = BASE_DIR / "eff_large_wordlist.txt"

CATEGORIAS_SUGERIDAS = [
    "Redes sociales",
    "Correo",
    "Bancos / Finanzas",
    "Trabajo / Estudio",
    "Juegos",
    "Streaming",
    "Servidor / Dev",
    "Otro",
]

# Lista base integrada (128 palabras = 7 bits/palabra).
# Si colocas 'eff_large_wordlist.txt' junto al script, sube automáticamente a 12.92 bits/palabra.
WORDLIST_BASE = [
    "abismo", "acero", "aguila", "aldea", "alga", "altar", "ambar", "ancla",
    "antena", "arbol", "arena", "aroma", "astro", "atlas", "aurora", "aviso",
    "bahia", "balsa", "barco", "barro", "baston", "brisa", "bruma", "bujia",
    "cabina", "cacao", "cadena", "calma", "campo", "canal", "canela", "canoa",
    "canto", "carpa", "carta", "casco", "cedro", "celda", "ceniza", "cerro",
    "ciclo", "cima", "cinta", "clima", "cobre", "codigo", "colina", "cometa",
    "coral", "crater", "cresta", "cristal", "cuarzo", "cuenca", "cuerda", "cumbre",
    "daga", "danza", "delta", "diente", "dique", "disco", "domo", "duna",
    "eclipse", "eje", "enigma", "escudo", "esfera", "espiga", "estela", "etapa",
    "faro", "fibra", "flama", "flota", "foco", "fondo", "forja", "fosil",
    "franja", "frente", "fruto", "fuego", "fuente", "fuga", "galera", "gema",
    "giro", "globo", "grano", "grava", "gruta", "guia", "halcon", "hebra",
    "helice", "hierro", "hoja", "horno", "huella", "humo", "icono", "isla",
    "jade", "jarra", "jaula", "jinete", "junco", "karma", "lago", "lanza",
    "lapiz", "laser", "latido", "laurel", "lente", "lienzo", "lince", "linea",
    "llama", "llave", "loma", "lona", "lupa", "malla", "manto", "mapa",
]

_clipboard_timer: threading.Timer | None = None


@dataclass
class ClavesSesion:
    k_outer: bytes
    k_entries: bytes
    k_audit: bytes
    salt: bytes
    vault_id: bytes
    usa_keyfile: bool = False
    keyfile_path: Path | None = None


# ─────────────────────────── CRIPTOGRAFÍA CORE ───────────────────────────

def _verificar_dependencia() -> bool:
    if any(x is None for x in (AESGCM, HKDF, Scrypt, PBKDF2HMAC, hashes)):
        print(f"\n{ROJO}❌ Falta 'cryptography'. Instálala con: pip install cryptography{RESET}")
        return False
    return True


def _combinar_secreto_y_keyfile(password: str, keyfile_path: Path | None) -> bytes:
    pw_bytes = password.encode("utf-8")
    if keyfile_path is None:
        return pw_bytes
    if not keyfile_path.is_file():
        raise ValueError(f"Keyfile no encontrado: {keyfile_path}")
    h = hashlib.sha256()
    with open(keyfile_path, "rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return pw_bytes + b"\x00KEYFILE\x00" + h.digest()


def derivar_scrypt(material: bytes, salt: bytes, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> bytes:
    return Scrypt(salt=salt, length=32, n=n, r=r, p=p).derive(material)


def derivar_pbkdf2_legacy(password: str, salt: bytes, iteraciones: int) -> bytes:
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iteraciones).derive(
        password.encode("utf-8")
    )


def derivar_claves_sesion(
    password: str,
    salt: bytes,
    vault_id: bytes,
    keyfile_path: Path | None = None,
    n: int = SCRYPT_N,
    r: int = SCRYPT_R,
    p: int = SCRYPT_P,
) -> ClavesSesion:
    material = _combinar_secreto_y_keyfile(password, keyfile_path)
    ikm = derivar_scrypt(material, salt, n=n, r=r, p=p)

    def _hkdf(info: bytes) -> bytes:
        return HKDF(algorithm=hashes.SHA256(), length=32, salt=vault_id, info=info).derive(ikm)

    return ClavesSesion(
        k_outer=_hkdf(b"boveda-v3-outer"),
        k_entries=_hkdf(b"boveda-v3-entries"),
        k_audit=_hkdf(b"boveda-v3-audit"),
        salt=salt,
        vault_id=vault_id,
        usa_keyfile=keyfile_path is not None,
        keyfile_path=keyfile_path,
    )


def cifrar_bytes(datos: bytes, clave: bytes, aad: bytes | None = None) -> tuple[bytes, bytes]:
    nonce = os.urandom(12)
    ct = AESGCM(clave).encrypt(nonce, datos, aad)
    return nonce, ct


def descifrar_bytes(ciphertext: bytes, nonce: bytes, clave: bytes, aad: bytes | None = None) -> bytes:
    return AESGCM(clave).decrypt(nonce, ciphertext, aad)


def cifrar_campo_entrada(
    entry_id: str,
    password: str,
    k_entries: bytes,
    palabra_personalizada: str = "",
) -> dict:
    """
    Cifra la contraseña de una entrada con AES-256-GCM + AAD(entry_id).
    Solo crea segunda capa si el usuario define una palabra personalizada;
    sin oráculo SHA-256 separado (el tag de GCM ya autentica integridad).
    """
    aad = f"entry:{entry_id}".encode("utf-8")
    nonce_m, ct_m = cifrar_bytes(password.encode("utf-8"), k_entries, aad=aad)
    seg = {
        "v": 3,
        "nonce_maestro_b64": base64.b64encode(nonce_m).decode("ascii"),
        "ct_maestro_b64": base64.b64encode(ct_m).decode("ascii"),
    }
    if palabra_personalizada:
        salt_p = os.urandom(16)
        k_pal = derivar_scrypt(palabra_personalizada.encode("utf-8"), salt_p)
        nonce_p, ct_p = cifrar_bytes(password.encode("utf-8"), k_pal, aad=aad)
        seg.update({
            "salt_b64": base64.b64encode(salt_p).decode("ascii"),
            "nonce_palabra_b64": base64.b64encode(nonce_p).decode("ascii"),
            "ct_palabra_b64": base64.b64encode(ct_p).decode("ascii"),
            "scrypt_params": [SCRYPT_N, SCRYPT_R, SCRYPT_P],
        })
    return seg


def descifrar_con_maestra(entry_id: str, seguridad: dict, k_entries: bytes) -> str:
    nonce = base64.b64decode(seguridad["nonce_maestro_b64"])
    ct = base64.b64decode(seguridad["ct_maestro_b64"])
    aad = f"entry:{entry_id}".encode("utf-8") if seguridad.get("v", 2) >= 3 else None
    return descifrar_bytes(ct, nonce, k_entries, aad=aad).decode("utf-8")


def descifrar_con_palabra(entry_id: str, seguridad: dict, palabra: str) -> str:
    if "ct_palabra_b64" not in seguridad:
        raise ValueError("Esta entrada no tiene una palabra personalizada configurada.")
    salt = base64.b64decode(seguridad["salt_b64"])
    nonce = base64.b64decode(seguridad["nonce_palabra_b64"])
    ct = base64.b64decode(seguridad["ct_palabra_b64"])
    if seguridad.get("v", 2) >= 3:
        n, r, p = seguridad.get("scrypt_params", [SCRYPT_N, SCRYPT_R, SCRYPT_P])
        k_pal = derivar_scrypt(palabra.encode("utf-8"), salt, n=n, r=r, p=p)
        aad = f"entry:{entry_id}".encode("utf-8")
        return descifrar_bytes(ct, nonce, k_pal, aad=aad).decode("utf-8")
    # Compatibilidad legacy v1/v2
    iters = int(seguridad.get("iteraciones_palabra", 120_000))
    k_pal = derivar_pbkdf2_legacy(palabra, salt, iters)
    return descifrar_bytes(ct, nonce, k_pal, aad=None).decode("utf-8")


# ─────────────────────────── TOTP (RFC 6238) ───────────────────────────

def generar_totp(secret_b32: str, periodo: int = 30, digitos: int = 6) -> tuple[str, int]:
    limpio = "".join(secret_b32.strip().upper().split())
    pad = (-len(limpio)) % 8
    clave = base64.b32decode(limpio + "=" * pad, casefold=True)
    ahora = int(time.time())
    contador = ahora // periodo
    restante = periodo - (ahora % periodo)
    digest = hmac.new(clave, struct.pack(">Q", contador), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    num = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(num % (10 ** digitos)).zfill(digitos), restante


# ─────────────────────────── LOG ENCADENADO (HASH CHAIN) ───────────────────────────

def _ultimo_hash_log() -> str:
    if not RUTA_LOG_SEGURIDAD.exists():
        return "0" * 64
    try:
        lineas = RUTA_LOG_SEGURIDAD.read_text(encoding="utf-8").splitlines()
        for ln in reversed(lineas):
            if ln.strip():
                return json.loads(ln).get("chain_hash", "0" * 64)
    except (OSError, json.JSONDecodeError):
        pass
    return "0" * 64


def registrar_evento_seguridad(
    vault_id_hex: str,
    evento: str,
    detalle: str = "",
    k_audit: bytes | None = None,
):
    try:
        prev_hash = _ultimo_hash_log()
        cuerpo = {
            "fecha": datetime.now().isoformat(timespec="seconds"),
            "vault_id": vault_id_hex,
            "evento": evento,
            "detalle": detalle,
            "prev_hash": prev_hash,
        }
        canon = json.dumps(cuerpo, sort_keys=True, ensure_ascii=False).encode("utf-8")
        cuerpo["chain_hash"] = hashlib.sha256(canon).hexdigest()
        if k_audit is not None:
            cuerpo["hmac"] = hmac.new(k_audit, canon, hashlib.sha256).hexdigest()
        with open(RUTA_LOG_SEGURIDAD, "a", encoding="utf-8") as f:
            f.write(json.dumps(cuerpo, ensure_ascii=False) + "\n")
    except OSError:
        pass


def verificar_log_seguridad(k_audit: bytes | None = None) -> tuple[bool, list[str]]:
    if not RUTA_LOG_SEGURIDAD.exists():
        return True, ["No hay archivo de log aún."]
    errores: list[str] = []
    prev_esperado = "0" * 64
    for idx, ln in enumerate(RUTA_LOG_SEGURIDAD.read_text(encoding="utf-8").splitlines(), start=1):
        if not ln.strip():
            continue
        try:
            ev = json.loads(ln)
        except json.JSONDecodeError:
            errores.append(f"Línea {idx}: JSON corrupto.")
            continue
        if "chain_hash" not in ev:
            # Línea antigua formato v2 sin cadena
            continue
        if ev.get("prev_hash") != prev_esperado:
            errores.append(f"Línea {idx}: ruptura de cadena (evento borrado o reordenado).")
        cuerpo = {k: ev[k] for k in ("fecha", "vault_id", "evento", "detalle", "prev_hash") if k in ev}
        canon = json.dumps(cuerpo, sort_keys=True, ensure_ascii=False).encode("utf-8")
        if not hmac.compare_digest(hashlib.sha256(canon).hexdigest(), ev["chain_hash"]):
            errores.append(f"Línea {idx}: chain_hash alterado.")
        if k_audit is not None and "hmac" in ev:
            mac_esp = hmac.new(k_audit, canon, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(mac_esp, ev["hmac"]):
                errores.append(f"Línea {idx}: firma HMAC inválida (alteración detectada).")
        prev_esperado = ev["chain_hash"]
    return len(errores) == 0, errores


# ─────────────────────────── ALMACENAMIENTO BINARIO v1/v2/v3 ───────────────────────────

def _cargar_estado_seguridad() -> dict:
    if not RUTA_ESTADO_SEGURIDAD.exists():
        return {}
    try:
        return json.loads(RUTA_ESTADO_SEGURIDAD.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _guardar_estado_seguridad(estado: dict):
    try:
        tmp = RUTA_ESTADO_SEGURIDAD.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(estado, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(RUTA_ESTADO_SEGURIDAD)
    except OSError:
        pass


def _leer_cabecera_boveda(ruta: Path) -> dict:
    raw = ruta.read_bytes()
    if len(raw) >= HEADER_SIZE_V3 and raw[:8] == MAGIC_V3:
        aad = raw[:HEADER_SIZE_V3_AAD]
        magic, ver, flags, n, r, p, vid, salt, nonce = struct.unpack(HEADER_FMT_V3_AAD, aad)
        (fallos,) = struct.unpack(HEADER_FMT_V3_FAILS, raw[HEADER_SIZE_V3_AAD:HEADER_SIZE_V3])
        return {
            "version": ver,
            "flags": flags,
            "scrypt_n": n,
            "scrypt_r": r,
            "scrypt_p": p,
            "vault_id": vid,
            "salt": salt,
            "nonce": nonce,
            "fallos": fallos,
            "aad": aad,
            "ciphertext": raw[HEADER_SIZE_V3:],
        }
    if len(raw) >= HEADER_SIZE_V2 and raw[:8] == MAGIC_V2:
        _, ver, iters, vid, fallos, salt, nonce = struct.unpack(HEADER_FMT_V2, raw[:HEADER_SIZE_V2])
        return {
            "version": ver,
            "flags": 0,
            "iteraciones": iters,
            "vault_id": vid,
            "salt": salt,
            "nonce": nonce,
            "fallos": fallos,
            "aad": None,
            "ciphertext": raw[HEADER_SIZE_V2:],
        }
    if len(raw) >= HEADER_SIZE_V1 and raw[:8] == MAGIC_V1:
        _, ver, iters, salt, nonce = struct.unpack(HEADER_FMT_V1, raw[:HEADER_SIZE_V1])
        return {
            "version": ver,
            "flags": 0,
            "iteraciones": iters,
            "vault_id": hashlib.sha256(salt).digest()[:8],
            "salt": salt,
            "nonce": nonce,
            "fallos": 0,
            "aad": None,
            "ciphertext": raw[HEADER_SIZE_V1:],
        }
    raise ValueError("Archivo binario corrupto o formato desconocido.")


def obtener_fallos_y_bloqueo(ruta: Path) -> tuple[str, int, float, bool]:
    cab = _leer_cabecera_boveda(ruta)
    vid = cab["vault_id"].hex()
    estado = _cargar_estado_seguridad().get(vid, {})
    fallos = max(int(cab["fallos"]), int(estado.get("fallos", 0)))
    bloqueo_hasta = float(estado.get("bloqueo_hasta", 0.0))
    usa_keyfile = bool(cab["flags"] & FLAG_KEYFILE)
    return vid, fallos, bloqueo_hasta, usa_keyfile


def _actualizar_fallos_persistentes(ruta: Path, fallos: int, bloqueo_hasta: float = 0.0):
    cab = _leer_cabecera_boveda(ruta)
    vid = cab["vault_id"].hex()
    try:
        raw = bytearray(ruta.read_bytes())
        if cab["version"] == 3 and len(raw) >= HEADER_SIZE_V3:
            # Solo toca los 4 bytes mutables fuera del AAD
            raw[HEADER_SIZE_V3_AAD:HEADER_SIZE_V3] = struct.pack(HEADER_FMT_V3_FAILS, fallos)
            tmp = ruta.with_suffix(".bin.tmp")
            tmp.write_bytes(raw)
            tmp.replace(ruta)
    except OSError:
        pass

    estado = _cargar_estado_seguridad()
    estado[vid] = {
        "fallos": fallos,
        "bloqueo_hasta": bloqueo_hasta,
        "actualizado": datetime.now().isoformat(timespec="seconds"),
    }
    _guardar_estado_seguridad(estado)


def guardar_boveda_binaria(ruta: Path, datos: dict, claves: ClavesSesion, fallos: int = 0):
    flags = FLAG_KEYFILE if claves.usa_keyfile else 0
    payload_dict = {k: v for k, v in datos.items() if not k.startswith("_")}
    payload = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
    nonce = os.urandom(12)
    aad = struct.pack(
        HEADER_FMT_V3_AAD,
        MAGIC_V3,
        VERSION_V3,
        flags,
        SCRYPT_N,
        SCRYPT_R,
        SCRYPT_P,
        claves.vault_id,
        claves.salt,
        nonce,
    )
    ciphertext = AESGCM(claves.k_outer).encrypt(nonce, payload, aad)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".bin.tmp")
    with open(tmp, "wb") as f:
        f.write(aad)
        f.write(struct.pack(HEADER_FMT_V3_FAILS, fallos))
        f.write(ciphertext)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(ruta)


def cargar_boveda_binaria(
    ruta: Path,
    password_maestra: str,
    keyfile_path: Path | None = None,
) -> tuple[dict, ClavesSesion, bool]:
    """Devuelve (datos, claves_sesion, requiere_migracion_v3)."""
    cab = _leer_cabecera_boveda(ruta)
    if cab["version"] == 3:
        if bool(cab["flags"] & FLAG_KEYFILE) and keyfile_path is None:
            raise ValueError("Esta bóveda requiere su Keyfile para abrirse.")
        claves = derivar_claves_sesion(
            password_maestra,
            cab["salt"],
            cab["vault_id"],
            keyfile_path=keyfile_path if (cab["flags"] & FLAG_KEYFILE) else None,
            n=cab["scrypt_n"],
            r=cab["scrypt_r"],
            p=cab["scrypt_p"],
        )
        try:
            payload = descifrar_bytes(cab["ciphertext"], cab["nonce"], claves.k_outer, aad=cab["aad"])
        except InvalidTag as exc:
            raise ValueError("Contraseña maestra/Keyfile incorrectos o cabecera/archivo alterado.") from exc
        datos = json.loads(payload.decode("utf-8"))
        return datos, claves, False

    # Migración transparente desde v1 / v2 -> v3
    k_legacy = derivar_pbkdf2_legacy(password_maestra, cab["salt"], cab["iteraciones"])
    try:
        payload = descifrar_bytes(cab["ciphertext"], cab["nonce"], k_legacy, aad=None)
    except InvalidTag as exc:
        raise ValueError("Contraseña maestra incorrecta o archivo legacy alterado.") from exc
    datos = json.loads(payload.decode("utf-8"))
    nuevo_salt = os.urandom(16)
    claves = derivar_claves_sesion(password_maestra, nuevo_salt, cab["vault_id"])

    # Re-cifra cada entrada y su historial al esquema v3
    for ent in datos.get("entradas", []):
        eid = ent.setdefault("id", secrets.token_hex(4))
        pw = descifrar_con_maestra(eid, ent["seguridad"], k_legacy)
        seg_nueva = cifrar_campo_entrada(eid, pw, claves.k_entries)
        # Conserva la capa legacy de palabra personalizada si existía
        if ent.get("palabra_personalizada") and "ct_palabra_b64" in ent["seguridad"]:
            seg_nueva["v_palabra_legacy"] = True
            for k in ("salt_b64", "nonce_palabra_b64", "ct_palabra_b64", "iteraciones_palabra"):
                if k in ent["seguridad"]:
                    seg_nueva[k] = ent["seguridad"][k]
        ent["seguridad"] = seg_nueva
        for h in ent.get("historial") or []:
            pw_h = descifrar_con_maestra(eid, h["seguridad"], k_legacy)
            h["seguridad"] = cifrar_campo_entrada(eid, pw_h, claves.k_entries)

    return datos, claves, True


# ─────────────────────────── PORTAPAPELES SEGURO ───────────────────────────

def _copiar_windows_seguro(texto: str) -> bool:
    """Usa Win32 API para excluir la contraseña del historial de Windows (Win+V)."""
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        CF_UNICODETEXT = 13
        GMEM_MOVEABLE = 0x0002

        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalUnlock.restype = ctypes.c_int
        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        kernel32.GlobalFree.restype = ctypes.c_void_p

        user32.OpenClipboard.argtypes = [ctypes.c_void_p]
        user32.OpenClipboard.restype = ctypes.c_int
        user32.EmptyClipboard.argtypes = []
        user32.EmptyClipboard.restype = ctypes.c_int
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = ctypes.c_int
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p
        user32.RegisterClipboardFormatW.argtypes = [ctypes.c_wchar_p]
        user32.RegisterClipboardFormatW.restype = ctypes.c_uint

        def _put_bytes(fmt: int, data: bytes):
            h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not h:
                return
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                kernel32.GlobalFree(h)
                return
            ctypes.memmove(ptr, data, len(data))
            kernel32.GlobalUnlock(h)
            if not user32.SetClipboardData(fmt, h):
                kernel32.GlobalFree(h)

        if not user32.OpenClipboard(None):
            return False
        try:
            user32.EmptyClipboard()
            if texto:
                _put_bytes(CF_UNICODETEXT, (texto + "\x00").encode("utf-16le"))
                cero = struct.pack("<I", 0)
                for nombre_fmt in (
                    "ExcludeClipboardContentFromMonitorProcessing",
                    "CanIncludeInClipboardHistory",
                ):
                    fmt_id = user32.RegisterClipboardFormatW(nombre_fmt)
                    if fmt_id:
                        _put_bytes(fmt_id, cero)
            return True
        finally:
            user32.CloseClipboard()
    except Exception:
        return False


def _leer_portapapeles() -> str | None:
    try:
        if os.name == "nt":
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            user32.OpenClipboard.argtypes = [ctypes.c_void_p]
            user32.GetClipboardData.argtypes = [ctypes.c_uint]
            user32.GetClipboardData.restype = ctypes.c_void_p
            kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
            kernel32.GlobalLock.restype = ctypes.c_void_p
            kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
            if not user32.OpenClipboard(None):
                return None
            try:
                h = user32.GetClipboardData(13)
                if not h:
                    return ""
                ptr = kernel32.GlobalLock(h)
                if not ptr:
                    return None
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    kernel32.GlobalUnlock(h)
            finally:
                user32.CloseClipboard()
        elif sys.platform == "darwin":
            return subprocess.check_output(["pbpaste"], text=True)
        else:
            for cmd in (["xclip", "-selection", "clipboard", "-o"], ["xsel", "--clipboard", "--output"]):
                if shutil.which(cmd[0]):
                    return subprocess.check_output(cmd, text=True)
    except Exception:
        return None
    return None


def copiar_portapapeles(texto: str, auto_limpiar_seg: int = CLIPBOARD_TTL_SEG) -> bool:
    global _clipboard_timer
    ok = False
    try:
        if os.name == "nt":
            ok = _copiar_windows_seguro(texto)
            if not ok:
                subprocess.run(["clip"], input=texto.encode("utf-16le"), check=True)
                ok = True
        elif sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=texto.encode("utf-8"), check=True)
            ok = True
        else:
            for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
                if shutil.which(cmd[0]):
                    subprocess.run(cmd, input=texto.encode("utf-8"), check=True)
                    ok = True
                    break
    except Exception:
        ok = False

    if ok and texto and auto_limpiar_seg > 0:
        if _clipboard_timer is not None:
            _clipboard_timer.cancel()

        def _limpiar_si_igual():
            actual = _leer_portapapeles()
            if actual is None or actual == texto:
                limpiar_portapapeles()

        _clipboard_timer = threading.Timer(auto_limpiar_seg, _limpiar_si_igual)
        _clipboard_timer.daemon = True
        _clipboard_timer.start()
    return ok


def limpiar_portapapeles():
    copiar_portapapeles("", auto_limpiar_seg=0)


# ─────────────────────────── GENERADORES Y AUDITORÍA ───────────────────────────

def cargar_wordlist_diceware() -> list[str]:
    if RUTA_WORDLIST_EFF.is_file():
        palabras = []
        for ln in RUTA_WORDLIST_EFF.read_text(encoding="utf-8").splitlines():
            partes = ln.strip().split()
            if partes:
                palabras.append(partes[-1])
        if len(palabras) >= 1000:
            return palabras
    return WORDLIST_BASE


def generar_password_segura(longitud: int = 20, usar_simbolos: bool = True) -> str:
    simbolos = "!@#$%^&*()-_=+[]{}.,;:?"
    grupos = [string.ascii_uppercase, string.ascii_lowercase, string.digits]
    if usar_simbolos:
        grupos.append(simbolos)
    longitud = max(longitud, len(grupos))
    alfabeto = "".join(grupos)
    chars = [secrets.choice(g) for g in grupos]
    chars.extend(secrets.choice(alfabeto) for _ in range(longitud - len(chars)))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def generar_passphrase_diceware(num_palabras: int = 6, separador: str = "-") -> tuple[str, float]:
    lista = cargar_wordlist_diceware()
    elegidas = [secrets.choice(lista) for _ in range(num_palabras)]
    bits = num_palabras * math.log2(len(lista))
    return separador.join(elegidas), bits


def estimar_entropia_bits(password: str) -> float:
    if not password:
        return 0.0
    pool = 0
    if any(c.islower() for c in password):
        pool += 26
    if any(c.isupper() for c in password):
        pool += 26
    if any(c.isdigit() for c in password):
        pool += 10
    if any(not c.isalnum() for c in password):
        pool += 32
    pool = max(pool, 1)

    # Penaliza repeticiones y secuencias simples
    unicos = len(set(password))
    penalizacion_rep = unicos / len(password)
    secuencias = sum(
        1 for i in range(len(password) - 2)
        if ord(password[i + 1]) - ord(password[i]) == ord(password[i + 2]) - ord(password[i + 1])
        and abs(ord(password[i + 1]) - ord(password[i])) <= 1
    )
    longitud_efectiva = max(1.0, (len(password) - secuencias * 0.75) * (0.5 + 0.5 * penalizacion_rep))
    return round(longitud_efectiva * math.log2(pool), 1)


def verificar_hibp(password: str, timeout: float = 5.0) -> int | None:
    """Consulta Have I Been Pwned mediante k-Anonymity (solo envía 5 chars del SHA-1)."""
    sha1_hex = hashlib.sha1(password.encode("utf-8")).hexdigest().upper()
    prefijo, sufijo = sha1_hex[:5], sha1_hex[5:]
    req = urllib.request.Request(
        f"https://api.pwnedpasswords.com/range/{prefijo}",
        headers={"User-Agent": "BovedaBinaria-v3", "Add-Padding": "true"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            for linea in resp.read().decode("ascii").splitlines():
                h, _, conteo = linea.partition(":")
                if h == sufijo:
                    return int(conteo)
        return 0
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


# ─────────────────────────── UTILIDADES UI CLI ───────────────────────────

def pedir_secreto(prompt: str, ocultar: bool = True) -> str:
    en_pycharm = "PYCHARM_HOSTED" in os.environ
    es_tty = bool(sys.stdin and sys.stdin.isatty())
    if ocultar and es_tty and not en_pycharm:
        try:
            sys.stdout.flush()
            return getpass.getpass(prompt)
        except Exception:
            pass
    print(prompt, end="", flush=True)
    return input()


def seleccionar_categoria() -> str:
    print(f"\n{CYAN}Categorías sugeridas:{RESET}")
    for i, cat in enumerate(CATEGORIAS_SUGERIDAS, start=1):
        print(f"  {VERDE}[{i}]{RESET} {BLANCO}{cat}{RESET}")
    eleccion = input(f"{CYAN}Número o categoría personalizada: {RESET}").strip()
    if eleccion.isdigit() and 1 <= int(eleccion) <= len(CATEGORIAS_SUGERIDAS):
        return CATEGORIAS_SUGERIDAS[int(eleccion) - 1]
    return eleccion or "Otro"


def _imprimir_entrada_resumen(entrada: dict, idx: int):
    estrella = f"{AMARILLO}★{RESET} " if entrada.get("favorito") else ""
    totp_badge = f" {VERDE}[2FA]{RESET}" if entrada.get("totp_seguridad") else ""
    tags = entrada.get("tags") or []
    tags_str = f" | {CYAN}#{', #'.join(tags)}{RESET}" if tags else ""
    print(
        f"  {VERDE}[{idx:02d}]{RESET} {estrella}{BLANCO}{NEGRITA}{entrada['nombre']}{RESET}{totp_badge} "
        f"| {MAGENTA}{entrada['categoria']}{RESET} "
        f"| {CYAN}{entrada.get('link') or '—'}{RESET}{tags_str}"
    )


def _imprimir_entrada_completa(entrada: dict, password_clara: str, k_entries: bytes):
    tags = ", ".join(entrada.get("tags") or []) or "—"
    fav = f"{AMARILLO}Sí ★{RESET}" if entrada.get("favorito") else "No"
    bits = estimar_entropia_bits(password_clara)
    color_bits = VERDE if bits >= 65 else (AMARILLO if bits >= 45 else ROJO)

    print(f"\n{AZUL}{'─' * 74}{RESET}")
    print(f"  {CYAN}ID          :{RESET} {entrada['id']}   {CYAN}Favorito:{RESET} {fav}")
    print(f"  {CYAN}Servicio    :{RESET} {BLANCO}{NEGRITA}{entrada['nombre']}{RESET}")
    print(f"  {CYAN}Categoría   :{RESET} {MAGENTA}{entrada['categoria']}{RESET}")
    print(f"  {CYAN}Etiquetas   :{RESET} {BLANCO}{tags}{RESET}")
    print(f"  {CYAN}Link / URL  :{RESET} {BLANCO}{entrada.get('link') or '—'}{RESET}")
    print(f"  {CYAN}Usuario     :{RESET} {BLANCO}{entrada.get('usuario') or '—'}{RESET}")
    print(f"  {CYAN}Contraseña  :{RESET} {VERDE}{NEGRITA}{password_clara}{RESET} ({color_bits}{bits} bits{RESET})")
    if entrada.get("totp_seguridad"):
        try:
            sec = descifrar_con_maestra(entrada["id"] + ":totp", entrada["totp_seguridad"], k_entries)
            cod, rest = generar_totp(sec)
            print(f"  {CYAN}TOTP (2FA)  :{RESET} {AMARILLO}{NEGRITA}{cod[:3]} {cod[3:]}{RESET} (expira en {rest}s)")
        except Exception:
            print(f"  {CYAN}TOTP (2FA)  :{RESET} {ROJO}<error leyendo secreto TOTP>{RESET}")
    print(f"  {CYAN}Palabra cap.:{RESET} {BLANCO}{'Personalizada' if entrada.get('palabra_personalizada') else 'Solo clave maestra'}{RESET}")
    print(f"  {CYAN}Historial   :{RESET} {BLANCO}{len(entrada.get('historial') or [])} clave(s) anterior(es){RESET}")
    print(f"  {CYAN}Notas       :{RESET} {BLANCO}{entrada.get('notas') or '—'}{RESET}")
    print(f"  {CYAN}Actualizada :{RESET} {entrada.get('actualizado', '—')}")
    print(f"{AZUL}{'─' * 74}{RESET}")


# ─────────────────────────── OPERACIONES CRUD ───────────────────────────

def agregar_entrada(datos: dict, claves: ClavesSesion) -> bool:
    print(f"\n{CYAN}{NEGRITA}➕ NUEVA ENTRADA{RESET}")
    categoria = seleccionar_categoria()
    nombre = input(f"{CYAN}Nombre del servicio (obligatorio): {RESET}").strip()
    if not nombre:
        print(f"{ROJO}[!] El nombre no puede estar vacío.{RESET}")
        return False

    link = input(f"{CYAN}Link / URL (opcional): {RESET}").strip()
    usuario = input(f"{CYAN}Usuario o correo (opcional): {RESET}").strip()

    print(f"  {VERDE}[1]{RESET} Generar contraseña aleatoria   {CYAN}[2]{RESET} Generar passphrase Diceware   {AMARILLO}[3]{RESET} Escribir manual")
    modo_pw = input(f"{CYAN}Opción [1]: {RESET}").strip() or "1"
    if modo_pw == "1":
        long_str = input(f"{CYAN}Longitud [20]: {RESET}").strip()
        longitud = int(long_str) if long_str.isdigit() and 8 <= int(long_str) <= 128 else 20
        password = generar_password_segura(longitud)
        print(f"{VERDE}Generada:{RESET} {BLANCO}{NEGRITA}{password}{RESET} ({estimar_entropia_bits(password)} bits)")
    elif modo_pw == "2":
        n_str = input(f"{CYAN}Número de palabras [6]: {RESET}").strip()
        n_pal = int(n_str) if n_str.isdigit() and 4 <= int(n_str) <= 12 else 6
        password, bits = generar_passphrase_diceware(n_pal)
        print(f"{VERDE}Passphrase:{RESET} {BLANCO}{NEGRITA}{password}{RESET} ({bits:.1f} bits)")
    else:
        password = pedir_secreto(f"{CYAN}Contraseña: {RESET}", ocultar=True)
        if not password:
            return False

    totp_b32 = input(f"{CYAN}Secreto TOTP Base32 para 2FA (opcional, Enter para omitir): {RESET}").strip()
    notas = input(f"{CYAN}Notas (opcional): {RESET}").strip()
    tags_raw = input(f"{CYAN}Etiquetas separadas por coma (opcional): {RESET}").strip()
    tags = [t.strip() for t in tags_raw.split(",") if t.strip()]
    favorito = input(f"{CYAN}¿Favorita? (s/N): {RESET}").strip().lower() in ("s", "si", "sí")
    palabra_custom = pedir_secreto(
        f"{AMARILLO}Palabra de desbloqueo individual opcional (Enter para omitir): {RESET}",
        ocultar=True,
    ).strip()

    eid = secrets.token_hex(4)
    seg = cifrar_campo_entrada(eid, password, claves.k_entries, palabra_custom)
    totp_seg = None
    if totp_b32:
        try:
            generar_totp(totp_b32)  # valida Base32 antes de guardar
            totp_seg = cifrar_campo_entrada(eid + ":totp", totp_b32, claves.k_entries)
        except Exception:
            print(f"{AMARILLO}[!] Secreto TOTP Base32 inválido; se guardará sin 2FA.{RESET}")

    ahora = datetime.now().isoformat(timespec="seconds")
    datos["entradas"].append({
        "id": eid,
        "categoria": categoria,
        "nombre": nombre,
        "link": link,
        "usuario": usuario,
        "notas": notas,
        "tags": tags,
        "favorito": favorito,
        "historial": [],
        "palabra_personalizada": bool(palabra_custom),
        "seguridad": seg,
        "totp_seguridad": totp_seg,
        "creado": ahora,
        "actualizado": ahora,
    })
    print(f"\n{VERDE}✓ Entrada '{nombre}' cifrada con AES-256-GCM + AAD.{RESET}")
    return True


def filtrar_entradas(entradas: list[dict], consulta: str) -> list[dict]:
    """Busca solo en los campos de identificación, sin descifrar secretos."""
    palabras = consulta.casefold().split()
    resultados = []
    for entrada in entradas:
        campos = [entrada.get(campo) or "" for campo in ("nombre", "usuario", "categoria", "link")]
        campos.extend(entrada.get("tags") or [])
        if entrada.get("favorito"):
            campos.append("★")
        if entrada.get("totp_seguridad"):
            campos.append("2fa")
        texto = " ".join(campos).casefold()
        if all(palabra in texto for palabra in palabras):
            resultados.append(entrada)
    return sorted(resultados, key=lambda e: (not e.get("favorito"), e["nombre"].casefold()))


def seleccionar_entrada(entradas: list[dict], accion: str) -> dict | None:
    if not entradas:
        print(f"  {AMARILLO}La bóveda está vacía.{RESET}")
        return None
    visibles = filtrar_entradas(entradas, "")
    while True:
        print(f"\n  {CYAN}{NEGRITA}{accion}   ·   {len(visibles)} de {len(entradas)}{RESET}")
        for indice, entrada in enumerate(visibles, 1):
            _imprimir_entrada_resumen(entrada, indice)
        print("  Busca por servicio, usuario, categoría o etiqueta. Usa ★ para favoritos y 2fa para códigos.")
        seleccion = input(f"  {CYAN}Número, filtro, / para ver todo o Enter para volver: {RESET}").strip()
        if not seleccion:
            return None
        if seleccion.isdecimal() and len(seleccion) <= 9:
            numero = int(seleccion)
            if 1 <= numero <= len(visibles):
                return visibles[numero - 1]
            print(f"  {AMARILLO}Elige un número de la lista.{RESET}")
            continue
        visibles = filtrar_entradas(entradas, seleccion.removeprefix("/"))


def ver_entrada_especifica(datos: dict, claves: ClavesSesion):
    ent = seleccionar_entrada(datos["entradas"], "Consultar cuenta")
    if ent is None:
        return

    modo = "1"
    if ent.get("palabra_personalizada"):
        print(f"  {VERDE}[1]{RESET} Sesión maestra   {AMARILLO}[2]{RESET} Palabra personalizada")
        modo = input(f"{CYAN}Método [1]: {RESET}").strip() or "1"

    try:
        if modo == "2":
            pal = pedir_secreto(f"{AMARILLO}Palabra personalizada: {RESET}", ocultar=True)
            pw = descifrar_con_palabra(ent["id"], ent["seguridad"], pal)
        else:
            pw = descifrar_con_maestra(ent["id"], ent["seguridad"], claves.k_entries)
    except (InvalidTag, ValueError) as e:
        print(f"{ROJO}❌ Error de descifrado: {e}{RESET}")
        return

    _imprimir_entrada_completa(ent, pw, claves.k_entries)
    if input(f"{CYAN}¿Copiar contraseña al portapapeles ({CLIPBOARD_TTL_SEG}s)? (s/N): {RESET}").strip().lower() in ("s", "si", "sí"):
        if copiar_portapapeles(pw):
            print(f"{VERDE}✓ Copiada (se borrará en {CLIPBOARD_TTL_SEG}s y excluida de Win+V).{RESET}")

    if ent.get("totp_seguridad"):
        if input(f"{CYAN}¿Copiar código TOTP actual al portapapeles? (s/N): {RESET}").strip().lower() in ("s", "si", "sí"):
            sec = descifrar_con_maestra(ent["id"] + ":totp", ent["totp_seguridad"], claves.k_entries)
            cod, rest = generar_totp(sec)
            copiar_portapapeles(cod, auto_limpiar_seg=rest)
            print(f"{VERDE}✓ Código {cod} copiado (válido {rest}s).{RESET}")

    url = ent.get("link", "").strip()
    if url.startswith(("http://", "https://")):
        if input(f"{CYAN}¿Abrir '{url}'? (s/N): {RESET}").strip().lower() in ("s", "si", "sí"):
            webbrowser.open(url)


def editar_entrada(datos: dict, claves: ClavesSesion) -> bool:
    ent = seleccionar_entrada(datos["entradas"], "Editar cuenta")
    if ent is None:
        return False

    for campo, etiqueta in (
        ("nombre", "Servicio"),
        ("categoria", "Categoría"),
        ("link", "Link"),
        ("usuario", "Usuario"),
        ("notas", "Notas"),
    ):
        val = input(f"{CYAN}{etiqueta} [{ent.get(campo) or '—'}]: {RESET}").strip()
        if val:
            ent[campo] = val

    etiquetas = input(f"{CYAN}Etiquetas [{', '.join(ent.get('tags') or [])}] (coma para separar, - para vaciar): {RESET}").strip()
    if etiquetas:
        ent["tags"] = [] if etiquetas == "-" else list(dict.fromkeys(t.strip() for t in etiquetas.split(",") if t.strip()))
    estado = "sí" if ent.get("favorito") else "no"
    favorito = input(f"{CYAN}¿Favorita? [{estado}] (s/n, Enter conserva): {RESET}").strip().casefold()
    if favorito in ("s", "si", "sí", "n", "no"):
        ent["favorito"] = favorito.startswith("s")

    if input(f"{CYAN}¿Cambiar contraseña? (s/N): {RESET}").strip().lower() in ("s", "si", "sí"):
        nueva_pw = pedir_secreto(f"{CYAN}Nueva contraseña: {RESET}", ocultar=True)
        if nueva_pw:
            hist = ent.setdefault("historial", [])
            hist.append({"fecha": ent.get("actualizado", ""), "seguridad": ent["seguridad"]})
            ent["historial"] = hist[-10:]
            pal = pedir_secreto(f"{AMARILLO}Palabra personalizada opcional (Enter para omitir): {RESET}", ocultar=True).strip()
            ent["seguridad"] = cifrar_campo_entrada(ent["id"], nueva_pw, claves.k_entries, pal)
            ent["palabra_personalizada"] = bool(pal)

    if input(f"{CYAN}¿Configurar/actualizar secreto TOTP (2FA)? (s/N): {RESET}").strip().lower() in ("s", "si", "sí"):
        sec = pedir_secreto(f"{CYAN}Secreto Base32 (vacío para eliminar 2FA): {RESET}", ocultar=True).strip()
        if not sec:
            ent["totp_seguridad"] = None
        else:
            try:
                generar_totp(sec)
                ent["totp_seguridad"] = cifrar_campo_entrada(ent["id"] + ":totp", sec, claves.k_entries)
            except Exception:
                print(f"{ROJO}[!] Base32 inválido.{RESET}")

    ent["actualizado"] = datetime.now().isoformat(timespec="seconds")
    print(f"{VERDE}✓ Entrada actualizada.{RESET}")
    return True


def cambiar_password_maestra(datos: dict, claves_actuales: ClavesSesion) -> ClavesSesion | None:
    nueva = pedir_secreto(f"\n{CYAN}Nueva contraseña maestra (mín. 8 chars): {RESET}", ocultar=True)
    if len(nueva) < 8:
        print(f"{ROJO}[!] Usa al menos 8 caracteres.{RESET}")
        return None
    if nueva != pedir_secreto(f"{CYAN}Confirme nueva contraseña maestra: {RESET}", ocultar=True):
        print(f"{ROJO}[!] No coinciden.{RESET}")
        return None

    nuevo_salt = os.urandom(16)
    nuevas_claves = derivar_claves_sesion(
        nueva,
        nuevo_salt,
        claves_actuales.vault_id,
        keyfile_path=claves_actuales.keyfile_path,
    )

    for ent in datos["entradas"]:
        eid = ent["id"]
        pw = descifrar_con_maestra(eid, ent["seguridad"], claves_actuales.k_entries)
        aad = f"entry:{eid}".encode("utf-8")
        nm, ctm = cifrar_bytes(pw.encode("utf-8"), nuevas_claves.k_entries, aad=aad)
        ent["seguridad"]["v"] = 3
        ent["seguridad"]["nonce_maestro_b64"] = base64.b64encode(nm).decode("ascii")
        ent["seguridad"]["ct_maestro_b64"] = base64.b64encode(ctm).decode("ascii")
        if ent.get("totp_seguridad"):
            sec = descifrar_con_maestra(eid + ":totp", ent["totp_seguridad"], claves_actuales.k_entries)
            ent["totp_seguridad"] = cifrar_campo_entrada(eid + ":totp", sec, nuevas_claves.k_entries)
        for h in ent.get("historial") or []:
            pw_h = descifrar_con_maestra(eid, h["seguridad"], claves_actuales.k_entries)
            h["seguridad"] = cifrar_campo_entrada(eid, pw_h, nuevas_claves.k_entries)

    print(f"{VERDE}✓ Clave maestra rotada y todas las entradas + 2FA + historial re-cifrados.{RESET}")
    return nuevas_claves


def resumen_y_auditoria(datos: dict, claves: ClavesSesion, consultar_hibp: bool = False):
    entradas = datos["entradas"]
    if not entradas:
        print(f"\n{AMARILLO}[!] Bóveda vacía.{RESET}")
        return

    passwords: list[str] = []
    debiles: list[str] = []
    filtradas: list[str] = []
    antiguas: list[str] = []
    ahora = datetime.now()

    for e in entradas:
        pw = descifrar_con_maestra(e["id"], e["seguridad"], claves.k_entries)
        passwords.append(pw)
        bits = estimar_entropia_bits(pw)
        if bits < 50:
            debiles.append(f"{e['nombre']} ({bits} bits)")
        if consultar_hibp:
            hits = verificar_hibp(pw)
            if hits and hits > 0:
                filtradas.append(f"{e['nombre']} ({hits:,} brechas)")
        try:
            dias = (ahora - datetime.fromisoformat(e.get("actualizado", ""))).days
            if dias > 90:
                antiguas.append(f"{e['nombre']} ({dias}d)")
        except ValueError:
            pass

    repetidas = {pw: c for pw, c in Counter(passwords).items() if c > 1}
    score = max(0, 100 - min(40, len(debiles) * 12) - min(35, sum(repetidas.values()) * 10) - min(25, len(filtradas) * 20))
    color_s = VERDE if score >= 80 else (AMARILLO if score >= 50 else ROJO)

    print(f"\n{CYAN}{NEGRITA}📊 AUDITORÍA DE SEGURIDAD{RESET}")
    print(f"{AZUL}{'─' * 64}{RESET}")
    print(f"  {CYAN}Puntuación       :{RESET} {color_s}{NEGRITA}{score}/100{RESET}")
    print(f"  {CYAN}Entradas totales :{RESET} {len(entradas)} (con 2FA: {sum(1 for e in entradas if e.get('totp_seguridad'))})")
    print(f"  {CYAN}Repetidas        :{RESET} {ROJO if repetidas else VERDE}{sum(repetidas.values())}{RESET}")
    print(f"  {CYAN}Baja entropía    :{RESET} {AMARILLO + ', '.join(debiles) if debiles else VERDE + 'Ninguna (<50 bits)'}{RESET}")
    print(f"  {CYAN}Antiguas (>90d)  :{RESET} {AMARILLO + ', '.join(antiguas) if antiguas else VERDE + 'Ninguna'}{RESET}")
    if consultar_hibp:
        print(f"  {CYAN}Brechas HIBP     :{RESET} {ROJO + ', '.join(filtradas) if filtradas else VERDE + '0 comprometidas'}{RESET}")
    print(f"{AZUL}{'─' * 64}{RESET}")


# ─────────────────────────── EXPORT / IMPORT PORTABLE ───────────────────────────

def exportar_json_portable(datos: dict, claves: ClavesSesion):
    RESPALDOS_DIR.mkdir(parents=True, exist_ok=True)
    pw_exp = pedir_secreto(f"{CYAN}Contraseña para cifrar el archivo exportado: {RESET}", ocultar=True)
    if len(pw_exp) < 6:
        print(f"{ROJO}[!] Usa al menos 6 caracteres para la contraseña de exportación.{RESET}")
        return
    if pw_exp != pedir_secreto(f"{CYAN}Confirme contraseña de exportación: {RESET}", ocultar=True):
        print(f"{ROJO}[!] No coinciden.{RESET}")
        return

    plano = []
    for e in datos["entradas"]:
        pw = descifrar_con_maestra(e["id"], e["seguridad"], claves.k_entries)
        totp = descifrar_con_maestra(e["id"] + ":totp", e["totp_seguridad"], claves.k_entries) if e.get("totp_seguridad") else ""
        plano.append({
            "nombre": e["nombre"],
            "categoria": e["categoria"],
            "link": e.get("link", ""),
            "usuario": e.get("usuario", ""),
            "password": pw,
            "totp_secret": totp,
            "notas": e.get("notas", ""),
            "tags": e.get("tags", []),
            "favorito": e.get("favorito", False),
        })

    salt = os.urandom(16)
    k_exp = derivar_scrypt(pw_exp.encode("utf-8"), salt)
    aad = b"BOVEDAv3_EXPORT_PORTABLE"
    nonce, ct = cifrar_bytes(json.dumps(plano, ensure_ascii=False).encode("utf-8"), k_exp, aad=aad)
    destino = RESPALDOS_DIR / f"export_portable_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    destino.write_text(
        json.dumps({
            "formato": "BOVEDAv3_EXPORT_PORTABLE",
            "kdf": "scrypt",
            "params": [SCRYPT_N, SCRYPT_R, SCRYPT_P],
            "salt_b64": base64.b64encode(salt).decode("ascii"),
            "nonce_b64": base64.b64encode(nonce).decode("ascii"),
            "ciphertext_b64": base64.b64encode(ct).decode("ascii"),
        }, indent=2),
        encoding="utf-8",
    )
    print(f"{VERDE}✓ Exportación portable cifrada guardada en:{RESET} {destino}")


def importar_json_portable(ruta_boveda: Path, datos: dict, claves: ClavesSesion):
    ruta = Path(input(f"{CYAN}Ruta del JSON portable: {RESET}").strip().strip('"').strip("'")).expanduser()
    if not ruta.is_file():
        print(f"{ROJO}[!] Archivo no encontrado.{RESET}")
        return
    try:
        paquete = json.loads(ruta.read_text(encoding="utf-8"))
        if paquete.get("formato") != "BOVEDAv3_EXPORT_PORTABLE":
            raise ValueError("Solo se admite BOVEDAv3_EXPORT_PORTABLE.")
        pw_exp = pedir_secreto(f"{CYAN}Contraseña del archivo exportado: {RESET}", ocultar=True)
        n, r, p = paquete["params"]
        k_exp = derivar_scrypt(pw_exp.encode("utf-8"), base64.b64decode(paquete["salt_b64"]), n=n, r=r, p=p)
        plano = json.loads(
            descifrar_bytes(
                base64.b64decode(paquete["ciphertext_b64"]),
                base64.b64decode(paquete["nonce_b64"]),
                k_exp,
                aad=b"BOVEDAv3_EXPORT_PORTABLE",
            ).decode("utf-8")
        )
        ahora = datetime.now().isoformat(timespec="seconds")
        for item in plano:
            eid = secrets.token_hex(4)
            totp_seg = (
                cifrar_campo_entrada(eid + ":totp", item["totp_secret"], claves.k_entries)
                if item.get("totp_secret")
                else None
            )
            datos["entradas"].append({
                "id": eid,
                "categoria": item.get("categoria", "Otro"),
                "nombre": item["nombre"],
                "link": item.get("link", ""),
                "usuario": item.get("usuario", ""),
                "notas": item.get("notas", ""),
                "tags": item.get("tags", []),
                "favorito": bool(item.get("favorito", False)),
                "historial": [],
                "palabra_personalizada": False,
                "seguridad": cifrar_campo_entrada(eid, item["password"], claves.k_entries),
                "totp_seguridad": totp_seg,
                "creado": ahora,
                "actualizado": ahora,
            })
        guardar_boveda_binaria(ruta_boveda, datos, claves)
        print(f"{VERDE}✓ {len(plano)} entrada(s) importadas y re-cifradas con la clave de esta bóveda.{RESET}")
    except (InvalidTag, KeyError, ValueError, json.JSONDecodeError) as e:
        print(f"{ROJO}❌ No se pudo importar: {e}{RESET}")


# ─────────────────────────── AUTENTICACIÓN Y SESIÓN ───────────────────────────

def _solicitar_desbloqueo(ruta_boveda: Path, keyfile_cli: Path | None = None, contexto: str = "APERTURA") -> tuple[dict, ClavesSesion] | None:
    try:
        vid, fallos, bloqueo_hasta, usa_keyfile = obtener_fallos_y_bloqueo(ruta_boveda)
    except ValueError as e:
        print(f"{ROJO}❌ {e}{RESET}")
        return None

    if fallos >= MAX_INTENTOS_FALLIDOS:
        restante = math.ceil(bloqueo_hasta - time.time())
        if restante > 0:
            print(f"{AMARILLO}Bóveda bloqueada temporalmente. Vuelve a intentarlo en {restante} s.{RESET}")
            return None
        # Al vencer la espera comienza una nueva serie de intentos.
        fallos = 0
        bloqueo_hasta = 0.0

    keyfile = keyfile_cli
    if usa_keyfile and keyfile is None:
        kf_str = input(f"{AMARILLO}Ruta del Keyfile requerido: {RESET}").strip().strip('"').strip("'")
        keyfile = Path(kf_str).expanduser()

    print(f"  {CYAN}{NEGRITA}Abrir bóveda{RESET}    ·    {ruta_boveda.name}")
    print(f"  Tras {MAX_INTENTOS_FALLIDOS} fallos se bloquea el acceso {BLOQUEO_TEMPORAL_SEG // 60} minutos. Se conserva el archivo.")
    while fallos < MAX_INTENTOS_FALLIDOS:
        restante = math.ceil(bloqueo_hasta - time.time())
        if restante > 0:
            print(f"{AMARILLO}⏳ Espera de seguridad: {restante}s...{RESET}", flush=True)
            time.sleep(restante)

        pw = pedir_secreto(f"{CYAN}Contraseña maestra ({MAX_INTENTOS_FALLIDOS - fallos}/{MAX_INTENTOS_FALLIDOS}): {RESET}", ocultar=True)
        try:
            datos, claves, migrar = cargar_boveda_binaria(ruta_boveda, pw, keyfile_path=keyfile)
            guardar_boveda_binaria(ruta_boveda, datos, claves, fallos=0)
            estado = _cargar_estado_seguridad()
            estado[vid] = {"fallos": 0, "bloqueo_hasta": 0.0, "actualizado": datetime.now().isoformat(timespec="seconds")}
            _guardar_estado_seguridad(estado)
            registrar_evento_seguridad(vid, f"{contexto}_EXITOSO", "Migrada a v3" if migrar else "", k_audit=claves.k_audit)
            if migrar:
                print(f"{VERDE}✓ Bóveda migrada automáticamente a formato v3 (Scrypt + HKDF + AAD).{RESET}")
            return datos, claves
        except ValueError as e:
            fallos += 1
            retraso = min(MAX_BLOQUEO_SEG, 2 ** max(0, fallos - 1)) if fallos >= 2 else 0
            if fallos >= MAX_INTENTOS_FALLIDOS:
                retraso = BLOQUEO_TEMPORAL_SEG
            bloqueo_hasta = time.time() + retraso if retraso > 0 else 0.0
            _actualizar_fallos_persistentes(ruta_boveda, fallos, bloqueo_hasta)
            registrar_evento_seguridad(vid, "INTENTO_FALLIDO", f"{contexto} {fallos}/{MAX_INTENTOS_FALLIDOS}")
            if fallos >= MAX_INTENTOS_FALLIDOS:
                registrar_evento_seguridad(vid, "BLOQUEO_TEMPORAL", f"{retraso}s")
                print(f"{AMARILLO}{NEGRITA}Bóveda conservada. Acceso bloqueado durante {retraso // 60} minutos.{RESET}")
                return None
            print(f"{ROJO}[!] {e}{RESET}")
    return None


def iniciar_o_abrir_boveda(ruta_boveda: Path, keyfile_cli: Path | None = None) -> tuple[dict, ClavesSesion] | None:
    if ruta_boveda.exists():
        return _solicitar_desbloqueo(ruta_boveda, keyfile_cli=keyfile_cli)

    print(f"\n{CYAN}{NEGRITA}✨ Creando nueva bóveda v3:{RESET} {ruta_boveda}")
    while True:
        pw1 = pedir_secreto(f"{CYAN}Contraseña maestra (mín. 8 chars): {RESET}", ocultar=True)
        if len(pw1) < 8:
            print(f"{ROJO}[!] Usa al menos 8 caracteres.{RESET}")
            continue
        if pw1 != pedir_secreto(f"{CYAN}Confirme contraseña maestra: {RESET}", ocultar=True):
            print(f"{ROJO}[!] No coinciden.{RESET}")
            continue
        break

    keyfile = keyfile_cli
    if keyfile is None and input(f"{CYAN}¿Vincular un Keyfile como 2FA local? (s/N): {RESET}").strip().lower() in ("s", "si", "sí"):
        kf_str = input(f"{CYAN}Ruta del archivo Keyfile (si no existe se generará uno de 64B): {RESET}").strip().strip('"')
        keyfile = Path(kf_str).expanduser()
        if not keyfile.exists():
            keyfile.write_bytes(os.urandom(64))
            print(f"{VERDE}✓ Keyfile aleatorio generado en {keyfile}. Guárdalo en una USB aparte.{RESET}")

    salt = os.urandom(16)
    vid = os.urandom(8)
    claves = derivar_claves_sesion(pw1, salt, vid, keyfile_path=keyfile)
    datos = {"creada": datetime.now().isoformat(timespec="seconds"), "entradas": []}
    guardar_boveda_binaria(ruta_boveda, datos, claves, fallos=0)
    registrar_evento_seguridad(vid.hex(), "BOVEDA_CREADA", "BOVEDAv3 Scrypt+HKDF+AAD", k_audit=claves.k_audit)
    print(f"{VERDE}✓ Bóveda v3 creada.{RESET}")
    return datos, claves


# ─────────────────────────── CLI DIRECTO Y MENÚ ───────────────────────────

def ejecutar_subcomando(args: argparse.Namespace) -> bool:
    if args.cmd == "gen":
        if args.words:
            pw, bits = generar_passphrase_diceware(args.words)
            print(f"{pw}  ({bits:.1f} bits)")
        else:
            pw = generar_password_segura(args.length)
            print(f"{pw}  ({estimar_entropia_bits(pw)} bits)")
        if args.copy and copiar_portapapeles(pw):
            print(f"{VERDE}✓ Copiada ({CLIPBOARD_TTL_SEG}s).{RESET}")
        return True

    ruta = Path(args.vault)
    keyfile = Path(args.keyfile) if args.keyfile else None
    sesion = _solicitar_desbloqueo(ruta, keyfile_cli=keyfile, contexto=f"CLI_{args.cmd.upper()}")
    if sesion is None:
        return True
    datos, claves = sesion

    if args.cmd in ("get", "totp"):
        q = args.query.lower()
        hits = [e for e in datos["entradas"] if q in e["nombre"].lower() or q in e.get("usuario", "").lower()]
        if not hits:
            print(f"{AMARILLO}[!] Sin coincidencias para '{args.query}'.{RESET}")
            return True
        ent = hits[0]
        if args.cmd == "get":
            pw = descifrar_con_maestra(ent["id"], ent["seguridad"], claves.k_entries)
            if args.copy:
                copiar_portapapeles(pw)
                print(f"{VERDE}✓ Contraseña de '{ent['nombre']}' copiada ({CLIPBOARD_TTL_SEG}s).{RESET}")
            else:
                _imprimir_entrada_completa(ent, pw, claves.k_entries)
        else:
            if not ent.get("totp_seguridad"):
                print(f"{AMARILLO}[!] '{ent['nombre']}' no tiene TOTP configurado.{RESET}")
                return True
            sec = descifrar_con_maestra(ent["id"] + ":totp", ent["totp_seguridad"], claves.k_entries)
            cod, rest = generar_totp(sec)
            print(f"{ent['nombre']} TOTP: {VERDE}{NEGRITA}{cod}{RESET} ({rest}s)")
            if args.copy:
                copiar_portapapeles(cod, auto_limpiar_seg=rest)
    elif args.cmd == "audit":
        resumen_y_auditoria(datos, claves, consultar_hibp=args.hibp)
    elif args.cmd == "verify-log":
        ok, errs = verificar_log_seguridad(claves.k_audit)
        print(f"{VERDE}✓ Cadena de auditoría íntegra.{RESET}" if ok else f"{ROJO}✗ Alteraciones detectadas:\n" + "\n".join(errs) + RESET)
    return True


def main():
    if not _verificar_dependencia():
        return

    parser = argparse.ArgumentParser(description="Bóveda Binaria v3 (Scrypt + HKDF + AES-256-GCM + TOTP)")
    parser.add_argument("--vault", default=str(RUTA_BOVEDA_DEFAULT), help="Ruta del archivo .bin")
    parser.add_argument("--keyfile", default=None, help="Ruta del Keyfile opcional")
    sub = parser.add_subparsers(dest="cmd")

    p_get = sub.add_parser("get", help="Obtener contraseña por nombre")
    p_get.add_argument("query")
    p_get.add_argument("--copy", action="store_true")

    p_totp = sub.add_parser("totp", help="Generar código 2FA TOTP")
    p_totp.add_argument("query")
    p_totp.add_argument("--copy", action="store_true")

    p_gen = sub.add_parser("gen", help="Generar contraseña o passphrase")
    p_gen.add_argument("--length", type=int, default=20)
    p_gen.add_argument("--words", type=int, default=0)
    p_gen.add_argument("--copy", action="store_true")

    p_aud = sub.add_parser("audit", help="Auditar entropía y brechas")
    p_aud.add_argument("--hibp", action="store_true", help="Verificar contra HIBP (k-Anonymity)")

    sub.add_parser("verify-log", help="Verificar integridad HMAC del log")

    args = parser.parse_args()
    if args.cmd:
        ejecutar_subcomando(args)
        return

    ruta_boveda = Path(args.vault)
    keyfile = Path(args.keyfile) if args.keyfile else None
    sesion = iniciar_o_abrir_boveda(ruta_boveda, keyfile_cli=keyfile)
    if sesion is None:
        return
    datos, claves = sesion
    del sesion
    ultima_actividad = time.monotonic()

    while True:
        print()
        print(f"  {CYAN}{NEGRITA}Bóveda de claves{RESET}    {AZUL}│{RESET}    {ruta_boveda.name}")
        print(f"  {len(datos['entradas'])} cuentas    ·    Keyfile {'activo' if claves.usa_keyfile else 'inactivo'}"
              f"    ·    Inactividad máxima en el menú {TIEMPO_AUTOBLOQUEO_SEG // 60} min")
        print(f"  {AZUL}{'─' * 58}{RESET}")
        print(f"  {CYAN}{NEGRITA}Cuentas                        Herramientas{RESET}")
        print("   1   Añadir cuenta             5   Auditoría y brechas")
        print("   2   Buscar, ver o copiar      6   Generar contraseña o frase")
        print("   3   Editar cuenta             7   Cambiar clave maestra")
        print("   4   Eliminar cuenta           8   Exportar o importar JSON")
        print("                                 9   Verificar registro")
        print(f"  {AZUL}{'─' * 58}{RESET}")
        print("   0   Bloquear y salir")

        op = input(f"\n{VERDE}Opción: {RESET}").strip()
        if op in ("0", "q", "salir"):
            datos.clear()
            del claves
            limpiar_portapapeles()
            print(f"{CYAN}Bóveda bloqueada.{RESET}")
            break

        # Autobloqueo real: borra referencias en RAM antes de pedir clave de nuevo
        if time.monotonic() - ultima_actividad >= TIEMPO_AUTOBLOQUEO_SEG:
            kf_tmp = claves.keyfile_path
            datos.clear()
            del claves
            limpiar_portapapeles()
            print(f"{AMARILLO}⏱️ Sesión purgada por inactividad. Re-autentica para continuar.{RESET}")
            nueva_ses = _solicitar_desbloqueo(ruta_boveda, keyfile_cli=kf_tmp, contexto="REANUDACION")
            if nueva_ses is None:
                break
            datos, claves = nueva_ses
            del nueva_ses
            ultima_actividad = time.monotonic()
            continue
        ultima_actividad = time.monotonic()

        if op == "1":
            if agregar_entrada(datos, claves):
                guardar_boveda_binaria(ruta_boveda, datos, claves)
        elif op == "2":
            ver_entrada_especifica(datos, claves)
        elif op == "3":
            if editar_entrada(datos, claves):
                guardar_boveda_binaria(ruta_boveda, datos, claves)
        elif op == "4":
            elegida = seleccionar_entrada(datos["entradas"], "Eliminar cuenta")
            if elegida is not None:
                nombre = elegida["nombre"]
                if input(f"{ROJO}¿Eliminar «{nombre}»? Escribe SI para confirmar: {RESET}").strip() == "SI":
                    restantes = [entrada for entrada in datos["entradas"] if entrada is not elegida]
                    guardar_boveda_binaria(ruta_boveda, {**datos, "entradas": restantes}, claves)
                    datos["entradas"] = restantes
                    print(f"{VERDE}Cuenta eliminada.{RESET}")
            del elegida
        elif op == "5":
            hibp = input(f"{CYAN}¿Consultar brechas en Have I Been Pwned (k-Anonymity)? (s/N): {RESET}").strip().lower() in ("s", "si", "sí")
            resumen_y_auditoria(datos, claves, consultar_hibp=hibp)
        elif op == "6":
            pw, bits = generar_passphrase_diceware(6)
            print(f"  Aleatoria : {generar_password_segura(20)}")
            print(f"  Diceware  : {pw} ({bits:.1f} bits)")
        elif op == "7":
            nuevas = cambiar_password_maestra(datos, claves)
            if nuevas is not None:
                claves = nuevas
                guardar_boveda_binaria(ruta_boveda, datos, claves, fallos=0)
                registrar_evento_seguridad(claves.vault_id.hex(), "CAMBIO_CLAVE_MAESTRA", k_audit=claves.k_audit)
        elif op == "8":
            sub_op = input(f"{CYAN}[1] Exportar portable  [2] Importar portable: {RESET}").strip()
            if sub_op == "1":
                exportar_json_portable(datos, claves)
            elif sub_op == "2":
                importar_json_portable(ruta_boveda, datos, claves)
        elif op == "9":
            ok, errs = verificar_log_seguridad(claves.k_audit)
            print(f"{VERDE}✓ Log íntegro (cadena + HMAC válidos).{RESET}" if ok else f"{ROJO}✗ Fallos:\n" + "\n".join(errs) + RESET)


if __name__ == "__main__":
    main()  