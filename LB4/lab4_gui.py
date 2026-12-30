from __future__ import annotations

import os
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import messagebox, ttk

from gui import App
from plot_builder import PlotBuilder
from population_model import ValidationError
from patterns.structural import (
    CompositeScenario,
    LeafStage,
    NonNegativeDecorator,
    SeasonalFluctuationDecorator,
    SimulationComponent,
    StatisticsDecorator,
)


class Lab4App(App):
    """GUI лабораторной работы №4 (Composite + Decorator)."""

    def __init__(self):
        super().__init__()
        self.title("Моделирование популяции — ЛР4 (Компоновщик + Декоратор)")

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        # --- Компоновщик ---
        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Компоновщик (сценарий):").pack(anchor="w")

        self.composite_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            left_panel,
            text="Двухфазный сценарий",
            variable=self.composite_var,
        ).pack(anchor="w", pady=(2, 4))

        # --- Декораторы ---
        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(6, 4))
        ttk.Label(left_panel, text="Декораторы результата:").pack(anchor="w")

        self.seasonal_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            left_panel,
            text="Сезонные колебания (±10%)",
            variable=self.seasonal_var,
        ).pack(anchor="w")

        self.non_negative_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            left_panel,
            text="Ограничение N ≥ 0",
            variable=self.non_negative_var,
        ).pack(anchor="w")

        self.stats_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            left_panel,
            text="Добавить статистику",
            variable=self.stats_var,
        ).pack(anchor="w")

    def _build_component(self, steps: int) -> SimulationComponent:
        """Строит дерево компонентов (Компоновщик + Декораторы)."""
        if self.composite_var.get():
            scenario = CompositeScenario("Двухфазный сценарий")
            stage1 = LeafStage(
                name="Фаза 1: начальные условия",
                use_external_params=True,
            )
            stage2 = LeafStage(
                name="Фаза 2: ухудшение среды (K×0.6, r×0.8)",
                use_external_params=True,
                k_factor=0.6,
                r_factor=0.8,
            )
            steps1 = max(1, steps // 2)
            steps2 = max(1, steps - steps1)
            scenario.add(stage1, steps_override=steps1)
            scenario.add(stage2, steps_override=steps2)
            component: SimulationComponent = scenario
        else:
            component = LeafStage(
                name="Однофазный расчёт",
                use_external_params=True,
            )

        # Оборачивание декораторами (порядок применения важен)
        if self.seasonal_var.get():
            component = SeasonalFluctuationDecorator(
                component, amplitude=0.1, period=10.0
            )
        if self.non_negative_var.get():
            component = NonNegativeDecorator(component)
        if self.stats_var.get():
            component = StatisticsDecorator(component)

        return component

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()

            component = self._build_component(steps)
            result = component.run(
                N0=N0,
                r=r,
                K=K,
                dt=dt,
                steps=steps,
                model=self.model_var.get(),
            )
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
            title=result.title,
        )
        self.canvas.draw()

        if self.stats_var.get() or self.composite_var.get():
            stats = result.metadata.get("statistics")
            lines = [f"Структура: {component.describe()}"]
            if stats:
                lines.append(
                    f"min={stats['min']:.2f}, max={stats['max']:.2f}, "
                    f"avg={stats['avg']:.2f}, final={stats['final']:.2f}"
                )
            messagebox.showinfo("Результат декорирования", "\n".join(lines))


def run():
    Lab4App().mainloop()


if __name__ == "__main__":
    run()