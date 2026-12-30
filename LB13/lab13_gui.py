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
from patterns.microservices import (
    CircuitBreakerOpen,
    EventStore,
    SagaError,
    SimulationGateway,
    SimulationParams,
    SimulationQueryService,
    SimulationWriteService,
)


API_KEY = "population-demo-key"


class Lab13App(App):
    """GUI лабораторной работы №13 (микросервисные паттерны)."""

    def __init__(self):
        # Собираем «микросервисы»
        self.event_store = EventStore()
        self.write_service = SimulationWriteService(self.event_store)
        self.query_service = SimulationQueryService(self.event_store)
        self.gateway = SimulationGateway(
            write_service=self.write_service,
            query_service=self.query_service,
            event_store=self.event_store,
            api_key=API_KEY,
        )
        super().__init__()
        self.title("Моделирование популяции — ЛР13 (Микросервисы)")

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Распределённые паттерны:").pack(anchor="w")

        ttk.Button(
            left_panel,
            text="Имитировать сбой сервиса",
            command=self.on_simulate_failure,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Сбросить CircuitBreaker",
            command=self.on_reset_breaker,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Показать сводку и события",
            command=self.on_show_summary,
        ).pack(fill=tk.X, pady=2)

        self.breaker_var = tk.StringVar(value="CircuitBreaker: CLOSED")
        ttk.Label(
            left_panel,
            textvariable=self.breaker_var,
            foreground="#555555",
        ).pack(anchor="w", pady=(6, 2))

    # --- Действия ---

    def _read_params_as_domain(self) -> SimulationParams:
        N0, r, K, dt, steps = self._read_params()
        return SimulationParams(
            N0=N0, r=r, K=K, dt=dt, steps=steps,
            model=self.model_var.get(),
        )

    def _refresh_breaker_label(self):
        self.breaker_var.set(
            f"CircuitBreaker: {self.gateway.breaker.state} "
            f"(failures={self.gateway.breaker._failures})"
        )

    def on_calculate(self):
        try:
            params = self._read_params_as_domain()
            result = self.gateway.calculate(API_KEY, params)
        except (SagaError, CircuitBreakerOpen, PermissionError, ValidationError) as e:
            self._refresh_breaker_label()
            messagebox.showerror("Ошибка запроса", str(e))
            return

        self._times = result.times
        self._values = result.values
        self._fill_table(result.times, result.values)

        PlotBuilder.build(
            self.ax, result.times, result.values, title=result.label
        )
        self.canvas.draw()
        self._refresh_breaker_label()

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
            self.gateway.save_result(API_KEY, path)
            messagebox.showinfo("Готово", f"Сохранено:\n{path}")
        except Exception as e:
            messagebox.showerror("Ошибка сохранения", str(e))
        self._refresh_breaker_label()

    def on_load(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            result = self.gateway.load_result(API_KEY, path)
        except Exception as e:
            messagebox.showerror("Ошибка загрузки", str(e))
            return

        self._times = result.times
        self._values = result.values
        self._fill_table(result.times, result.values)
        PlotBuilder.build(self.ax, result.times, result.values, title=result.label)
        self.canvas.draw()
        self._refresh_breaker_label()

    def on_clear(self):
        try:
            self.gateway.clear(API_KEY)
        except Exception as e:
            messagebox.showerror("Ошибка очистки", str(e))
            return
        super().on_clear()
        self._refresh_breaker_label()

    # --- Демонстрация паттернов ---

    def on_simulate_failure(self):
        self.write_service.fail_next = True
        messagebox.showinfo(
            "Сбой сервиса",
            "Следующий запрос расчёта завершится сбоем. Saga выполнит "
            "компенсирующие действия, CircuitBreaker зафиксирует ошибку.",
        )

    def on_reset_breaker(self):
        self.gateway.breaker.reset()
        self._refresh_breaker_label()
        messagebox.showinfo("CircuitBreaker", "Предохранитель сброшен (CLOSED).")

    def on_show_summary(self):
        try:
            summary = self.gateway.summary(API_KEY)
            events = self.gateway.event_log(API_KEY)
        except Exception as e:
            messagebox.showerror("Ошибка", str(e))
            return

        lines = [
            "СВОДКА (QueryService + CircuitBreaker):",
            f"  events_total = {summary['events_total']}",
            f"  failed       = {summary['failed']}",
            f"  saved        = {summary['saved']}",
            f"  has_result   = {summary['has_result']}",
            f"  breaker      = {summary['breaker_state']}",
            "",
            "ЖУРНАЛ СОБЫТИЙ (Event Sourcing):",
        ]
        for ev in events[-15:]:
            lines.append(f"  [{ev.timestamp}] {ev.event_type}")

        lines.append("")
        lines.append("ЖУРНАЛ API GATEWAY:")
        for line in self.gateway.request_log[-10:]:
            lines.append(f"  {line}")

        messagebox.showinfo("Сводка", "\n".join(lines))


def run():
    Lab13App().mainloop()


if __name__ == "__main__":
    run()