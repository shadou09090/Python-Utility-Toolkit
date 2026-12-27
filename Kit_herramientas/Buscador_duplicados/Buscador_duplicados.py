import csv
import hashlib
import json
import os
import sys
import shutil
from collections import defaultdict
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

CARPETAS_EXCLUIDAS = {".git", ".venv", "venv", "node_modules", "__pycache__", "_duplicados_cuarentena"}


def formatear_tamano(num_bytes: int) -> str:
    valor = float(num_bytes)
    for unidad in ("B", "KB", "MB", "GB", "TB"):
        if valor < 1024.0 or unidad == "TB":
            return f"{valor:.2f} {unidad}" if unidad != "B" else f"{int(valor)} B"
        valor /= 1024.0
    return f"{num_bytes} B"


def calcular_sha256(ruta: Path, chunk_size: int = 65536) -> str:
    hasher = hashlib.sha256()
    with open(ruta, "rb") as f:
        while True:
            bloque = f.read(chunk_size)
            if not bloque:
                break
            hasher.update(bloque)
    return hasher.hexdigest()


def buscar_duplicados(directorio: Path, recursivo: bool = True, excluir_sistema: bool = True, tamano_min: int = 1):
    """Encuentra archivos duplicados comparando primero por tamaño y luego por hash SHA-256."""
    por_tamano = defaultdict(list)
    total_revisados = 0
    errores = 0

    for root, dirs, files in os.walk(directorio):
        if excluir_sistema:
            dirs[:] = [d for d in dirs if d not in CARPETAS_EXCLUIDAS]
        if not recursivo:
            dirs[:] = []

        for nombre in files:
            ruta = Path(root) / nombre
            try:
                if not ruta.is_file() or ruta.is_symlink():
                    continue
                tam = ruta.stat().st_size
                if tam < tamano_min:
                    continue
                por_tamano[tam].append(ruta)
                total_revisados += 1
            except OSError:
                errores += 1

    por_hash = defaultdict(list)
    for tam, rutas in por_tamano.items():
        if len(rutas) < 2:
            continue
        for ruta in rutas:
            try:
                digest = calcular_sha256(ruta)
                por_hash[(tam, digest)].append(ruta)
            except OSError:
                errores += 1

    grupos = []
    espacio_desperdiciado = 0
    for (tam, digest), rutas in por_hash.items():
        if len(rutas) > 1:
            rutas_ordenadas = sorted(rutas, key=lambda p: str(p).lower())
            grupos.append({
                "hash": digest,
                "tamano": tam,
                "archivos": rutas_ordenadas,
            })
            espacio_desperdiciado += tam * (len(rutas_ordenadas) - 1)

    grupos.sort(key=lambda g: g["tamano"] * (len(g["archivos"]) - 1), reverse=True)
    return {
        "directorio": str(directorio),
        "total_revisados": total_revisados,
        "errores": errores,
        "grupos": grupos,
        "espacio_desperdiciado": espacio_desperdiciado,
    }


def mostrar_resultados(resultado: dict):
    grupos = resultado["grupos"]
    print(f"\n{AZUL}{'─' * 76}{RESET}")
    print(f"  {CYAN}Archivos escaneados   :{RESET} {BLANCO}{resultado['total_revisados']}{RESET}")
    print(f"  {CYAN}Grupos con duplicados :{RESET} {AMARILLO}{len(grupos)}{RESET}")
    print(f"  {CYAN}Espacio recuperable   :{RESET} {VERDE}{NEGRITA}{formatear_tamano(resultado['espacio_desperdiciado'])}{RESET}")
    if resultado["errores"]:
        print(f"  {ROJO}Errores de lectura    :{RESET} {resultado['errores']}")
    print(f"{AZUL}{'─' * 76}{RESET}")

    if not grupos:
        print(f"\n{VERDE}✓ ¡Excelente! No se encontraron archivos duplicados.{RESET}")
        return

    for idx, g in enumerate(grupos[:20], start=1):
        desperdicio = g["tamano"] * (len(g["archivos"]) - 1)
        print(
            f"\n{MAGENTA}[Grupo {idx}]{RESET} {BLANCO}{len(g['archivos'])} copias{RESET} | "
            f"{CYAN}{formatear_tamano(g['tamano'])} c/u{RESET} | "
            f"Recuperable: {AMARILLO}{formatear_tamano(desperdicio)}{RESET} | "
            f"SHA256: {g['hash'][:12]}..."
        )
        for ruta in g["archivos"]:
            print(f"    {BLANCO}- {ruta}{RESET}")

    if len(grupos) > 20:
        print(f"\n{AMARILLO}... y {len(grupos) - 20} grupo(s) más. Exporte el reporte para verlos todos.{RESET}")


