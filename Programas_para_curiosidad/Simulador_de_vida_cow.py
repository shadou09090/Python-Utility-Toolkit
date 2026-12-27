import os
import sys
import time
import random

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

FILAS = 22
COLUMNAS = 40


def limpiar_pantalla():
    os.system("cls" if os.name == "nt" else "clear")


def crear_universo_vacio(filas=FILAS, columnas=COLUMNAS):
    return [[0 for _ in range(columnas)] for _ in range(filas)]


def contar_vecinos(tablero, x, y, filas, columnas):
    vecinos = 0
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            if i == 0 and j == 0:
                continue
            ni = (x + i) % filas
            nj = (y + j) % columnas
            vecinos += tablero[ni][nj]
    return vecinos


def siguiente_generacion(tablero, filas, columnas):
    nuevo_tablero = [[0 for _ in range(columnas)] for _ in range(filas)]
    for i in range(filas):
        for j in range(columnas):
            vecinos = contar_vecinos(tablero, i, j, filas, columnas)
            if tablero[i][j] == 1 and (vecinos == 2 or vecinos == 3):
                nuevo_tablero[i][j] = 1
            elif tablero[i][j] == 0 and vecinos == 3:
                nuevo_tablero[i][j] = 1
    return nuevo_tablero


def imprimir_tablero(tablero, generacion, filas, columnas, celda_color=VERDE):
    limpiar_pantalla()
    vivas = sum(sum(fila) for fila in tablero)
    densidad = (vivas / (filas * columnas)) * 100

    print()
    print(f"  {CYAN}{NEGRITA}SIMULADOR DEL JUEGO DE LA VIDA DE CONWAY{RESET}")
    print(
        f"  {CYAN}Generación:{RESET} {BLANCO}{generacion:<6}{RESET} | "
        f"{CYAN}Células vivas:{RESET} {VERDE}{vivas:<5}{RESET} | "
        f"{CYAN}Densidad:{RESET} {AMARILLO}{densidad:.1f}%{RESET} | "
        f"{MAGENTA}[Ctrl+C para pausar/salir]{RESET}"
    )

    ancho_borde = columnas * 2
    print(f"  {AZUL}┌{'─' * ancho_borde}┐{RESET}")
    for fila in tablero:
        linea_str = "".join([f"{celda_color}██{RESET}" if celda else "  " for celda in fila])
        print(f"  {AZUL}│{RESET}{linea_str}{AZUL}│{RESET}")
    print(f"  {AZUL}└{'─' * ancho_borde}┘{RESET}")


def ejecutar_simulacion(universo_inicial, celda_color=VERDE, delay=0.12):
    universo = [fila[:] for fila in universo_inicial]
    generacion = 0
    try:
        while True:
            imprimir_tablero(universo, generacion, FILAS, COLUMNAS, celda_color=celda_color)
            universo = siguiente_generacion(universo, FILAS, COLUMNAS)
            generacion += 1
            time.sleep(delay)
    except KeyboardInterrupt:
        print(f"\n{AMARILLO}[*] Simulación pausada en la generación {generacion}.{RESET}")
        time.sleep(1)


def patron_aleatorio():
    return [[random.choice([0, 1]) if random.random() < 0.28 else 0 for _ in range(COLUMNAS)] for _ in range(FILAS)]


def patron_glider():
    u = crear_universo_vacio()
    glider_coords = [(1, 2), (2, 3), (3, 1), (3, 2), (3, 3)]
    for r, c in glider_coords:
        if r < FILAS and c < COLUMNAS:
            u[r][c] = 1
    return u


