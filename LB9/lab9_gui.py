from __future__ import annotations

import os
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from file_manager import FileManager
from gui import App
from plot_builder import PlotBuilder
from population_model import ValidationError
from patterns.behavioral import (
    HistoryCaretaker,
    HistoryColleague,
    ParametersColleague,
    ResultColleague,
    SimulationMediator,
    SimulationOriginator,
)


class Lab9App(App):
    """GUI лабораторной работы №9 (Посредник + Снимок)."""

    def __init__(self):
        self._history_labels: list[str] = []

        # Создатель и опекун снимков
        self.originator = SimulationOriginator()
        self.caretaker = HistoryCaretaker()

        # Посредник
        self.mediator = SimulationMediator(self.originator, self.caretaker)

        super().__init__()
        self.title("Моделирование популяции — ЛР9 (Посредник + Снимок)")

        # Регистрируем коллег после создания базового UI
        self._register_colleagues()

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Снимок состояния (Memento):").pack(anchor="w")

        self.snapshot_var = tk.StringVar(value="")
        self.snapshot_combo = ttk.Combobox(
            left_panel,
            textvariable=self.snapshot_var,
            values=[],
            state="readonly",
            width=32,
        )
        self.snapshot_combo.pack(anchor="w", pady=(2, 4))

        ttk.Button(
            left_panel,
            text="Восстановить снимок",
            command=self.on_restore_snapshot,
        ).pack(fill=tk.X, pady=2)

        self.snapshots_info_var = tk.StringVar(value="Снимков: 0")
        ttk.Label(
            left_panel,
            textvariable=self.snapshots_info_var,
            foreground="#555555",
        ).pack(anchor="w", pady=(6, 2))

    def _register_colleagues(self):
        # Параметры
        self.param_colleague = ParametersColleague(
            mediator=self.mediator,
            get_vars=self._collect_params,
            set_params=self._apply_params,
        )

        # Результат (таблица + график)
        self.result_colleague = ResultColleague(
            mediator=self.mediator,
            fill_table=self._fill_table,
            plot_result=self._plot_result,
            clear_view=self._clear_view,
        )

        # История снимков
        self.history_colleague = HistoryColleague(
            mediator=self.mediator,
            set_labels=self._set_history_labels,
            on_error=lambda msg: messagebox.showerror("Ошибка", msg),
        )

        self.mediator.register(self.param_colleague)
        self.mediator.register(self.result_colleague)
        self.mediator.register(self.history_colleague)

    # ------------------------------------------------------------------
    # Колбэки для коллег
    # ------------------------------------------------------------------

    def _collect_params(self) -> dict:
        N0, r, K, dt, steps = self._read_params()
        return {
            "N0": N0,
            "r": r,
            "K": K,
            "dt": dt,
            "steps": steps,
            "model": self.model_var.get(),
        }

    def _apply_params(self, params: dict) -> None:
        self.vars["N0"].set(str(params["N0"]))
        self.vars["r"].set(str(params["r"]))
        self.vars["K"].set(str(params["K"]))
        self.vars["dt"].set(str(params["dt"]))
        self.vars["steps"].set(str(params["steps"]))
        self.model_var.set(params["model"])

    def _plot_result(self, times, values, label: str) -> None:
        PlotBuilder.build(self.ax, times, values, title=f"Динамика популяции — {label}")
        self.canvas.draw()

    def _clear_view(self) -> None:
        self._times = []
        self._values = []
        self.tree.delete(*self.tree.get_children())
        self.ax.clear()
        self.canvas.draw()

    def _set_history_labels(self, labels: list[str]) -> None:
        self._history_labels = list(labels)
        self.snapshot_combo["values"] = self._history_labels
        if self._history_labels:
            self.snapshot_combo.current(len(self._history_labels) - 1)
        self.snapshots_info_var.set(f"Снимков: {len(self._history_labels)}")

    # ------------------------------------------------------------------
    # Переопределённые действия базовых кнопок
    # ------------------------------------------------------------------

    def on_calculate(self):
        try:
            # Валидируем ввод на раннем этапе, чтобы не проходить через
            # посредника с явной ошибкой ValueError
            self._read_params()
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return
        # Отправляем событие посреднику — он координирует коллег
        self.param_colleague.send("calculate_requested")

    def on_clear(self):
        self.param_colleague.send("clear_requested")

    def on_save(self):
        # Сохранение идёт через FileManager, используя текущее состояние Originator
        times, values = self.originator.get_result()
        if not values:
            messagebox.showinfo("Нет данных", "Сначала выполните расчёт")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV", "*.csv")]
        )
        if not path:
            return
        try:
            FileManager.save_csv(path, times, values)
            messagebox.showinfo("Готово", f"Сохранено:\n{path}")
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", str(e))

    def on_load(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            times, values = FileManager.load_csv(path)
        except Exception as e:
            messagebox.showerror("Ошибка загрузки", str(e))
            return

        # Загрузка данных тоже идёт через посредника
        self.param_colleague.send(
            "data_loaded",
            {"times": times, "values": values, "label": f"CSV: {os.path.basename(path)}"},
        )

    # ------------------------------------------------------------------
    # Восстановление снимка
    # ------------------------------------------------------------------

    def on_restore_snapshot(self):
        if not self._history_labels:
            messagebox.showinfo("Снимки", "История снимков пуста")
            return
        index = self.snapshot_combo.current()
        if index < 0:
            return
        self.history_colleague.request_restore(index)


def run():
    Lab9App().mainloop()


if __name__ == "__main__":
    run()