def exportar_reporte(resultado: dict, directorio_salida: Path):
    if not resultado["grupos"]:
        print(f"\n{AMARILLO}[!] No hay duplicados para exportar.{RESET}")
        return None

    formato = input(f"\n{CYAN}Formato de reporte ([1] JSON, [2] CSV): {RESET}").strip()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    try:
        if formato == "1":
            ruta = directorio_salida / f"duplicados_{timestamp}.json"
            payload = {
                "fecha": datetime.now().isoformat(timespec="seconds"),
                "directorio": resultado["directorio"],
                "total_revisados": resultado["total_revisados"],
                "espacio_recuperable_bytes": resultado["espacio_desperdiciado"],
                "grupos": [
                    {
                        "sha256": g["hash"],
                        "tamano_bytes": g["tamano"],
                        "archivos": [str(p) for p in g["archivos"]],
                    }
                    for g in resultado["grupos"]
                ],
            }
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
        elif formato == "2":
            ruta = directorio_salida / f"duplicados_{timestamp}.csv"
            with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["grupo", "sha256", "tamano_bytes", "ruta"])
                for idx, g in enumerate(resultado["grupos"], start=1):
                    for p in g["archivos"]:
                        writer.writerow([idx, g["hash"], g["tamano"], str(p)])
        else:
            print(f"\n{AMARILLO}[!] Operación cancelada.{RESET}")
            return None

        print(f"\n{VERDE}{NEGRITA}✓ Reporte guardado en:{RESET} {BLANCO}{ruta}{RESET}")
        return ruta
    except OSError as e:
        print(f"\n{ROJO}❌ Error al guardar el reporte: {e}{RESET}")
        return None


def limpiar_duplicados(resultado: dict, directorio_base: Path):
    grupos = resultado["grupos"]
    if not grupos:
        print(f"\n{AMARILLO}[!] No hay duplicados para limpiar.{RESET}")
        return

    print(f"\n{CYAN}¿Qué copia desea CONSERVAR en cada grupo?{RESET}")
    print(f"  {VERDE}[1]{RESET} {BLANCO}La más antigua (primera fecha de modificación){RESET}")
    print(f"  {CYAN}[2]{RESET} {BLANCO}La más reciente (última fecha de modificación){RESET}")
    criterio = input(f"\n{CYAN}Seleccione criterio (1-2, Enter para cancelar): {RESET}").strip()
    if criterio not in ("1", "2"):
        return

    print(f"\n{CYAN}¿Qué acción desea aplicar a los duplicados sobrantes?{RESET}")
    print(f"  {VERDE}[1]{RESET} {BLANCO}Simulación (Dry Run - no mueve ni borra nada){RESET}")
    print(f"  {AMARILLO}[2]{RESET} {BLANCO}Mover a carpeta '_duplicados_cuarentena' (seguro){RESET}")
    print(f"  {ROJO}[3]{RESET} {BLANCO}Eliminar permanentemente{RESET}")
    accion = input(f"\n{CYAN}Seleccione acción (1-3, Enter para cancelar): {RESET}").strip()
    if accion not in ("1", "2", "3"):
        return

    acciones = []
    for g in grupos:
        try:
            ordenados = sorted(
                g["archivos"],
                key=lambda p: p.stat().st_mtime,
                reverse=(criterio == "2"),
            )
        except OSError:
            continue
        conservar = ordenados[0]
        sobrantes = ordenados[1:]
        acciones.append((conservar, sobrantes, g["tamano"], g["hash"]))

    total_sobrantes = sum(len(s) for _, s, _, _ in acciones)
    if total_sobrantes == 0:
        print(f"\n{AMARILLO}[!] No hay archivos sobrantes para procesar.{RESET}")
        return

    if accion == "1":
        print(f"\n{CYAN}{NEGRITA}[SIMULACIÓN] Se procesarían {total_sobrantes} archivo(s):{RESET}")
        for conservar, sobrantes, _, _ in acciones[:10]:
            print(f"  {VERDE}CONSERVAR:{RESET} {conservar}")
            for s in sobrantes:
                print(f"  {AMARILLO}SOBRANTE :{RESET} {s}")
        if len(acciones) > 10:
            print(f"  {AMARILLO}... y {len(acciones) - 10} grupo(s) más.{RESET}")
        return

    confirmacion = input(
        f"\n{ROJO}{NEGRITA}¿Confirma procesar {total_sobrantes} archivo(s)? Escriba 'SI' para continuar: {RESET}"
    ).strip()
    if confirmacion != "SI":
        print(f"\n{AMARILLO}[!] Operación cancelada por el usuario.{RESET}")
        return

    cuarentena = directorio_base / "_duplicados_cuarentena"
    procesados = 0
    bytes_liberados = 0

    for conservar, sobrantes, tam, digest in acciones:
        try:
            if conservar.is_symlink() or calcular_sha256(conservar) != digest:
                print(f"{AMARILLO}Se omite el grupo. Cambió la copia a conservar: {conservar}{RESET}")
                continue
        except OSError as error:
            print(f"{ROJO}No se pudo comprobar la copia a conservar: {error}{RESET}")
            continue
        for ruta in sobrantes:
            try:
                if ruta.is_symlink() or calcular_sha256(ruta) != digest:
                    print(f"{AMARILLO}Se omite el archivo modificado: {ruta}{RESET}")
                    continue
                if accion == "2":
                    if cuarentena.is_symlink() or getattr(cuarentena, "is_junction", lambda: False)():
                        raise OSError("La carpeta de cuarentena es un enlace")
                    cuarentena.mkdir(parents=True, exist_ok=True)
                    destino = cuarentena / ruta.name
                    contador = 1
                    while destino.exists():
                        destino = cuarentena / f"{ruta.stem}_{contador}{ruta.suffix}"
                        contador += 1
                    shutil.move(str(ruta), str(destino))
                else:
                    ruta.unlink()
                procesados += 1
                bytes_liberados += tam
            except OSError as e:
                print(f"  {ROJO}[!] No se pudo procesar '{ruta}': {e}{RESET}")

    verbo = "movidos a cuarentena" if accion == "2" else "eliminados"
    print(f"\n{VERDE}{NEGRITA}✓ [ÉXITO] {procesados} archivo(s) {verbo}.{RESET}")
    etiqueta = "Datos en cuarentena" if accion == "2" else "Tamaño eliminado"
    print(f"  {CYAN}{etiqueta}:{RESET} {BLANCO}{formatear_tamano(bytes_liberados)}{RESET}")
    if accion == "2":
        print(f"  {CYAN}Carpeta cuarentena:{RESET} {cuarentena}")


