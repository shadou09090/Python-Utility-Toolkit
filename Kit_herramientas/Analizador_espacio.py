"""Explora el tamaño lógico de una carpeta y exporta el informe a CSV."""

import csv
import heapq
import os
import queue
import stat
import subprocess
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


FONDO = "#F4F6FA"
TINTA = "#17243B"
ACENTO = "#176B61"
GRIS = "#50617A"
BORDE = "#DCE3EC"
LIMITE = 100


def tamano(valor):
    for unidad in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if valor < 1024 or unidad == "PiB":
            return f"{valor:.0f} B" if unidad == "B" else f"{valor:.2f} {unidad}".replace(".", ",")
        valor /= 1024


@dataclass
class Informe:
    raiz: Path
    total: int = 0
    archivos: int = 0
    omitidos: int = 0
    grupos: dict = field(default_factory=dict)
    grandes: list = field(default_factory=list)
    cancelado: bool = False


def es_enlace(info):
    atributos = getattr(info, "st_file_attributes", 0)
    return stat.S_ISLNK(info.st_mode) or bool(atributos & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def analizar(raiz, cancelar, progreso):
    """Agrupa por subcarpeta inmediata y conserva los 100 archivos más grandes."""
    raiz = Path(raiz).absolute()
    inicial = raiz.lstat()
    if es_enlace(inicial) or not stat.S_ISDIR(inicial.st_mode):
        raise ValueError("Elige una carpeta accesible que no sea un enlace.")
    informe = Informe(raiz)
    pendientes = [(raiz, None)]
    siguiente = time.monotonic() + 0.2
    while pendientes:
        if cancelar.is_set():
            informe.cancelado = True
            return informe
        carpeta, grupo = pendientes.pop()
        try:
            with os.scandir(carpeta) as entradas:
                for entrada in entradas:
                    if cancelar.is_set():
                        informe.cancelado = True
                        return informe
                    if time.monotonic() >= siguiente:
                        progreso(informe.archivos, informe.total)
                        siguiente = time.monotonic() + 0.2
                    try:
                        info = entrada.stat(follow_symlinks=False)
                    except OSError:
                        informe.omitidos += 1
                        continue
                    if es_enlace(info):
                        informe.omitidos += 1
                        continue
                    ruta = Path(entrada.path)
                    if stat.S_ISDIR(info.st_mode):
                        destino = grupo or ruta
                        informe.grupos.setdefault(destino, 0)
                        pendientes.append((ruta, destino))
                    elif stat.S_ISREG(info.st_mode):
                        destino = grupo or raiz
                        informe.grupos[destino] = informe.grupos.get(destino, 0) + info.st_size
                        informe.total += info.st_size
                        informe.archivos += 1
                        elemento = (info.st_size, ruta)
                        if len(informe.grandes) < LIMITE:
                            heapq.heappush(informe.grandes, elemento)
                        else:
                            heapq.heappushpop(informe.grandes, elemento)
        except OSError:
            if carpeta == raiz:
                raise
            informe.omitidos += 1
    informe.grandes.sort(reverse=True)
    return informe


def exportar(informe, destino):
    with open(destino, "w", encoding="utf-8-sig", newline="") as archivo:
        salida = csv.writer(archivo, delimiter=";")
        salida.writerow(["Tipo", "Ruta", "Bytes", "Análisis"])
        estado = "Parcial" if informe.cancelado else "Finalizado"
        for ruta, peso in informe.grupos.items():
            tipo = "Archivos directos" if ruta == informe.raiz else "Carpeta"
            salida.writerow([tipo, str(ruta), peso, estado])
        for peso, ruta in informe.grandes:
            salida.writerow(["Archivo destacado", str(ruta), peso, estado])


class Analizador:
    def __init__(self, ventana):
        self.ventana = ventana
        ventana.title("Analizador de espacio")
        ventana.geometry("960x650")
        ventana.minsize(750, 540)
        ventana.configure(bg=FONDO)
        ventana.option_add("*Font", "{Segoe UI} 10")
        estilo = ttk.Style(ventana)
        estilo.theme_use("clam")
        estilo.configure("Treeview", rowheight=32, background="white", foreground=TINTA,
                         fieldbackground="white", borderwidth=0, font=("Segoe UI", 10))
        estilo.map("Treeview", background=[("selected", "#D7EEE9")], foreground=[("selected", TINTA)])
        estilo.configure("Treeview.Heading", background="#EBEFF5", foreground=GRIS,
                         font=("Segoe UI", 10, "bold"), relief="flat", padding=7)
        self.eventos = queue.Queue()
        self.cancelar = threading.Event()
        self.informe = None
        self.archivos = False
        self.rutas = {}
        panel = tk.Frame(ventana, bg=FONDO)
        panel.pack(fill="both", expand=True, padx=28, pady=22)
        titulo = tk.Frame(panel, bg=FONDO)
        titulo.pack(fill="x")
        tk.Label(titulo, text="Analizador de espacio", bg=FONDO, fg=TINTA,
                 font=("Segoe UI", 22, "bold")).pack(side="left")
        self.guardar = self.boton(titulo, "Exportar CSV", self.exportar_csv)
        self.guardar.pack(side="right")
        self.guardar.config(state="disabled")
        barra = tk.Frame(panel, bg="white", padx=12, pady=12, highlightthickness=1, highlightbackground=BORDE)
        barra.pack(fill="x", pady=16)
        self.elegir = self.boton(barra, "Elegir carpeta", self.seleccionar)
        self.elegir.pack(side="left")
        self.accion = self.boton(barra, "Analizar", self.iniciar, True)
        self.accion.pack(side="right")
        self.ruta = tk.Entry(barra, relief="flat", fg=TINTA, background="white")
        self.ruta.pack(side="left", fill="x", expand=True, padx=12)
        self.ruta.insert(0, str(Path.home()))
        self.ruta.bind("<Return>", self.iniciar)
        cifras = tk.Frame(panel, bg=FONDO)
        cifras.pack(fill="x")
        self.valores = []
        for indice, nombre in enumerate(("Tamaño total", "Archivos", "Omitidos por error o enlace")):
            cifras.columnconfigure(indice, weight=1, uniform="dato")
            tarjeta = tk.Frame(cifras, bg="white", padx=14, pady=9, highlightthickness=1, highlightbackground=BORDE)
            tarjeta.grid(row=0, column=indice, sticky="ew", padx=(0 if indice == 0 else 10, 0))
            tk.Label(tarjeta, text=nombre, bg="white", fg=GRIS).pack(anchor="w")
            valor = tk.Label(tarjeta, text="—", bg="white", fg=ACENTO, font=("Segoe UI", 17, "bold"))
            valor.pack(anchor="w")
            self.valores.append(valor)
        acciones = tk.Frame(panel, bg=FONDO)
        acciones.pack(fill="x", pady=(18, 9))
        self.carpetas = self.boton(acciones, "Carpetas", lambda: self.mostrar(False))
        self.carpetas.pack(side="left")
        self.grandes = self.boton(acciones, "Archivos grandes", lambda: self.mostrar(True))
        self.grandes.pack(side="left", padx=6)
        self.abrir = self.boton(acciones, "Abrir ubicación", self.abrir_carpeta)
        self.abrir.pack(side="right")
        self.abrir.config(state="disabled")
        self.estado = tk.Label(panel, text="Elige una carpeta y pulsa Analizar.", bg=FONDO, fg=GRIS, anchor="w")
        self.estado.pack(side="bottom", fill="x", pady=(10, 0))
        caja = tk.Frame(panel, bg="white", highlightthickness=1, highlightbackground=BORDE)
        caja.pack(fill="both", expand=True)
        self.tabla = ttk.Treeview(caja, columns=("ruta", "peso", "parte"), show="headings", selectmode="browse")
        for clave, etiqueta, ancho in (("ruta", "Nombre", 410), ("peso", "Tamaño", 135), ("parte", "% del total", 115)):
            lado = "w" if clave == "ruta" else "e"
            self.tabla.heading(clave, text=etiqueta, anchor=lado)
            self.tabla.column(clave, width=ancho, anchor=lado, stretch=clave == "ruta")
        for eje, lado, relleno in (("x", "bottom", "x"), ("y", "right", "y")):
            scroll = ttk.Scrollbar(caja, orient="horizontal" if eje == "x" else "vertical",
                                   command=getattr(self.tabla, eje + "view"))
            scroll.pack(side=lado, fill=relleno)
            self.tabla.configure(**{eje + "scrollcommand": scroll.set})
        self.tabla.pack(fill="both", expand=True)
        self.tabla.bind("<Double-1>", self.abrir_carpeta)
        self.tabla.bind("<Return>", self.abrir_carpeta)
        self.tabla.bind("<<TreeviewSelect>>", self.actualizar_seleccion)
        ventana.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.mostrar(False)

    @staticmethod
    def boton(padre, texto, comando, principal=False):
        return tk.Button(padre, text=texto, command=comando, relief="flat", bd=0, cursor="hand2",
                         padx=15, pady=7, font=("Segoe UI", 10, "bold"),
                         fg="white" if principal else TINTA, bg=ACENTO if principal else "#E6EBF3",
                         activebackground="#CDE9E3", activeforeground=TINTA)

    def seleccionar(self):
        ruta = filedialog.askdirectory(mustexist=True, parent=self.ventana)
        if ruta:
            self.ruta.delete(0, "end")
            self.ruta.insert(0, ruta)

    def iniciar(self, evento=None):
        ruta = self.ruta.get().strip().strip('"')
        if not ruta or self.ruta["state"] == "disabled":
            return
        self.cancelar.clear()
        self.informe = None
        self.mostrar(self.archivos)
        for valor in self.valores:
            valor.config(text="—")
        for widget in (self.elegir, self.ruta, self.guardar, self.abrir):
            widget.config(state="disabled")
        self.accion.config(text="Cancelar", command=self.cancelar.set)
        self.estado.config(text="Analizando…")

        def ejecutar():
            def progreso(cantidad, peso):
                self.eventos.put(f"Analizando…   {cantidad} archivos   ·   {tamano(peso)}")

            try:
                self.eventos.put(analizar(Path(ruta).expanduser(), self.cancelar, progreso))
            except Exception as error:
                self.eventos.put(error)

        threading.Thread(target=ejecutar, daemon=True).start()
        self.ventana.after(100, self.recibir)

    def recibir(self):
        while not self.eventos.empty():
            resultado = self.eventos.get_nowait()
            if isinstance(resultado, str):
                self.estado.config(text=resultado)
                continue
            self.accion.config(text="Analizar", command=self.iniciar)
            self.elegir.config(state="normal")
            self.ruta.config(state="normal")
            if isinstance(resultado, Exception):
                self.estado.config(text="No se pudo analizar la carpeta.")
                messagebox.showerror("Error de lectura", str(resultado), parent=self.ventana)
                return
            self.informe = resultado
            self.guardar.config(state="normal" if resultado.grupos else "disabled")
            for valor, dato in zip(self.valores, (tamano(resultado.total), resultado.archivos, resultado.omitidos)):
                valor.config(text=dato)
            estado = "Cancelado · Resultados parciales" if resultado.cancelado else "Análisis finalizado"
            self.estado.config(text=f"{estado}   ·   {resultado.raiz}")
            self.mostrar(self.archivos)
            return
        self.ventana.after(100, self.recibir)

    def mostrar(self, archivos):
        self.archivos = archivos
        self.carpetas.config(bg="#E6EBF3" if archivos else ACENTO, fg=TINTA if archivos else "white")
        self.grandes.config(bg=ACENTO if archivos else "#E6EBF3", fg="white" if archivos else TINTA)
        self.tabla.heading("ruta", text=f"Los {LIMITE} archivos más grandes" if archivos else "Carpeta")
        self.tabla.delete(*self.tabla.get_children())
        self.rutas.clear()
        self.abrir.config(state="disabled")
        if not self.informe:
            return
        datos = self.informe
        filas = datos.grandes if archivos else sorted(
            ((peso, ruta) for ruta, peso in datos.grupos.items()), reverse=True
        )
        ancho = 410
        for peso, ruta in filas:
            nombre = str(ruta.relative_to(datos.raiz)) if ruta != datos.raiz else "[Archivos en la raíz]"
            porcentaje = peso / datos.total if datos.total else 0
            fila = self.tabla.insert("", "end", values=(nombre, tamano(peso), f"{porcentaje:.1%}".replace(".", ",")))
            self.rutas[fila] = ruta.parent if archivos else ruta
            ancho = max(ancho, len(nombre) * 10 + 24)
        self.tabla.column("ruta", width=ancho)

    def actualizar_seleccion(self, evento):
        self.abrir.config(state="normal" if self.tabla.selection() else "disabled")

    def abrir_carpeta(self, evento=None):
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        ruta = self.rutas[seleccion[0]]
        try:
            if not ruta.is_dir():
                raise FileNotFoundError(f"No se encuentra la carpeta {ruta}")
            if os.name == "nt":
                os.startfile(ruta)
            else:
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(ruta)])
        except OSError as error:
            messagebox.showerror("No se pudo abrir la ubicación", str(error), parent=self.ventana)

    def exportar_csv(self):
        destino = filedialog.asksaveasfilename(parent=self.ventana, defaultextension=".csv",
                                               filetypes=[("Archivo CSV", "*.csv")], initialfile="espacio.csv")
        if destino:
            try:
                exportar(self.informe, destino)
                self.estado.config(text=f"Informe guardado en {destino}")
            except OSError as error:
                messagebox.showerror("No se pudo guardar", str(error), parent=self.ventana)

    def cerrar(self):
        self.cancelar.set()
        self.ventana.destroy()


if __name__ == "__main__":
    raiz = tk.Tk()
    Analizador(raiz)
    raiz.mainloop()
