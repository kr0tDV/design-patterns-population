from __future__ import annotations

import os
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from gui import App
from plot_builder import PlotBuilder
from population_model import ValidationError
from patterns.data_access import (
    ActiveRecordRun,
    Database,
    SimulationRepository,
    SimulationRun,
    SimulationRunMapper,
    UnitOfWork,
)


DB_FILENAME = "lab14_population.sqlite3"


class Lab14App(App):
    """GUI лабораторной работы №14 (Data Access Patterns)."""

    def __init__(self):
        db_path = os.path.join(os.path.dirname(__file__), DB_FILENAME)
        self.db = Database(db_path)
        self.mapper = SimulationRunMapper(self.db)
        self.repository = SimulationRepository(self.mapper)
        self.uow = UnitOfWork(self.repository)

        super().__init__()
        self.title("Моделирование популяции — ЛР14 (Data Access)")

        self._refresh_db_view()

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="База данных (Data Access):").pack(anchor="w")

        self.run_name_var = tk.StringVar(value="Прогон 1")
        ttk.Label(left_panel, text="Имя записи:").pack(anchor="w", pady=(4, 0))
        ttk.Entry(left_panel, textvariable=self.run_name_var, width=22).pack(anchor="w")

        ttk.Button(
            left_panel,
            text="Рассчитать и добавить в UoW",
            command=self.on_calc_and_stage_uow,
        ).pack(fill=tk.X, pady=(6, 2))

        ttk.Button(
            left_panel,
            text="Active Record: сохранить сразу",
            command=self.on_calc_and_save_active_record,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Commit UoW (сохранить пакет)",
            command=self.on_commit_uow,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Rollback UoW (отменить)",
            command=self.on_rollback_uow,
        ).pack(fill=tk.X, pady=2)

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(6, 4))
        ttk.Label(left_panel, text="Записи в БД (Repository):").pack(anchor="w")

        self.db_listbox = tk.Listbox(left_panel, height=7, width=30)
        self.db_listbox.pack(anchor="w", pady=(2, 2))

        ttk.Button(
            left_panel,
            text="Загрузить выбранную (Repository)",
            command=self.on_load_selected_repository,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Переименовать выбранную (UoW dirty)",
            command=self.on_rename_selected_uow,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Удалить выбранную (UoW removed)",
            command=self.on_delete_selected_uow,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Обновить список из БД",
            command=self._refresh_db_view,
        ).pack(fill=tk.X, pady=2)

        self.db_status_var = tk.StringVar(value="БД: 0 записей | UoW: new=0, dirty=0, removed=0")
        ttk.Label(
            left_panel,
            textvariable=self.db_status_var,
            foreground="#555555",
            wraplength=230,
            justify="left",
        ).pack(anchor="w", pady=(6, 2))

    # ------------------------------------------------------------------
    # Вспомогательные
    # ------------------------------------------------------------------

    def _make_run_from_inputs(self, compute: bool = True) -> SimulationRun:
        N0, r, K, dt, steps = self._read_params()
        run = SimulationRun(
            id=None,
            name=self.run_name_var.get().strip() or "Без имени",
            N0=N0,
            r=r,
            K=K,
            dt=dt,
            steps=steps,
            model=self.model_var.get(),
        )
        if compute:
            run.compute()
        return run

    def _show_result_arrays(self, times, values, title: str):
        self._times = list(times)
        self._values = list(values)
        self._fill_table(self._times, self._values)
        PlotBuilder.build(self.ax, self._times, self._values, title=title)
        self.canvas.draw()

    def _refresh_db_view(self):
        self.db_listbox.delete(0, tk.END)
        runs = self.repository.list_all()
        self._db_runs = runs
        for run in runs:
            self.db_listbox.insert(
                tk.END,
                f"#{run.id} | {run.name} | {run.model} | steps={run.steps}",
            )
        pending = self.uow.pending_summary()
        self.db_status_var.set(
            f"БД: {len(runs)} записей | "
            f"UoW: new={pending['new']}, "
            f"dirty={pending['dirty']}, "
            f"removed={pending['removed']}"
        )

    def _selected_run(self) -> SimulationRun | None:
        idx = self.db_listbox.curselection()
        if not idx:
            return None
        index = int(idx[0])
        if 0 <= index < len(self._db_runs):
            return self._db_runs[index]
        return None

    # ------------------------------------------------------------------
    # Data Mapper + Repository + Unit of Work
    # ------------------------------------------------------------------

    def on_calc_and_stage_uow(self):
        try:
            run = self._make_run_from_inputs(compute=True)
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        self.uow.register_new(run)
        self._show_result_arrays(run.times, run.values, f"[UoW new] {run.name}")
        self._refresh_db_view()
        messagebox.showinfo(
            "Unit of Work",
            "Расчёт зарегистрирован в UnitOfWork как новый объект.\n"
            "Нажмите «Commit UoW», чтобы сохранить в БД.",
        )

    def on_commit_uow(self):
        if not self.uow.has_pending():
            messagebox.showinfo("Unit of Work", "Нет отложенных изменений")
            return
        try:
            summary = self.uow.commit()
        except Exception as e:
            messagebox.showerror("Ошибка Commit UoW", str(e))
            return

        self._refresh_db_view()
        messagebox.showinfo(
            "Commit UoW",
            f"Зафиксировано:\n"
            f"  новых: {summary['new']}\n"
            f"  изменённых: {summary['dirty']}\n"
            f"  удалённых: {summary['removed']}",
        )

    def on_rollback_uow(self):
        summary = self.uow.rollback()
        self._refresh_db_view()
        messagebox.showinfo(
            "Rollback UoW",
            f"Отменены незафиксированные изменения:\n"
            f"  new={summary['new']}, dirty={summary['dirty']}, removed={summary['removed']}",
        )

    def on_load_selected_repository(self):
        run = self._selected_run()
        if run is None:
            messagebox.showinfo("Repository", "Выберите запись в списке")
            return

        loaded = self.repository.get(run.id)
        if loaded is None:
            messagebox.showerror("Repository", "Запись не найдена")
            return

        # Подставляем параметры в поля
        self.vars["N0"].set(str(loaded.N0))
        self.vars["r"].set(str(loaded.r))
        self.vars["K"].set(str(loaded.K))
        self.vars["dt"].set(str(loaded.dt))
        self.vars["steps"].set(str(loaded.steps))
        self.model_var.set(loaded.model)
        self.run_name_var.set(loaded.name)

        self._show_result_arrays(
            loaded.times,
            loaded.values,
            f"[Repository #{loaded.id}] {loaded.name}",
        )

    def on_rename_selected_uow(self):
        run = self._selected_run()
        if run is None:
            messagebox.showinfo("UoW", "Выберите запись в списке")
            return
        new_name = simpledialog.askstring(
            "Переименовать",
            "Новое имя записи:",
            initialvalue=run.name,
            parent=self,
        )
        if not new_name:
            return
        run.name = new_name.strip()
        self.uow.register_dirty(run)
        self._refresh_db_view()
        messagebox.showinfo(
            "Unit of Work",
            f"Запись #{run.id} помечена как изменённая (dirty).\n"
            "Нажмите «Commit UoW», чтобы сохранить изменения.",
        )

    def on_delete_selected_uow(self):
        run = self._selected_run()
        if run is None:
            messagebox.showinfo("UoW", "Выберите запись в списке")
            return
        if run.id is None:
            return
        self.uow.register_removed(run.id)
        self._refresh_db_view()
        messagebox.showinfo(
            "Unit of Work",
            f"Запись #{run.id} помечена на удаление (removed).\n"
            "Нажмите «Commit UoW», чтобы удалить её из БД.",
        )

    # ------------------------------------------------------------------
    # Active Record
    # ------------------------------------------------------------------

    def on_calc_and_save_active_record(self):
        try:
            N0, r, K, dt, steps = self._read_params()
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        record = ActiveRecordRun(
            db=self.db,
            id=None,
            name=self.run_name_var.get().strip() or "ActiveRecord",
            N0=N0, r=r, K=K, dt=dt, steps=steps,
            model=self.model_var.get(),
        )
        try:
            record.compute()
            record.save()  # Active Record сам сохраняет себя в БД
        except ValidationError as e:
            messagebox.showerror("Ошибка Active Record", str(e))
            return

        self._show_result_arrays(
            record.times,
            record.values,
            f"[ActiveRecord #{record.id}] {record.name}",
        )
        self._refresh_db_view()
        messagebox.showinfo(
            "Active Record",
            f"Запись сохранена сразу через record.save(). id={record.id}",
        )


def run():
    Lab14App().mainloop()


if __name__ == "__main__":
    run()