def main():
    carpeta_actual = Path(__file__).resolve().parent
    ultimo_resultado = None

    while True:
        print()
        print(f"  {CYAN}{NEGRITA}BUSCADOR Y LIMPIADOR DE ARCHIVOS DUPLICADOS{RESET}")
        print(f"  {CYAN}📁 Carpeta activa:{RESET} {carpeta_actual}")
        estado = (
            f"{AMARILLO}{len(ultimo_resultado['grupos'])} grupo(s) encontrados{RESET}"
            if ultimo_resultado
            else f"{BLANCO}Sin escaneo reciente{RESET}"
        )
        print(f"  {CYAN}📊 Último estado :{RESET} {estado}")
        print(f"  {AZUL}{'─' * 54}{RESET}")
        print(f"  {CYAN}{NEGRITA} 1{RESET}   Escanear archivos duplicados (SHA-256 + tamaño){RESET}")
        print(f"  {CYAN}{NEGRITA} 2{RESET}   Exportar reporte de duplicados (JSON o CSV){RESET}")
        print(f"  {CYAN}{NEGRITA} 3{RESET}   Limpiar duplicados (simulación, cuarentena o borrado){RESET}")
        print(f"  {CYAN}{NEGRITA} 4{RESET}   Cambiar carpeta de trabajo{RESET}")
        print(f"  {CYAN}{NEGRITA} 0{RESET}   Salir del programa{RESET}")
        print()

        opcion = input(f"{VERDE}{NEGRITA}Seleccione una opción (0-4): {RESET}").strip()

        if opcion == "1":
            rec = input(f"\n{CYAN}¿Escanear subcarpetas también? (S/n): {RESET}").strip().lower() not in ("n", "no")
            print(f"\n{CYAN}Escaneando '{carpeta_actual}'...{RESET}")
            ultimo_resultado = buscar_duplicados(carpeta_actual, recursivo=rec)
            mostrar_resultados(ultimo_resultado)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "2":
            if ultimo_resultado is None:
                print(f"\n{AMARILLO}[!] Primero ejecute un escaneo (opción 1).{RESET}")
            else:
                exportar_reporte(ultimo_resultado, carpeta_actual)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "3":
            if ultimo_resultado is None:
                print(f"\n{AMARILLO}[!] Primero ejecute un escaneo (opción 1).{RESET}")
            else:
                limpiar_duplicados(ultimo_resultado, carpeta_actual)
                ultimo_resultado = buscar_duplicados(carpeta_actual, recursivo=rec)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "4":
            nueva = input(f"\n{CYAN}Ingrese la nueva ruta absoluta de la carpeta: {RESET}").strip().strip('"').strip("'")
            if nueva:
                p_nueva = Path(nueva).expanduser().resolve()
                if p_nueva.is_dir():
                    carpeta_actual = p_nueva
                    ultimo_resultado = None
                    print(f"\n{VERDE}✓ Carpeta cambiada a: {carpeta_actual}{RESET}")
                else:
                    print(f"\n{ROJO}❌ La ruta indicada no existe o no es un directorio válido.{RESET}")
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion in ("0", "q", "exit", "salir"):
            print(f"\n{CYAN}Saliendo del buscador de duplicados. ¡Hasta luego!{RESET}\n")
            break
        else:
            print(f"\n{ROJO}[!] Opción no válida. Intente de nuevo.{RESET}")


if __name__ == "__main__":
    main()
