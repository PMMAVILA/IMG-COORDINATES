"""Interfaz de escritorio (Tkinter) de IMG COORDINATES."""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk

from . import audio, core

APP_TITLE = "IMG COORDINATES"
COLUMNS = (("file", "Archivo", 170), ("dt", "Fecha y hora", 130),
           ("lat", "Latitud", 80), ("lon", "Longitud", 80),
           ("label", "Etiqueta", 110), ("status", "Estado", 80))


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1100x700")
        self.minsize(900, 560)
        self.rows: dict[str, dict] = {}     # iid -> datos de la foto
        self._photo = None
        self.out_dir = tk.StringVar()
        self.do_stamp = tk.BooleanVar(value=True)
        self.do_exif = tk.BooleanVar(value=True)
        self.v_date, self.v_time = tk.StringVar(), tk.StringVar()
        self.v_lat, self.v_lon, self.v_label = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self._build()
        audio.play_startup()

    # ------------------------------------------------------------ interfaz
    def _build(self) -> None:
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        ttk.Button(top, text="Agregar fotos…", command=self.add_files).pack(side="left")
        ttk.Button(top, text="Quitar selección", command=self.remove_selected).pack(side="left", padx=6)
        ttk.Button(top, text="Limpiar lista", command=self.clear).pack(side="left")

        self.footer = ttk.Label(self, text="Los originales no se modifican: se crean copias *_marcada. "
                                "La exactitud de las coordenadas depende de lo que usted ingrese.",
                                foreground="#666", padding=(8, 0, 8, 6))
        self.footer.pack(side="bottom", anchor="w")
        self.bottom = ttk.Frame(self, padding=8)
        self.bottom.pack(side="bottom", fill="x")

        body = ttk.Frame(self, padding=(8, 0))
        body.pack(fill="both", expand=True)
        right = ttk.Frame(body, padding=(10, 0, 0, 0))
        right.pack(side="right", fill="y")
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        self.tree = ttk.Treeview(left, columns=[c[0] for c in COLUMNS], show="headings",
                                 selectmode="extended")
        for key, title, width in COLUMNS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="w")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        self.canvas = tk.Canvas(right, width=380, height=270, bg="#222", highlightthickness=0)
        self.canvas.pack()
        self.canvas.create_text(190, 135, text="Vista previa", fill="#888")

        form = ttk.LabelFrame(right, text="Datos para las fotos seleccionadas", padding=8)
        form.pack(fill="x", pady=8)
        fields = (("Fecha (dd/mm/aaaa)", self.v_date), ("Hora (HH:MM)", self.v_time),
                  ("Latitud (-90 a 90)", self.v_lat), ("Longitud (-180 a 180)", self.v_lon),
                  ("Etiqueta (opcional)", self.v_label))
        for i, (text, var) in enumerate(fields):
            ttk.Label(form, text=text).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(form, textvariable=var, width=24).grid(row=i, column=1, pady=2, padx=(8, 0))
        btns = ttk.Frame(form)
        btns.grid(row=len(fields), column=0, columnspan=2, pady=(8, 0))
        ttk.Button(btns, text="Aplicar a seleccionadas", command=lambda: self.apply(False)).pack(side="left")
        ttk.Button(btns, text="Aplicar a todas", command=lambda: self.apply(True)).pack(side="left", padx=6)

        bottom = self.bottom
        ttk.Label(bottom, text="Carpeta de salida:").grid(row=0, column=0, sticky="w")
        ttk.Entry(bottom, textvariable=self.out_dir).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(bottom, text="Examinar…", command=self.pick_out).grid(row=0, column=2)
        ttk.Checkbutton(bottom, text="Dibujar fecha y coordenadas sobre la imagen",
                        variable=self.do_stamp, command=self.on_select).grid(row=1, column=1, sticky="w")
        ttk.Checkbutton(bottom, text="Escribir fecha y GPS en los metadatos EXIF",
                        variable=self.do_exif).grid(row=2, column=1, sticky="w")
        ttk.Button(bottom, text="Procesar fotos", command=self.process).grid(row=1, column=2, rowspan=2)
        self.progress = ttk.Progressbar(bottom)
        self.progress.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(8, 0))
        bottom.columnconfigure(1, weight=1)

    # ------------------------------------------------------------- acciones
    def add_files(self) -> None:
        exts = " ".join(f"*{e}" for e in core.SUPPORTED_EXTENSIONS)
        paths = filedialog.askopenfilenames(title="Seleccionar fotografías",
                                            filetypes=[("Imágenes", exts)])
        known = {r["path"] for r in self.rows.values()}
        for p in map(Path, paths):
            if p in known:
                continue
            dt = core.read_exif_datetime(p) or datetime.fromtimestamp(p.stat().st_mtime)
            iid = self.tree.insert("", "end")
            self.rows[iid] = {"path": p, "dt": dt.replace(second=0, microsecond=0),
                              "lat": "", "lon": "", "label": "", "status": "Pendiente"}
            self.refresh(iid)
            if not self.out_dir.get():
                self.out_dir.set(str(p.parent / "marcadas"))

    def refresh(self, iid: str) -> None:
        r = self.rows[iid]
        self.tree.item(iid, values=(r["path"].name, r["dt"].strftime("%d/%m/%Y %H:%M"),
                                    r["lat"], r["lon"], r["label"], r["status"]))

    def remove_selected(self) -> None:
        for iid in self.tree.selection():
            self.rows.pop(iid, None)
            self.tree.delete(iid)

    def clear(self) -> None:
        self.rows.clear()
        self.tree.delete(*self.tree.get_children())
        self.canvas.delete("all")

    def pick_out(self) -> None:
        d = filedialog.askdirectory(title="Carpeta de salida")
        if d:
            self.out_dir.set(d)

    def on_select(self, _event=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        r = self.rows[sel[0]]
        self.v_date.set(r["dt"].strftime("%d/%m/%Y"))
        self.v_time.set(r["dt"].strftime("%H:%M"))
        self.v_lat.set(r["lat"])
        self.v_lon.set(r["lon"])
        self.v_label.set(r["label"])
        self.show_preview(r)

    def show_preview(self, r: dict) -> None:
        try:
            with Image.open(r["path"]) as im:
                im = ImageOps.exif_transpose(im)
                im.thumbnail((380, 270))
                im = im.convert("RGB")
            if self.do_stamp.get() and r["lat"] and r["lon"]:
                im = core.draw_stamp(im, r["dt"], core.parse_coordinate(r["lat"], "lat"),
                                     core.parse_coordinate(r["lon"], "lon"), r["label"])
            self._photo = ImageTk.PhotoImage(im)
            self.canvas.delete("all")
            self.canvas.create_image(190, 135, image=self._photo)
        except Exception as e:  # vista previa es auxiliar; no debe interrumpir
            self.canvas.delete("all")
            self.canvas.create_text(190, 135, text=f"Sin vista previa\n{e}", fill="#c66")

    def _read_form(self) -> tuple[datetime, float, float, str]:
        return (core.parse_datetime(self.v_date.get(), self.v_time.get()),
                core.parse_coordinate(self.v_lat.get(), "lat"),
                core.parse_coordinate(self.v_lon.get(), "lon"),
                self.v_label.get().strip())

    def apply(self, to_all: bool) -> None:
        targets = self.tree.get_children() if to_all else self.tree.selection()
        if not targets:
            messagebox.showinfo(APP_TITLE, "Seleccione al menos una foto en la lista.")
            return
        try:
            dt, lat, lon, label = self._read_form()
        except ValueError as e:
            messagebox.showerror(APP_TITLE, str(e))
            return
        for iid in targets:
            self.rows[iid].update(dt=dt, lat=self.v_lat.get().strip().replace(",", "."),
                                  lon=self.v_lon.get().strip().replace(",", "."),
                                  label=label, status="Pendiente")
            self.refresh(iid)
        self.on_select()

    def process(self) -> None:
        if not self.rows:
            messagebox.showinfo(APP_TITLE, "Agregue fotografías primero.")
            return
        if not (self.do_stamp.get() or self.do_exif.get()):
            messagebox.showinfo(APP_TITLE, "Active al menos una opción: sello visual o EXIF.")
            return
        if not self.out_dir.get().strip():
            messagebox.showinfo(APP_TITLE, "Indique la carpeta de salida.")
            return
        jobs, errors = [], []
        for iid, r in self.rows.items():     # validar todo antes de escribir nada
            try:
                jobs.append((iid, r, core.parse_coordinate(r["lat"], "lat"),
                             core.parse_coordinate(r["lon"], "lon")))
            except ValueError as e:
                errors.append(f"{r['path'].name}: {e}")
        if errors:
            messagebox.showerror(APP_TITLE, "Corrija estos datos antes de procesar:\n\n"
                                 + "\n".join(errors[:12]))
            return
        if not messagebox.askyesno(APP_TITLE, f"Se crearán {len(jobs)} copia(s) marcada(s) en:\n"
                                   f"{self.out_dir.get()}\n\nLos originales no se modifican. ¿Continuar?"):
            return
        self.progress.configure(maximum=len(jobs), value=0)
        failed = 0
        for iid, r, lat, lon in jobs:
            try:
                core.process_image(r["path"], Path(self.out_dir.get()), r["dt"], lat, lon,
                                         r["label"], self.do_stamp.get(), self.do_exif.get())
                r["status"] = "Listo"
            except Exception as e:
                r["status"] = "Error"
                failed += 1
                errors.append(f"{r['path'].name}: {e}")
            self.refresh(iid)
            self.progress.step(1)
            self.update_idletasks()
        msg = f"Procesadas {len(jobs) - failed} de {len(jobs)} foto(s)."
        if errors:
            messagebox.showwarning(APP_TITLE, msg + "\n\nErrores:\n" + "\n".join(errors[:12]))
        else:
            messagebox.showinfo(APP_TITLE, msg)


    def destroy(self) -> None:
        audio.stop()
        super().destroy()


def main() -> None:
    App().mainloop()
