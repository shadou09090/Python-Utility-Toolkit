import os
import sys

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


def xor_cipher(data: bytes, key: bytes) -> bytes:
    """Aplica XOR simétrico byte a byte."""
    key_len = len(key)
    return bytes([b ^ key[i % key_len] for i, b in enumerate(data)])


def cifrar(mensaje_original: str, llave_secreta: str) -> str:
    data = mensaje_original.encode("utf-8")
    key = llave_secreta.encode("utf-8")

    cifrado_bytes = xor_cipher(data, key)
    cifrado_hex = cifrado_bytes.hex()

    print(f"\n{AZUL}{'─' * 65}{RESET}")
    print(f"  {CYAN}📝 Mensaje Original :{RESET} {BLANCO}{mensaje_original}{RESET}")
    print(f"  {AMARILLO}🔑 Llave Secreta    :{RESET} {BLANCO}{llave_secreta}{RESET}")
    print(f"  {VERDE}{NEGRITA}🔒 Cifrado (Hex)    :{RESET} {VERDE}{cifrado_hex}{RESET}")
    print(f"{AZUL}{'─' * 65}{RESET}")
    return cifrado_hex


def descifrar(mensaje_cifrado_hex: str, llave_secreta: str) -> None:
    try:
        cifrado_bytes = bytes.fromhex(mensaje_cifrado_hex.strip())
    except ValueError:
        print(f"\n{ROJO}❌ Error: La cadena ingresada no es un valor hexadecimal válido.{RESET}")
        return

    key = llave_secreta.encode("utf-8")
    descifrado_bytes = xor_cipher(cifrado_bytes, key)

    try:
        mensaje_descifrado = descifrado_bytes.decode("utf-8")
        print(f"\n{AZUL}{'─' * 65}{RESET}")
        print(f"  {CYAN}🔒 Mensaje Hex      :{RESET} {BLANCO}{mensaje_cifrado_hex.strip()}{RESET}")
        print(f"  {AMARILLO}🔑 Llave Utilizada  :{RESET} {BLANCO}{llave_secreta}{RESET}")
        print(f"  {VERDE}{NEGRITA}🔓 Texto Descifrado :{RESET} {VERDE}{mensaje_descifrado}{RESET}")
        print(f"{AZUL}{'─' * 65}{RESET}")
    except UnicodeDecodeError:
        print(f"\n{ROJO}❌ Error de descifrado: La clave es incorrecta o los bytes están dañados.{RESET}")


def main():
    while True:
        print()
        print(f"  {CYAN}{NEGRITA}CIFRADOR Y DESCIFRADOR DE MENSAJES (XOR){RESET}")
        print(f"  {AZUL}{'─' * 54}{RESET}")
        print(f"  {CYAN}{NEGRITA} 1{RESET}   Demostración automática (Prueba predefinida){RESET}")
        print(f"  {CYAN}{NEGRITA} 2{RESET}   Cifrar texto plano a código Hexadecimal{RESET}")
        print(f"  {CYAN}{NEGRITA} 3{RESET}   Descifrar código Hexadecimal a texto plano{RESET}")
        print(f"  {CYAN}{NEGRITA} 0{RESET}   Salir del programa{RESET}")
        print()

        opcion = input(f"{VERDE}{NEGRITA}Seleccione una opción (0-3): {RESET}").strip()

        if opcion == "1":
            mensaje = "MensajeDePrueba123_Confidencial"
            llave = "ClaveSecretaSuperSegura"
            cifrado_hex = cifrar(mensaje, llave)
            print(f"\n{CYAN}[*] Probando descifrado automático inmediato con la misma clave...{RESET}")
            descifrar(cifrado_hex, llave)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "2":
            mensaje = input(f"\n{CYAN}Ingrese el mensaje de texto a cifrar: {RESET}").strip()
            if not mensaje:
                print(f"{ROJO}❌ El mensaje no puede estar vacío.{RESET}")
                continue
            llave = input(f"{AMARILLO}Ingrese la llave secreta para cifrar: {RESET}").strip()
            if not llave:
                print(f"{ROJO}❌ La clave secreta no puede estar vacía.{RESET}")
                continue
            cifrar(mensaje, llave)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion == "3":
            cifrado_hex = input(f"\n{CYAN}Ingrese el mensaje cifrado en Hexadecimal: {RESET}").strip()
            if not cifrado_hex:
                print(f"{ROJO}❌ Debe ingresar un valor hexadecimal.{RESET}")
                continue
            llave = input(f"{AMARILLO}Ingrese la llave secreta para descifrar: {RESET}").strip()
            if not llave:
                print(f"{ROJO}❌ La clave secreta no puede estar vacía.{RESET}")
                continue
            descifrar(cifrado_hex, llave)
            input(f"\n{BLANCO}Presione Enter para continuar...{RESET}")

        elif opcion in ("0", "q", "exit", "salir"):
            print(f"\n{CYAN}Saliendo del cifrador. ¡Hasta luego!{RESET}\n")
            break
        else:
            print(f"\n{ROJO}[!] Opción no reconocida. Intente de nuevo.{RESET}")


if __name__ == "__main__":
    main()
