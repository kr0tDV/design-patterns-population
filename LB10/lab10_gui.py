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
    Observer,
    SimulationDataStore,
    SimulationResult,
    SimulationStateMachine,
)


# =====================================================================
# Конкретные наблюдатели
# =====================================================================


class StatusObserver(Observer):
    """Обновляет метку состояния и доступность кнопок."""

    def __init__(self, app: "Lab10App"):
        self.app = app

    def update(self, store: SimulationDataStore) -> None:
        self.app.state_var.set(
            f"Состояние: {store.state_name} — {store.state_description}"
        )
        if store.error:
            self.app.error_var.set(f"Ошибка: {store.error}")
        else:
            self.app.error_var.set("")

        # Включение/выключение кнопок сохранения и очистки
        if self.app.btn_save is not None:
            self.app.btn_save.configure(
                state="normal" if store.can_save else "disabled"
            )
        if self.app.btn_clear is not None:
            self.app.btn_clear.configure(
                state="normal" if store.can_clear else "disabled"
            )


class TableObserver(Observer):
    """Перестраивает таблицу результатов по данным store."""

    def __init__(self, app: "Lab10App"):
        self.app = app

    def update(self, store: SimulationDataStore) -> None:
        self.app.tree.delete(*self.app.tree.get_children())
        if store.result is None:
            return
        for t, v in zip(store.result.times, store.result.values):
            self.app.tree.insert(
                "", tk.END, values=(f"{t:.3f}", f"{v:.3f}")
            )


class PlotObserver(Observer):
    """Перерисовывает график по данным store."""

    def __init__(self, app: "Lab10App"):
        self.app = app

    def update(self, store: SimulationDataStore) -> None:
        if store.result is None:
            self.app.ax.clear()
            self.app.canvas.draw()
            return
        PlotBuilder.build(
            self.app.ax,
            store.result.times,
            store.result.values,
            title=store.result.label,
        )
        self.app.canvas.draw()


class LogObserver(Observer):
    """Ведёт журнал переходов состояний в текстовом поле."""

    def __init__(self, app: "Lab10App"):
        self.app = app
        self._last_state: str = ""

    def update(self, store: SimulationDataStore) -> None:
        if store.state_name and store.state_name != self._last_state:
            self._last_state = store.state_name
            line = f"[{store.state_name}] {store.message or store.state_description}"
            self.app.log_text.configure(state="normal")
            self.app.log_text.insert(tk.END, line + "\n")
            self.app.log_text.see(tk.END)
            self.app.log_text.configure(state="disabled")


# =====================================================================
# GUI
# =====================================================================


class Lab10App(App):
    """GUI лабораторной работы №10 (Наблюдатель + Состояние)."""

    def __init__(self):
        self.store = SimulationDataStore()
        self.state_machine = SimulationStateMachine(self.store)

        self.btn_save: ttk.Button | None = None
        self.btn_clear: ttk.Button | None = None

        super().__init__()
        self.title("Моделирование популяции — ЛР10 (Наблюдатель + Состояние)")

        self._attach_observers()
        # Первичная синхронизация представления с состоянием
        self.store.notify()

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        # Находим кнопки базового App для управления их доступностью
        for widget in left_panel.winfo_children():
            if isinstance(widget, ttk.Button):
                text = widget.cget("text")
                if text == "Сохранить CSV":
                    self.btn_save = widget
                elif text == "Очистить":
                    self.btn_clear = widget

        # Метка текущего состояния
        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Состояние (State):").pack(anchor="w")

        self.state_var = tk.StringVar(value="Состояние: —")
        ttk.Label(
            left_panel,
            textvariable=self.state_var,
            foreground="#1f77b4",
            wraplength=230,
            justify="left",
        ).pack(anchor="w", pady=(2, 2))

        self.error_var = tk.StringVar(value="")
        ttk.Label(
            left_panel,
            textvariable=self.error_var,
            foreground="#d62728",
            wraplength=230,
            justify="left",
        ).pack(anchor="w", pady=(0, 4))

        # Журнал переходов
        ttk.Label(left_panel, text="Журнал состояний:").pack(anchor="w")
        self.log_text = tk.Text(
            left_panel, height=8, width=32, wrap="word", state="disabled"
        )
        self.log_text.pack(fill=tk.X, pady=(2, 4))

    def _attach_observers(self):
        self.store.attach(StatusObserver(self))
        self.store.attach(TableObserver(self))
        self.store.attach(PlotObserver(self))
        self.store.attach(LogObserver(self))

    # --- Действия пользователя ---

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()
        except ValidationError as e:
            messagebox.showerror("Ошибка ввода", str(e))
            return

        try:
            self.state_machine.calculate(
                N0=N0, r=r, K=K, dt=dt, steps=steps,
                model=self.model_var.get(),
            )
        except ValidationError as e:
            # Состояние уже переведено в ErrorState наблюдателем
            messagebox.showerror("Ошибка валидации", str(e))

    def on_save(self):
        if not self.state_machine.state.can_save():
            messagebox.showinfo(
                "Сохранение недоступно",
                f"Текущее состояние: {self.state_machine.state.name}. "
                "Сначала выполните корректный расчёт."
            )
            return

        path = filedialog.asksaveasfilename(
            defaultextension=".csv", filetypes=[("CSV", "*.csv")]
        )
        if not path:
            return

        try:
            self.state_machine.save(path)
            messagebox.showinfo("Готово", f"Сохранено:\n{path}")
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", str(e))

    def on_clear(self):
        self.state_machine.clear()

    def on_load(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            times, values = FileManager.load_csv(path)
        except Exception as e:
            messagebox.showerror("Ошибка загрузки", str(e))
            return

        self.state_machine.load_external(
            times=times,
            values=values,
            label=f"CSV: {os.path.basename(path)}",
        )


def run():
    Lab10App().mainloop()


if __name__ == "__main__":
    run()