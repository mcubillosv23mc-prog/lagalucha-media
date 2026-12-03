"""Revisor de minutas local — interfaz de escritorio (Tkinter)."""
import offline_guard
offline_guard.activar()          # antes de cualquier otra cosa

import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import revisor


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Revisor de minutas — 100% local")
        self.geometry("1100x700")
        self.cfg = revisor.cargar_config()
        self.cola = queue.Queue()
        self.cancelar = False
        self.informe = ""
        self._ui()
        self.refrescar_normas()
        self.refrescar_modelos()
        self.after(150, self._bombear)

    # ---- UI ----
    def _ui(self):
        izq = ttk.LabelFrame(self, text="Normas / reglas", padding=6)
        izq.pack(side="left", fill="y", padx=8, pady=8)
        self.lista = tk.Listbox(izq, selectmode="multiple", width=34, exportselection=False)
        self.lista.pack(fill="both", expand=True)
        for txt, cmd in (("Nueva norma", self.nueva), ("Editar", self.editar),
                         ("Eliminar", self.eliminar), ("Seleccionar todas", self.todas),
                         ("Abrir carpeta", lambda: os.startfile(revisor.NORMAS_DIR)
                          if hasattr(os, "startfile") else None)):
            ttk.Button(izq, text=txt, command=cmd).pack(fill="x", pady=2)

        der = ttk.Frame(self, padding=6)
        der.pack(side="left", fill="both", expand=True)
        f = ttk.Frame(der); f.pack(fill="x")
        self.ruta = tk.StringVar()
        ttk.Entry(f, textvariable=self.ruta).pack(side="left", fill="x", expand=True)
        ttk.Button(f, text="Elegir minuta…", command=self.elegir).pack(side="left", padx=4)

        m = ttk.Frame(der); m.pack(fill="x", pady=6)
        ttk.Label(m, text="Modelo local:").pack(side="left")
        self.modelo = ttk.Combobox(m, width=30, state="readonly")
        self.modelo.pack(side="left", padx=4)
        ttk.Button(m, text="↻", width=3, command=self.refrescar_modelos).pack(side="left")

        ttk.Label(der, text="Instrucciones adicionales (prompt) para esta revisión:").pack(anchor="w")
        self.extra = tk.Text(der, height=5, wrap="word")
        self.extra.pack(fill="x")
        self.extra.insert("1.0", self.cfg.get("instrucciones", ""))

        b = ttk.Frame(der); b.pack(fill="x", pady=6)
        self.btn = ttk.Button(b, text="REVISAR MINUTA", command=self.iniciar)
        self.btn.pack(side="left")
        ttk.Button(b, text="Cancelar", command=lambda: setattr(self, "cancelar", True)).pack(side="left", padx=4)
        ttk.Button(b, text="Guardar informe…", command=self.guardar).pack(side="left")
        self.estado = ttk.Label(b, text="Listo. Sin conexión a internet.")
        self.estado.pack(side="left", padx=10)

        self.salida = tk.Text(der, wrap="word")
        self.salida.pack(fill="both", expand=True)

    def refrescar_normas(self):
        self.lista.delete(0, "end")
        for n in revisor.listar_normas():
            self.lista.insert("end", n)
        self.todas()

    def todas(self):
        self.lista.select_set(0, "end")

    def refrescar_modelos(self):
        try:
            ms = revisor.modelos_disponibles()
        except Exception:
            ms = []
            self.estado.config(text="Ollama no responde. Ábrelo e instala un modelo (ver README).")
        self.modelo["values"] = ms
        if ms:
            self.modelo.set(self.cfg.get("modelo") if self.cfg.get("modelo") in ms else ms[0])

    # ---- normas ----
    def nueva(self):
        self._editor("", "")

    def editar(self):
        s = self.lista.curselection()
        if s:
            n = self.lista.get(s[0])
            self._editor(n, revisor.leer_norma(n))

    def eliminar(self):
        for i in reversed(self.lista.curselection()):
            n = self.lista.get(i)
            if messagebox.askyesno("Eliminar", f"¿Eliminar la norma «{n}»?"):
                revisor.borrar_norma(n)
        self.refrescar_normas()

    def _editor(self, nombre, texto):
        w = tk.Toplevel(self); w.title("Norma"); w.geometry("700x500")
        ttk.Label(w, text="Nombre de la norma:").pack(anchor="w", padx=6, pady=(6, 0))
        e = ttk.Entry(w); e.pack(fill="x", padx=6); e.insert(0, nombre)
        ttk.Label(w, text="Texto de la norma (escribe o pega las reglas a verificar):").pack(anchor="w", padx=6)
        t = tk.Text(w, wrap="word"); t.pack(fill="both", expand=True, padx=6, pady=4)
        t.insert("1.0", texto)

        def ok():
            try:
                revisor.guardar_norma(e.get(), t.get("1.0", "end").strip())
            except ValueError as ex:
                return messagebox.showerror("Error", str(ex))
            w.destroy(); self.refrescar_normas()
        ttk.Button(w, text="Guardar", command=ok).pack(pady=6)

    # ---- revisión ----
    def elegir(self):
        r = filedialog.askopenfilename(filetypes=[("Minutas", "*.docx *.pdf *.txt *.md")])
        if r:
            self.ruta.set(r)

    def iniciar(self):
        normas = [self.lista.get(i) for i in self.lista.curselection()]
        if not self.ruta.get() or not normas or not self.modelo.get():
            return messagebox.showwarning("Falta algo", "Elige minuta, al menos una norma y un modelo.")
        self.cfg.update(modelo=self.modelo.get(), instrucciones=self.extra.get("1.0", "end").strip())
        revisor.guardar_config(self.cfg)
        self.cancelar = False
        self.btn.state(["disabled"])
        self.salida.delete("1.0", "end")
        threading.Thread(target=self._trabajo, args=(normas,), daemon=True).start()

    def _trabajo(self, normas):
        try:
            texto = revisor.leer_documento(self.ruta.get())
            if not texto.strip():
                raise ValueError("No se pudo extraer texto (¿PDF escaneado?).")
            inf = revisor.revisar(texto, normas, self.modelo.get(), self.cfg["instrucciones"],
                                  lambda m: self.cola.put(("estado", m)), lambda: self.cancelar)
            self.cola.put(("fin", inf))
        except Exception as ex:
            self.cola.put(("error", str(ex)))

    def _bombear(self):
        try:
            while True:
                k, v = self.cola.get_nowait()
                if k == "estado":
                    self.estado.config(text=v)
                elif k == "fin":
                    self.informe = v
                    self.salida.insert("1.0", v)
                    p = revisor.guardar_informe(v, self.ruta.get())
                    self.estado.config(text=f"Listo. Guardado en {p}")
                    self.btn.state(["!disabled"])
                else:
                    self.estado.config(text="Error")
                    self.btn.state(["!disabled"])
                    messagebox.showerror("Error", v)
        except queue.Empty:
            pass
        self.after(150, self._bombear)

    def guardar(self):
        r = filedialog.asksaveasfilename(defaultextension=".md")
        if r and self.informe:
            Path(r).write_text(self.informe, encoding="utf-8")


if __name__ == "__main__":
    App().mainloop()
