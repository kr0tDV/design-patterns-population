from __future__ import annotations

import os
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from gui import App
from plot_builder import PlotBuilder
from population_model import ValidationError
from patterns.structural import (
    DataStoragePort,
    FileManagerAdapter,
    SimulationBridge,
    SimulationResult,
    get_implementor,
)


class Lab3App(App):
    """GUI лабораторной работы №3 (Adapter + Bridge)."""

    def __init__(self):
        # Адаптер к FileManager
        self.storage: DataStoragePort = FileManagerAdapter()
        self._last_method = "Метод Эйлера (1-й порядок)"
        super().__init__()
        self.title("Моделирование популяции — ЛР3 (Адаптер + Мост)")

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        # --- Выбор реализации для паттерна «Мост» ---
        ttk.Label(left_panel, text="Метод интегрирования:").pack(
            anchor="w", pady=(12, 0)
        )
        self.integration_var = tk.StringVar(value="euler")
        ttk.Radiobutton(
            left_panel,
            text="Метод Эйлера",
            variable=self.integration_var,
            value="euler",
        ).pack(anchor="w")
        ttk.Radiobutton(
            left_panel,
            text="Метод Хойна (2-й порядок)",
            variable=self.integration_var,
            value="heun",
        ).pack(anchor="w")

    def _read_params(self):
        try:
            return (
                float(self.vars["N0"].get()),
                float(self.vars["r"].get()),
                float(self.vars["K"].get()),
                float(self.vars["dt"].get()),
                int(self.vars["steps"].get()),
            )
        except ValueError as e:
            raise ValidationError(f"Некорректное числовое значение: {e}")

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()

            # --- Мост: абстракция + подменяемая реализация ---
            implementor = get_implementor(self.integration_var.get())
            bridge = SimulationBridge(implementor)
            result: SimulationResult = bridge.calculate(
                N0=N0,
                r=r,
                K=K,
                dt=dt,
                steps=steps,
                model=self.model_var.get(),
            )
            self._last_method = bridge.method_name
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        self._times = result.times
        self._values = result.values

        self._fill_table(result.times, result.values)
        PlotBuilder.build(
            self.ax,
            result.times,
            result.values,
            title=f"Динамика популяции ({self._last_method})",
        )
        self.canvas.draw()

    def on_save(self):
        if not self._values:
            messagebox.showinfo("Нет данных", "Сначала выполните расчёт")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV", "*.csv")]
        )
        if not path:
            return
        try:
            result = SimulationResult(times=self._times, values=self._values)
            # --- Адаптер: объектный вызов вместо статического FileManager ---
            self.storage.save(path, result)
            messagebox.showinfo("Готово", f"Сохранено:\n{path}")
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", str(e))

    def on_load(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            # --- Адаптер: возвращает объект SimulationResult ---
            result: SimulationResult = self.storage.load(path)
        except Exception as e:
            messagebox.showerror("Ошибка загрузки", str(e))
            return

        self._times = result.times
        self._values = result.values

        self._fill_table(result.times, result.values)
        PlotBuilder.build(self.ax, result.times, result.values)
        self.canvas.draw()


def run():
    Lab3App().mainloop()


if __name__ == "__main__":
    run()