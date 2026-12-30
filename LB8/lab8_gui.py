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
    SimulationChainBuilder,
    SimulationContext,
)


class Lab8App(App):
    """GUI лабораторной работы №8 (Цепочка обязанностей)."""

    def __init__(self):
        super().__init__()
        self.title("Моделирование популяции — ЛР8 (Цепочка обязанностей)")

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Цепочка обязанностей:").pack(anchor="w")

        self.auto_correct_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            left_panel,
            text="Автокоррекция параметров",
            variable=self.auto_correct_var,
        ).pack(anchor="w", pady=(2, 2))

        self.show_trace_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            left_panel,
            text="Показать журнал цепочки",
            variable=self.show_trace_var,
        ).pack(anchor="w", pady=(2, 2))

        self.max_steps_var = tk.StringVar(value="1000")
        ttk.Label(left_panel, text="Макс. шагов (лимит цепочки):").pack(
            anchor="w", pady=(6, 0)
        )
        ttk.Entry(left_panel, textvariable=self.max_steps_var, width=20).pack(
            anchor="w"
        )

        # Область диагностики
        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Диагностика цепочки:").pack(anchor="w")
        self.diag_text = tk.Text(
            left_panel, height=14, width=34, wrap="word", state="disabled"
        )
        self.diag_text.pack(fill=tk.X, pady=(2, 4))

    def _set_diag_text(self, text: str) -> None:
        self.diag_text.configure(state="normal")
        self.diag_text.delete("1.0", tk.END)
        self.diag_text.insert("1.0", text)
        self.diag_text.configure(state="disabled")

    def _parse_max_steps(self) -> int:
        try:
            value = int(self.max_steps_var.get())
            return max(1, value)
        except ValueError:
            return 1000

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()
        except ValidationError as e:
            messagebox.showerror("Ошибка ввода", str(e))
            return

        context = SimulationContext(
            N0=N0,
            r=r,
            K=K,
            dt=dt,
            steps=steps,
            model=self.model_var.get(),
            auto_correct=bool(self.auto_correct_var.get()),
            max_steps=self._parse_max_steps(),
        )

        # --- Запуск цепочки обязанностей ---
        chain = SimulationChainBuilder.build_default(max_steps=context.max_steps)
        try:
            context = chain.handle(context)
        except ValidationError as e:
            # Некоторые звенья могли успеть добавить trace до отказа
            trace_lines = ["ЖУРНАЛ ЦЕПОЧКИ:"] + context.trace
            if context.warnings:
                trace_lines.append("\nПРЕДУПРЕЖДЕНИЯ:")
                trace_lines.extend("• " + w for w in context.warnings)
            trace_lines.append("\nОШИБКА (цепочка прервана):")
            trace_lines.append(str(e))
            self._set_diag_text("\n".join(trace_lines))
            messagebox.showerror("Запрос отклонён цепочкой", str(e))
            return

        # Синхронизируем поля с возможными автокоррекциями
        self.vars["N0"].set(str(context.N0))
        self.vars["r"].set(str(context.r))
        self.vars["K"].set(str(context.K))
        self.vars["dt"].set(str(context.dt))
        self.vars["steps"].set(str(context.steps))
        self.model_var.set(context.model)

        self._times = context.times
        self._values = context.values

        self._fill_table(context.times, context.values)
        title_suffix = (
            " [с предупреждениями]"
            if context.warnings
            else ""
        )
        PlotBuilder.build(
            self.ax,
            context.times,
            context.values,
            title=f"Динамика популяции ({context.model}){title_suffix}",
        )
        self.canvas.draw()

        # Формируем текст диагностики
        lines = []
        if self.show_trace_var.get():
            lines.append("ЖУРНАЛ ЦЕПОЧКИ:")
            lines.extend(context.trace)
            lines.append("")

        if context.warnings:
            lines.append("ПРЕДУПРЕЖДЕНИЯ:")
            lines.extend("• " + w for w in context.warnings)
            lines.append("")

        if context.diagnostics:
            lines.append("ДИАГНОСТИКА:")
            for k, v in context.diagnostics.items():
                lines.append(f"  {k} = {v}")
        else:
            lines.append("ДИАГНОСТИКА: отклонений не обнаружено")

        self._set_diag_text("\n".join(lines))


def run():
    Lab8App().mainloop()


if __name__ == "__main__":
    run()