def patron_pulsar():
    u = crear_universo_vacio()
    mid_r = FILAS // 2
    mid_c = COLUMNAS // 2
    offsets = [
        (-6, -4), (-6, -3), (-6, -2), (-6, 2), (-6, 3), (-6, 4),
        (-1, -4), (-1, -3), (-1, -2), (-1, 2), (-1, 3), (-1, 4),
        (1, -4), (1, -3), (1, -2), (1, 2), (1, 3), (1, 4),
        (6, -4), (6, -3), (6, -2), (6, 2), (6, 3), (6, 4),
        (-4, -6), (-3, -6), (-2, -6), (2, -6), (3, -6), (4, -6),
        (-4, -1), (-3, -1), (-2, -1), (2, -1), (3, -1), (4, -1),
        (-4, 1), (-3, 1), (-2, 1), (2, 1), (3, 1), (4, 1),
        (-4, 6), (-3, 6), (-2, 6), (2, 6), (3, 6), (4, 6),
    ]
    for dr, dc in offsets:
        r, c = mid_r + dr, mid_c + dc
        if 0 <= r < FILAS and 0 <= c < COLUMNAS:
            u[r][c] = 1
    return u


def patron_gosper_gun():
    u = crear_universo_vacio()
    gun_coords = [
        (5, 1), (5, 2), (6, 1), (6, 2),
        (5, 11), (6, 11), (7, 11), (4, 12), (8, 12), (3, 13), (9, 13), (3, 14), (9, 14),
        (6, 15), (4, 16), (8, 16), (5, 17), (6, 17), (7, 17), (6, 18),
        (3, 21), (4, 21), (5, 21), (3, 22), (4, 22), (5, 22), (2, 23), (6, 23),
        (1, 25), (2, 25), (6, 25), (7, 25),
        (3, 35), (4, 35), (3, 36), (4, 36)
    ]
    for r, c in gun_coords:
        if r < FILAS and c < COLUMNAS:
            u[r][c] = 1
    return u


def main():
    while True:
        limpiar_pantalla()
        print()
        print(f"  {CYAN}{NEGRITA}SIMULADOR DEL JUEGO DE LA VIDA DE CONWAY{RESET}")
        print(f"  {CYAN}Matriz universal:{RESET} {FILAS} Filas x {COLUMNAS} Columnas (Toroidal)")
        print(f"  {AZUL}{'─' * 54}{RESET}")
        print(f"  {CYAN}{NEGRITA} 1{RESET}   Sopa primordial aleatoria (Caos y auto-organización){RESET}")
        print(f"  {CYAN}{NEGRITA} 2{RESET}   Planeador / Glider (Nave espacial autónoma en movimiento){RESET}")
        print(f"  {CYAN}{NEGRITA} 3{RESET}   Oscilador Pulsar (Estructura periódica de 3 fases){RESET}")
        print(f"  {CYAN}{NEGRITA} 4{RESET}   Cañón de planeadores de Gosper (Fábrica infinita de naves){RESET}")
        print(f"  {CYAN}{NEGRITA} 0{RESET}   Salir del programa{RESET}")
        print()

        opcion = input(f"{VERDE}{NEGRITA}Seleccione un patrón para iniciar (0-4): {RESET}").strip()

        if opcion == "1":
            ejecutar_simulacion(patron_aleatorio(), celda_color=VERDE, delay=0.10)
        elif opcion == "2":
            ejecutar_simulacion(patron_glider(), celda_color=CYAN, delay=0.15)
        elif opcion == "3":
            ejecutar_simulacion(patron_pulsar(), celda_color=MAGENTA, delay=0.18)
        elif opcion == "4":
            ejecutar_simulacion(patron_gosper_gun(), celda_color=AMARILLO, delay=0.10)
        elif opcion in ("0", "q", "exit", "salir"):
            print(f"\n{CYAN}Saliendo de la simulación. ¡Hasta luego!{RESET}\n")
            break
        else:
            print(f"\n{ROJO}[!] Opción no reconocida.{RESET}")
            time.sleep(1)


