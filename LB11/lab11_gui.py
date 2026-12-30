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
from patterns.behavioral import (
    DiagnosticTemplate,
    get_growth_strategy,
    get_template,
)


class Lab11App(App):
    """GUI лабораторной работы №11 (Стратегия + Шаблонный метод)."""

    def __init__(self):
        super().__init__()
        self.title("Моделирование популяции — ЛР11 (Стратегия + Шаблонный метод)")

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        # Добавляем третий вариант стратегии в существующий model_var
        ttk.Radiobutton(
            left_panel,
            text="Логистическая (Хойн, 2-й пор.)",
            variable=self.model_var,
            value="logistic_heun",
        ).pack(anchor="w")

        # Выбор шаблона (Template Method)
        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Шаблон расчёта (Template Method):").pack(anchor="w")

        self.template_var = tk.StringVar(value="standard")
        ttk.Radiobutton(
            left_panel,
            text="Стандартный",
            variable=self.template_var,
            value="standard",
        ).pack(anchor="w")
        ttk.Radiobutton(
            left_panel,
            text="С ограничением N ≥ 0",
            variable=self.template_var,
            value="clamped",
        ).pack(anchor="w")
        ttk.Radiobutton(
            left_panel,
            text="С диагностикой результата",
            variable=self.template_var,
            value="diagnostic",
        ).pack(anchor="w")

        # Область вывода диагностики/предупреждений
        ttk.Label(left_panel, text="Результат шаблона:").pack(anchor="w", pady=(8, 0))
        self.template_info_var = tk.StringVar(value="—")
        ttk.Label(
            left_panel,
            textvariable=self.template_info_var,
            foreground="#555555",
            wraplength=230,
            justify="left",
        ).pack(anchor="w", pady=(2, 4))

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()

            # --- Стратегия ---
            strategy = get_growth_strategy(self.model_var.get())

            # --- Шаблонный метод ---
            template = get_template(self.template_var.get())
            result = template.run(
                N0=N0,
                r=r,
                K=K,
                dt=dt,
                steps=steps,
                strategy=strategy,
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

        # Информация о работе шаблона
        warnings = result.metadata.get("warnings", [])
        diagnostics = result.metadata.get("diagnostics", {})
        clamped_count = result.metadata.get("clamped_count")

        info_lines = [
            f"Стратегия: {result.metadata.get('strategy_name')}",
            f"Шаблон: {result.metadata.get('template')}",
        ]
        if clamped_count is not None:
            info_lines.append(f"Ограничено значений N<0: {clamped_count}")
        if diagnostics:
            info_lines.append(
                f"Диагностика: min={diagnostics.get('min'):.3g}, "
                f"max={diagnostics.get('max'):.3g}, "
                f"final={diagnostics.get('final'):.3g}"
            )
        if warnings:
            info_lines.append("Предупреждения:")
            info_lines.extend(f"  • {w}" for w in warnings)

        self.template_info_var.set("\n".join(info_lines))


def run():
    Lab11App().mainloop()


if __name__ == "__main__":
    run()