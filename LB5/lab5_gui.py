from __future__ import annotations

import os
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from gui import App
from population_model import ValidationError
from patterns.structural import (
    PlotSeries,
    PlotStyleFactory,
    SimulationFacade,
    SimulationResult,
)


class Lab5App(App):
    """GUI лабораторной работы №5 (Facade + Flyweight)."""

    def __init__(self):
        # Фасад + общая фабрика легковесов (один пул на приложение)
        self.style_factory = PlotStyleFactory()
        self.facade = SimulationFacade(style_factory=self.style_factory)
        super().__init__()
        self.title("Моделирование популяции — ЛР5 (Фасад + Приспособленец)")

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Режим отрисовки (Приспособленец):").pack(anchor="w")

        self.render_mode = tk.StringVar(value="single")
        ttk.Radiobutton(
            left_panel,
            text="Один ряд (стиль по модели)",
            variable=self.render_mode,
            value="single",
        ).pack(anchor="w")
        ttk.Radiobutton(
            left_panel,
            text="Сравнение: выбранная + противоположная модель",
            variable=self.render_mode,
            value="compare",
        ).pack(anchor="w")

        self.pool_label_var = tk.StringVar(value=self.facade.pool_info())
        ttk.Label(
            left_panel,
            textvariable=self.pool_label_var,
            foreground="#555555",
        ).pack(anchor="w", pady=(8, 2))

    def _update_pool_label(self):
        self.pool_label_var.set(self.facade.pool_info())

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()
            model = self.model_var.get()

            # --- Фасад: расчёт скрывает PopulationModel ---
            primary = self.facade.calculate(N0, r, K, dt, steps, model=model)
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        self._times = primary.times
        self._values = primary.values
        self._fill_table(primary.times, primary.values)

        # --- Приспособленец + Фасад: отрисовка ---
        if self.render_mode.get() == "single":
            self.facade.render_single(self.ax, primary, style_key=model)
        else:
            opposite_model = (
                "exponential" if model == "logistic" else "logistic"
            )
            try:
                secondary = self.facade.calculate(
                    N0, r, K, dt, steps, model=opposite_model
                )
            except ValidationError as e:
                messagebox.showerror("Ошибка валидации", str(e))
                return

            series = [
                PlotSeries(
                    style_key=model,
                    times=primary.times,
                    values=primary.values,
                    label=f"{model} (основная)",
                ),
                PlotSeries(
                    style_key=opposite_model,
                    times=secondary.times,
                    values=secondary.values,
                    label=f"{opposite_model} (сравнение)",
                ),
            ]
            self.facade.render_series(
                self.ax,
                series,
                title="Сравнение двух моделей (общие стили из пула)",
            )

        self.canvas.draw()
        self._update_pool_label()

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
            # --- Фасад: сохранение скрывает FileManager ---
            self.facade.save_csv(path, result)
            messagebox.showinfo("Готово", f"Сохранено:\n{path}")
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", str(e))

    def on_load(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            # --- Фасад: загрузка скрывает FileManager ---
            result = self.facade.load_csv(path)
        except Exception as e:
            messagebox.showerror("Ошибка загрузки", str(e))
            return

        self._times = result.times
        self._values = result.values
        self._fill_table(result.times, result.values)

        # Отрисовка загруженных данных с использованием стиля "comparison"
        self.facade.render_single(self.ax, result, style_key="comparison")
        self.canvas.draw()
        self._update_pool_label()

    def on_clear(self):
        super().on_clear()
        self._update_pool_label()


def run():
    Lab5App().mainloop()


if __name__ == "__main__":
    run()