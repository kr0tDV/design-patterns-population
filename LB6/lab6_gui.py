from __future__ import annotations

import os
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from gui import App
from file_manager import FileManager
from plot_builder import PlotBuilder
from population_model import ValidationError
from patterns.structural import (
    SimulationProxy,
    SimulationResult,
    SimulationSubject,
)


class Lab6App(App):
    """GUI лабораторной работы №6 (Заместитель / Proxy)."""

    def __init__(self):
        # GUI работает только с интерфейсом SimulationSubject
        self.proxy: SimulationSubject = SimulationProxy(max_steps=500)
        super().__init__()
        self.title("Моделирование популяции — ЛР6 (Заместитель)")

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Заместитель (Proxy):").pack(anchor="w")

        self.allow_heavy_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            left_panel,
            text="Разрешить тяжёлые расчёты (снять защиту)",
            variable=self.allow_heavy_var,
            command=self._on_toggle_protection,
        ).pack(anchor="w", pady=(2, 4))

        ttk.Button(
            left_panel,
            text="Очистить кэш Proxy",
            command=self.on_clear_proxy_cache,
        ).pack(fill=tk.X, pady=4)

        self.stats_var = tk.StringVar(value="Статистика Proxy: —")
        ttk.Label(
            left_panel,
            textvariable=self.stats_var,
            foreground="#555555",
            wraplength=210,
            justify="left",
        ).pack(anchor="w", pady=(8, 2))

    def _on_toggle_protection(self):
        if isinstance(self.proxy, SimulationProxy):
            self.proxy.set_protection(
                allow_heavy=self.allow_heavy_var.get(),
                max_steps=500,
            )
            self._update_stats()

    def _update_stats(self):
        st = self.proxy.stats()
        self.stats_var.set(
            f"Статистика Proxy:\n"
            f"  real_subject: {st.get('real_subject_created')}\n"
            f"  запросов: {st.get('requests')}\n"
            f"  кэш: hits={st.get('cache_hits')}, "
            f"misses={st.get('cache_misses')}, size={st.get('cache_size')}\n"
            f"  заблокировано: {st.get('blocked')}"
        )

    def on_clear_proxy_cache(self):
        if isinstance(self.proxy, SimulationProxy):
            removed = self.proxy.clear_cache()
            self._update_stats()
            messagebox.showinfo("Кэш Proxy", f"Удалено записей: {removed}")

    def on_calculate(self):
        try:
            N0, r, K, dt, steps = self._read_params()
            model = self.model_var.get()

            # --- Обращение к интерфейсу SimulationSubject (Proxy) ---
            result: SimulationResult = self.proxy.calculate(
                N0=N0,
                r=r,
                K=K,
                dt=dt,
                steps=steps,
                model=model,
            )
        except ValidationError as e:
            self._update_stats()
            messagebox.showerror("Ошибка / блокировка Proxy", str(e))
            return

        self._times = result.times
        self._values = result.values
        self._fill_table(result.times, result.values)

        served_by = result.metadata.get("served_by", "—")
        PlotBuilder.build(
            self.ax,
            result.times,
            result.values,
            title=f"Динамика популяции ({served_by})",
        )
        self.canvas.draw()
        self._update_stats()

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
            FileManager.save_csv(path, self._times, self._values)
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

        self._times = times
        self._values = values
        self._fill_table(times, values)
        PlotBuilder.build(self.ax, times, values)
        self.canvas.draw()
        self._update_stats()

    def on_clear(self):
        super().on_clear()
        self._update_stats()


def run():
    Lab6App().mainloop()


if __name__ == "__main__":
    run()