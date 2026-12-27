"""Renombra archivos seleccionados tras revisar los destinos."""

import os
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

es_reservado = getattr(os.path, "isreserved", lambda nombre: False)


def preparar(archivos, prefijo, sufijo, numerar):
    destinos = set()
    filas = []
    ancho = max(3, len(str(len(archivos))))
    for indice, origen in enumerate(archivos, 1):
        numero = f"_{indice:0{ancho}d}" if numerar else ""
        nombre = f"{prefijo}{origen.stem}{sufijo}{numero}{origen.suffix}"
        destino = None
        if any(c in '<>:"/\\|?*' or ord(c) < 32 for c in nombre) or nombre.endswith((" ", ".")):
            estado = "Nombre inválido"
        elif es_reservado(nombre):
            estado = "Nombre reservado"
        else:
            destino = origen.with_name(nombre)
            if origen.is_symlink() or not origen.is_file():
                estado = "Origen no disponible"
            elif origen.name == nombre:
                estado = "Sin cambios"
            elif os.path.lexists(destino) or destino in destinos:
                estado = "Nombre ocupado"
            else:
                estado = "Listo"
            destinos.add(destino)
        filas.append((origen, destino, estado))
    return filas


def renombrar(origen, destino):
    """Evita sustituir un archivo creado después de la vista previa."""
    if origen.is_symlink() or not origen.is_file():
        raise OSError("El archivo original ya no está disponible.")
    if os.name == "nt":
        origen.rename(destino)
    else:
        os.link(origen, destino, follow_symlinks=False)
        try:
            origen.unlink()
        except OSError:
            destino.unlink()
            raise


def main():
    ventana = tk.Tk()
    ventana.title("Renombrar en lote")
    ventana.geometry("890x550")
    ventana.minsize(680, 420)
    fondo, tinta, verde = "#F4F6FA", "#17243B", "#176B61"
    ventana.configure(bg=fondo)
    ventana.option_add("*Font", "{Segoe UI} 10")
    archivos = []
    prefijo = tk.StringVar()
    sufijo = tk.StringVar()
    numerar = tk.BooleanVar()
    resumen = tk.StringVar()

    def actualizar(*_):
        tabla.delete(*tabla.get_children())
        filas = preparar(archivos, prefijo.get(), sufijo.get(), numerar.get())
        cambios = errores = 0
        for origen, destino, estado in filas:
            if estado == "Listo":
                cambios += 1
            elif estado != "Sin cambios":
                errores += 1
            tabla.insert("", "end", values=(origen.name, destino.name if destino else "—", estado, origen.parent),
                         tags=(estado,))
        if filas:
            resumen.set(f"{len(filas)} seleccionados    ·    {cambios} cambios    ·    {errores} conflictos")
        else:
            resumen.set("Selecciona archivos para ver cómo quedarán sus nombres.")
        aplicar.config(state="normal" if cambios and not errores else "disabled")
        return filas

    def elegir():
        seleccion = filedialog.askopenfilenames(parent=ventana, title="Selecciona varios archivos")
        if seleccion:
            archivos[:] = sorted(set(map(Path, seleccion)), key=lambda ruta: str(ruta).casefold())
            actualizar()

    def confirmar():
        filas = actualizar()
        cambios = [(a, b) for a, b, estado in filas if estado == "Listo"]
        if not cambios or any(estado not in ("Listo", "Sin cambios") for _, _, estado in filas):
            return
        if not messagebox.askyesno("Confirmar cambios", f"¿Renombrar {len(cambios)} archivos?", parent=ventana):
            return
        completados = {}
        try:
            for origen, destino in cambios:
                renombrar(origen, destino)
                completados[origen] = destino
        except OSError as error:
            archivos[:] = [ruta for ruta in archivos if ruta not in completados]
            messagebox.showerror("Proceso interrumpido", f"{len(completados)} cambios aplicados.\n{error}", parent=ventana)
        else:
            archivos.clear()
        actualizar()
        if not archivos:
            resumen.set(f"Se renombraron {len(completados)} archivos.")

    cabecera = tk.Frame(ventana, bg=tinta, padx=22, pady=16)
    cabecera.pack(fill="x")
    tk.Label(cabecera, text="Renombrar en lote", bg=tinta, fg="white",
             font=("Segoe UI", 18, "bold")).pack(side="left")
    tk.Button(cabecera, text="Elegir archivos…", command=elegir, bg="white",
              fg=verde, relief="flat", padx=12, pady=6).pack(side="right")
    opciones = tk.Frame(ventana, bg=fondo)
    opciones.pack(fill="x", padx=22, pady=18)
    for columna, (texto, variable) in enumerate((("Prefijo", prefijo), ("Sufijo", sufijo))):
        opciones.columnconfigure(columna, weight=1)
        tk.Label(opciones, text=texto, fg=tinta, bg=fondo).grid(row=0, column=columna, sticky="w")
        ttk.Entry(opciones, textvariable=variable).grid(row=1, column=columna, sticky="ew", padx=(0, 14), ipady=5)
    tk.Checkbutton(opciones, text="Numerar desde 001", variable=numerar,
                   fg=tinta, bg=fondo).grid(row=1, column=2)
    pie = tk.Frame(ventana, bg=fondo)
    pie.pack(side="bottom", fill="x", padx=22, pady=18)
    tk.Label(pie, textvariable=resumen, fg=tinta, bg=fondo).pack(side="left")
    aplicar = tk.Button(pie, text="Aplicar cambios", bg=verde, fg="white", relief="flat",
                        padx=18, pady=8, command=confirmar)
    aplicar.pack(side="right")
    panel = tk.Frame(ventana, bg="white")
    panel.pack(fill="both", expand=True, padx=22)
    estilo = ttk.Style(ventana)
    estilo.theme_use("clam")
    estilo.configure("Treeview", rowheight=32, foreground=tinta, background="white", borderwidth=0)
    estilo.configure("Treeview.Heading", background="#DFEBED", foreground=tinta, padding=6)
    columnas = ("Original", "Nuevo nombre", "Estado", "Carpeta")
    tabla = ttk.Treeview(panel, columns=columnas, show="headings")
    for columna, ancho in zip(columnas, (190, 215, 150, 220)):
        tabla.heading(columna, text=columna, anchor="w")
        tabla.column(columna, width=ancho, minwidth=105)
    tabla.tag_configure("Listo", foreground=verde)
    for error in ("Nombre inválido", "Nombre ocupado", "Nombre reservado", "Origen no disponible"):
        tabla.tag_configure(error, foreground="#A33436", background="#FFF1EE")
    vertical = ttk.Scrollbar(panel, command=tabla.yview)
    horizontal = ttk.Scrollbar(panel, orient="horizontal", command=tabla.xview)
    tabla.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    vertical.pack(side="right", fill="y")
    horizontal.pack(side="bottom", fill="x")
    tabla.pack(expand=True, fill="both")
    for variable in (prefijo, sufijo, numerar):
        variable.trace_add("write", actualizar)
    actualizar()
    ventana.mainloop()


if __name__ == "__main__":
    main()