def escritorio():
    import tkinter as tk

    ventana = tk.Tk()
    ventana.title("Juego de la vida · Conway")
    fondo, tinta, verde = "#F4F6FA", "#17243B", "#176B61"
    ventana.configure(bg=fondo)
    ventana.minsize(690, 490)
    ventana.option_add("*Font", "{Segoe UI} 10")
    barra = tk.Frame(ventana, bg=fondo)
    barra.pack(fill="x", padx=22, pady=16)
    tk.Label(barra, text="Juego de la vida", font=("Segoe UI", 19, "bold"),
             fg=tinta, bg=fondo).pack(side="left")
    estado = tk.StringVar()
    tk.Label(barra, textvariable=estado, fg=verde, bg=fondo).pack(side="right")
    controles = tk.Frame(ventana, bg=fondo)
    controles.pack(side="bottom", fill="x", padx=22, pady=16)
    lienzo = tk.Canvas(ventana, width=800, height=440, bg=tinta, highlightthickness=0)
    lienzo.pack(fill="both", expand=True, padx=22)
    patrones = {"Planeador": patron_glider, "Púlsar": patron_pulsar,
                "Cañón de Gosper": patron_gosper_gun, "Aleatorio": patron_aleatorio,
                "Vacío": crear_universo_vacio}
    patron = tk.StringVar(value="Aleatorio")
    tablero = patrones[patron.get()]()
    generacion = 0
    pendiente = None

    def dibujar(evento=None):
        ancho = lienzo.winfo_width() / COLUMNAS
        alto = lienzo.winfo_height() / FILAS
        lienzo.delete("all")
        for i, fila in enumerate(tablero):
            for j, viva in enumerate(fila):
                lienzo.create_rectangle(j * ancho, i * alto, (j+1) * ancho, (i+1) * alto,
                                        fill="#64DEBD" if viva else "#20324A", outline=tinta)
        estado.set(f"Generación {generacion}    ·    {sum(map(sum, tablero))} células vivas")

    def avanzar():
        nonlocal tablero, generacion
        tablero = siguiente_generacion(tablero, FILAS, COLUMNAS)
        generacion += 1
        dibujar()

    def ciclo():
        nonlocal pendiente
        avanzar()
        pendiente = ventana.after(round(1000 / velocidad.get()), ciclo)

    def pausar():
        nonlocal pendiente
        if pendiente is not None:
            ventana.after_cancel(pendiente)
            pendiente = None
        inicio.config(text="Iniciar")

    def alternar():
        if pendiente is None:
            inicio.config(text="Pausar")
            ciclo()
        else:
            pausar()

    def cargar(nombre):
        nonlocal tablero, generacion
        pausar()
        tablero = patrones[nombre]()
        generacion = 0
        dibujar()

    def editar(evento):
        pausar()
        i = evento.y * FILAS // lienzo.winfo_height()
        j = evento.x * COLUMNAS // lienzo.winfo_width()
        if 0 <= i < FILAS and 0 <= j < COLUMNAS:
            tablero[i][j] ^= 1
            dibujar()

    inicio = tk.Button(controles, text="Iniciar", command=alternar, bg=verde, fg="white",
                       activebackground="#10564E", activeforeground="white", width=10, relief="flat")
    inicio.pack(side="left", ipady=4)
    tk.Button(controles, text="Paso", command=lambda: (pausar(), avanzar()),
              bg="white", fg=tinta, relief="flat").pack(side="left", padx=8, ipady=4)
    selector = tk.OptionMenu(controles, patron, *patrones, command=cargar)
    selector.config(bg="white", fg=tinta, relief="flat", width=15, highlightthickness=0)
    selector.pack(side="left")
    tk.Button(controles, text="Reiniciar", command=lambda: cargar(patron.get()),
              bg="white", fg=tinta, relief="flat").pack(side="left", padx=8, ipady=4)
    velocidad = tk.Scale(controles, from_=1, to=25, orient="horizontal", bg=fondo,
                         fg=tinta, highlightthickness=0, label="Pasos por segundo", length=155)
    velocidad.set(8)
    velocidad.pack(side="right")
    lienzo.bind("<Configure>", dibujar)
    lienzo.bind("<Button-1>", editar)
    ventana.mainloop()


if __name__ == "__main__":
    if "--cli" in sys.argv:
        main()
    else:
        try:
            escritorio()
        except ImportError:
            main()
