from __future__ import annotations

import os
import sys

# Подключаем population_app, чтобы работали импорты population_model, plot_builder и т.д.
_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import messagebox

from gui import App
from population_model import ValidationError
from plot_builder import PlotBuilder
from patterns.creational import (
    PopulationModelBuilder,
    SimulationConfigSingleton,
)


class Lab1App(App):
    """GUI лабораторной работы №1 с паттернами Singleton и Builder."""

    def _build_ui(self):
        super()._build_ui()

        cfg = SimulationConfigSingleton()
        for key in ("N0", "r", "K", "dt", "steps"):
            self.vars[key].set(str(cfg.get(key)))
        self.model_var.set(str(cfg.get("model")))

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()

            # Паттерн Builder: пошаговая сборка модели
            model = (
                PopulationModelBuilder()
                .set_N0(N0)
                .set_r(r)
                .set_K(K)
                .set_dt(dt)
                .set_model(self.model_var.get())
                .build()
            )
            values = model.calculate(steps)
            times = model.time_axis(steps)
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        # Паттерн Singleton: сохраняем параметры как значения по умолчанию
        cfg = SimulationConfigSingleton()
        cfg.set("N0", N0)
        cfg.set("r", r)
        cfg.set("K", K)
        cfg.set("dt", dt)
        cfg.set("steps", steps)
        cfg.set("model", self.model_var.get())

        self._times, self._values = times, values
        self._fill_table(times, values)
        PlotBuilder.build(self.ax, times, values)
        self.canvas.draw()


def run():
    Lab1App().mainloop()


if __name__ == "__main__":
    run()