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
from patterns.behavioral import (
    CalculateCommand,
    ClearCommand,
    CommandInvoker,
    LoadCsvCommand,
    SaveCsvCommand,
    SimulationReceiver,
    SimulationResult,
    StatisticsCommand,
)


class Lab7App(App):
    """GUI лабораторной работы №7 (Команда + Итератор)."""

    def __init__(self):
        self.receiver = SimulationReceiver()
        self.invoker = CommandInvoker(self.receiver)
        super().__init__()
        self.title("Моделирование популяции — ЛР7 (Команда + Итератор)")

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Команды:").pack(anchor="w")

        ttk.Button(
            left_panel,
            text="Отменить (Undo)",
            command=self.on_undo,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Повторить (Redo)",
            command=self.on_redo,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Статистика через Итератор",
            command=self.on_statistics,
        ).pack(fill=tk.X, pady=2)

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(8, 4))
        ttk.Label(left_panel, text="Итератор:").pack(anchor="w")

        self.reverse_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            left_panel,
            text="Обратный обход точек",
            variable=self.reverse_var,
            command=self._on_reverse_toggle,
        ).pack(anchor="w")

        self.iterator_info_var = tk.StringVar(value="Итератор: —")
        ttk.Label(
            left_panel,
            textvariable=self.iterator_info_var,
            foreground="#555555",
            wraplength=210,
            justify="left",
        ).pack(anchor="w", pady=(6, 2))

    def _on_reverse_toggle(self):
        current = self.receiver.get_current()
        if current is not None:
            self._fill_table_via_iterator(current)

    def _fill_table_via_iterator(self, result: SimulationResult):
        self.tree.delete(*self.tree.get_children())
        reverse = bool(self.reverse_var.get())
        iterator = self.receiver.collection.create_point_iterator(
            result, reverse=reverse
        )
        count = 0
        for point in iterator:
            self.tree.insert(
                "",
                tk.END,
                values=(f"{point.t:.3f}", f"{point.N:.3f}"),
            )
            count += 1
        direction = "обратный" if reverse else "прямой"
        self.iterator_info_var.set(
            f"Итератор: {direction} обход, точек: {count}"
        )

    def _sync_from_receiver(self):
        current = self.receiver.get_current()
        if current is None:
            self._times = []
            self._values = []
            self.tree.delete(*self.tree.get_children())
            self.ax.clear()
            self.canvas.draw()
            self.iterator_info_var.set("Итератор: нет данных")
            return

        self._times = current.times
        self._values = current.values
        self._fill_table_via_iterator(current)
        PlotBuilder.build(self.ax, current.times, current.values)
        self.canvas.draw()

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()
            command = CalculateCommand(
                receiver=self.receiver,
                N0=N0,
                r=r,
                K=K,
                dt=dt,
                steps=steps,
                model=self.model_var.get(),
            )
            self.invoker.execute(command)
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        self._sync_from_receiver()

    def on_save(self):
        if self.receiver.get_current() is None:
            messagebox.showinfo("Нет данных", "Сначала выполните расчёт")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV", "*.csv")]
        )
        if not path:
            return
        try:
            command = SaveCsvCommand(self.receiver, path)
            self.invoker.execute(command)
            messagebox.showinfo("Готово", f"Сохранено:\n{path}")
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", str(e))

    def on_load(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            command = LoadCsvCommand(self.receiver, path)
            self.invoker.execute(command)
        except Exception as e:
            messagebox.showerror("Ошибка загрузки", str(e))
            return

        self._sync_from_receiver()

    def on_clear(self):
        command = ClearCommand(self.receiver)
        self.invoker.execute(command)
        self._sync_from_receiver()

    def on_undo(self):
        if not self.invoker.can_undo():
            messagebox.showinfo("Undo", "Нечего отменять")
            return
        self.invoker.undo()
        self._sync_from_receiver()

    def on_redo(self):
        if not self.invoker.can_redo():
            messagebox.showinfo("Redo", "Нечего повторять")
            return
        self.invoker.redo()
        self._sync_from_receiver()

    def on_statistics(self):
        try:
            command = StatisticsCommand(self.receiver)
            stats = self.invoker.execute(command)
        except ValidationError as e:
            messagebox.showinfo("Статистика", str(e))
            return

        messagebox.showinfo(
            "Статистика (Итератор)",
            f"Точек: {stats['points']}\n"
            f"min={stats['min']:.3f}\n"
            f"max={stats['max']:.3f}\n"
            f"avg={stats['avg']:.3f}\n"
            f"final={stats['final']:.3f}\n"
            f"model={stats['model']}",
        )


def run():
    Lab7App().mainloop()


if __name__ == "__main__":
    run()