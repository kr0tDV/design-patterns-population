from __future__ import annotations

import os
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import messagebox, ttk

from gui import App
from population_model import ValidationError
from patterns.creational import (
    PresetRegistry,
    SimulationPreset,
    get_factory,
)


class Lab2App(App):
    """GUI лабораторной работы №2 (Abstract Factory + Prototype)."""

    def __init__(self):
        self.registry = PresetRegistry()
        super().__init__()
        self.title("Моделирование популяции — ЛР2 (Фабрика + Прототип)")

    def _build_ui(self):
        super()._build_ui()

        # Левая панель базового App — это первый дочерний фрейм
        left_panel = self.winfo_children()[0]

        ttk.Label(left_panel, text="Прототип (пресет):").pack(
            anchor="w", pady=(14, 0)
        )

        names = self.registry.names()
        self._preset_keys = list(names.keys())
        self._preset_labels = [names[k] for k in self._preset_keys]

        self.preset_var = tk.StringVar(value=self._preset_labels[0])
        self.preset_combo = ttk.Combobox(
            left_panel,
            textvariable=self.preset_var,
            values=self._preset_labels,
            state="readonly",
            width=28,
        )
        self.preset_combo.pack(anchor="w", pady=(2, 4))

        ttk.Button(
            left_panel,
            text="Применить прототип (клонировать)",
            command=self.on_apply_prototype,
        ).pack(fill=tk.X, pady=4)

    def _apply_preset_to_fields(self, preset: SimulationPreset) -> None:
        self.vars["N0"].set(str(preset.N0))
        self.vars["r"].set(str(preset.r))
        self.vars["K"].set(str(preset.K))
        self.vars["dt"].set(str(preset.dt))
        self.vars["steps"].set(str(preset.steps))
        self.model_var.set(preset.model)

    def on_apply_prototype(self):
        label = self.preset_var.get()
        try:
            idx = self._preset_labels.index(label)
        except ValueError:
            return
        key = self._preset_keys[idx]
        try:
            cloned = self.registry.get_clone(key)
        except KeyError as e:
            messagebox.showerror("Ошибка прототипа", str(e))
            return
        self._apply_preset_to_fields(cloned)

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()

            # --- Абстрактная фабрика: выбираем семейство продуктов ---
            factory = get_factory(self.model_var.get())
            model = factory.create_model(N0, r, K, dt)
            plot_builder = factory.create_plot_builder()

            values = model.calculate(steps)
            times = model.time_axis(steps)
        except (ValidationError, ValueError) as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        self._times, self._values = times, values
        self._fill_table(times, values)

        # Построение графика через продукт конкретной фабрики
        plot_builder.build(self.ax, times, values)
        self.canvas.draw()

        # --- Прототип: сохраняем текущие настройки как новый прототип ---
        current_preset = SimulationPreset(
            name=f"Последний расчёт ({model.model_description()})",
            N0=N0, r=r, K=K, dt=dt, steps=steps,
            model=self.model_var.get(),
        )
        self.registry.register("last_calc", current_preset)


def run():
    Lab2App().mainloop()


if __name__ == "__main__":
    run()