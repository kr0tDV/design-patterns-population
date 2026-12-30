from __future__ import annotations

import os
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, Optional

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from plot_builder import PlotBuilder
from patterns.architecture import (
    CsvStorageAdapter,
    SimulationPresenter,
    SimulationResult,
    SimulationUseCase,
    SimulationView,
)


class TkinterSimulationView(tk.Frame, SimulationView):
    """
    Конкретная реализация View (Tkinter) для паттерна MVP.

    Отвечает только за отображение и сбор ввода. Вся логика находится
    в Presenter.
    """

    def __init__(self, master: tk.Misc) -> None:
        tk.Frame.__init__(self, master, padding=10)
        self._presenter: Optional[SimulationPresenter] = None
        self._build_ui()

    def _build_ui(self) -> None:
        left = ttk.Frame(self, padding=10)
        left.pack(side=tk.LEFT, fill=tk.Y)

        self.vars = {
            "N0": tk.StringVar(value="10"),
            "r": tk.StringVar(value="0.3"),
            "K": tk.StringVar(value="1000"),
            "dt": tk.StringVar(value="1"),
            "steps": tk.StringVar(value="50"),
        }
        labels = {
            "N0": "Начальная численность N0:",
            "r": "Скорость роста r:",
            "K": "Ёмкость среды K:",
            "dt": "Шаг dt:",
            "steps": "Кол-во шагов:",
        }
        for key in ("N0", "r", "K", "dt", "steps"):
            ttk.Label(left, text=labels[key]).pack(anchor="w", pady=(6, 0))
            ttk.Entry(left, textvariable=self.vars[key], width=20).pack(anchor="w")

        ttk.Label(left, text="Модель:").pack(anchor="w", pady=(6, 0))
        self.model_var = tk.StringVar(value="logistic")
        ttk.Radiobutton(
            left, text="Логистическая", variable=self.model_var, value="logistic"
        ).pack(anchor="w")
        ttk.Radiobutton(
            left, text="Экспоненциальная", variable=self.model_var, value="exponential"
        ).pack(anchor="w")

        self.btn_calc = ttk.Button(left, text="Рассчитать")
        self.btn_calc.pack(fill=tk.X, pady=(12, 4))

        self.btn_save = ttk.Button(left, text="Сохранить CSV")
        self.btn_save.pack(fill=tk.X, pady=4)

        self.btn_load = ttk.Button(left, text="Загрузить CSV")
        self.btn_load.pack(fill=tk.X, pady=4)

        self.btn_clear = ttk.Button(left, text="Очистить")
        self.btn_clear.pack(fill=tk.X, pady=4)

        right = ttk.PanedWindow(self, orient=tk.VERTICAL)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        table_frame = ttk.Frame(right)
        self.tree = ttk.Treeview(
            table_frame, columns=("t", "N"), show="headings", height=8
        )
        self.tree.heading("t", text="t")
        self.tree.heading("N", text="N")
        self.tree.column("t", width=80, anchor="center")
        self.tree.column("N", width=120, anchor="center")
        scroll = ttk.Scrollbar(
            table_frame, orient="vertical", command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        right.add(table_frame, weight=1)

        plot_frame = ttk.Frame(right)
        self.figure = Figure(figsize=(6, 3), dpi=100)
        self.ax = self.figure.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.figure, master=plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        right.add(plot_frame, weight=2)

    # --- Привязка Presenter ---

    def bind_presenter(self, presenter: SimulationPresenter) -> None:
        self._presenter = presenter
        self.btn_calc.configure(command=presenter.calculate)
        self.btn_save.configure(command=presenter.save)
        self.btn_load.configure(command=presenter.load)
        self.btn_clear.configure(command=presenter.clear)

    # --- Реализация интерфейса SimulationView ---

    def get_inputs(self) -> Dict[str, Any]:
        return {
            "N0": self.vars["N0"].get(),
            "r": self.vars["r"].get(),
            "K": self.vars["K"].get(),
            "dt": self.vars["dt"].get(),
            "steps": self.vars["steps"].get(),
            "model": self.model_var.get(),
        }

    def show_result(self, result: SimulationResult) -> None:
        self.tree.delete(*self.tree.get_children())
        for t, v in zip(result.times, result.values):
            self.tree.insert("", tk.END, values=(f"{t:.3f}", f"{v:.3f}"))

        PlotBuilder.build(
            self.ax, result.times, result.values, title=result.label
        )
        self.canvas.draw()

    def show_error(self, message: str) -> None:
        messagebox.showerror("Ошибка", message)

    def show_info(self, message: str) -> None:
        messagebox.showinfo("Информация", message)

    def set_save_enabled(self, enabled: bool) -> None:
        self.btn_save.configure(state="normal" if enabled else "disabled")

    def clear(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.ax.clear()
        self.canvas.draw()

    def ask_save_path(self) -> Optional[str]:
        return filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV", "*.csv")]
        )

    def ask_load_path(self) -> Optional[str]:
        return filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])


class Lab12App(tk.Tk):
    """
    Корневое окно лабораторной работы №12.

    Собирает слои Clean Architecture + MVP:
      Frameworks/Drivers -> Interface Adapters -> Application -> Domain.
    """

    def __init__(self) -> None:
        super().__init__()
        self.title("Моделирование популяции — ЛР12 (Clean Architecture + MVP)")
        self.geometry("1100x700")

        # 1. View (Interface Adapter, Tkinter)
        self.view = TkinterSimulationView(self)
        self.view.pack(fill=tk.BOTH, expand=True)

        # 2. Storage Adapter (Interface Adapter)
        storage = CsvStorageAdapter()

        # 3. Use Case (Application)
        use_case = SimulationUseCase(storage=storage)

        # 4. Presenter (Interface Adapter)
        presenter = SimulationPresenter(view=self.view, use_case=use_case)

        # 5. Связываем View и Presenter
        self.view.bind_presenter(presenter)


def run() -> None:
    Lab12App().mainloop()


if __name__ == "__main__":
    run()