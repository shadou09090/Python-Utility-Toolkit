import time
from pynput.keyboard import Controller, Key, Listener

pausado = False
ejecutando = True


def al_presionar(tecla):
    global pausado, ejecutando
    try:
        if tecla.char and tecla.char.lower() == "l":
            pausado = not pausado
            estado = "PAUSADO" if pausado else "ACTIVO"
            print(f"\n[Estado: {estado}]")
    except AttributeError:
        # Teclas especiales (Shift, Ctrl, Esc, etc.) no tienen atributo .char
        if tecla == Key.esc:
            ejecutando = False
            print("\nDeteniendo programa...")
            return False  # Detiene el listener


def main():
    teclado = Controller()
    print("\n  ENTER AUTOMÁTICO\n  " + "─" * 42)
    print("Iniciado. Presiona 'l' para pausar/reanudar o 'Esc' para salir.")
    intervalo_objetivo = 60.0
    enviados = 0
    proximo = time.monotonic() + intervalo_objetivo
    restante = None
    paso = 0.1  # Resolución de verificación en segundos

    with Listener(on_press=al_presionar) as listener:
        while ejecutando:
            ahora = time.monotonic()
            if pausado:
                if restante is None:
                    restante = max(0, proximo - ahora)
            else:
                if restante is not None:
                    proximo = ahora + restante
                    restante = None
                if ahora >= proximo:
                    teclado.tap(Key.enter)
                    enviados += 1
                    proximo = ahora + intervalo_objetivo
                print(f"\r  Próximo Enter en {proximo - ahora:4.1f} s    ·    Enviados {enviados}   ", end="", flush=True)
            time.sleep(paso)


if __name__ == "__main__":
    main()
