from __future__ import annotations

import os
import queue as queue_mod
import sys

_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "population_app"))
if _APP_DIR not in sys.path:
    sys.path.append(_APP_DIR)

import tkinter as tk
from tkinter import messagebox, ttk

from gui import App
from plot_builder import PlotBuilder
from population_model import ValidationError
from patterns.concurrency import (
    CalculationTask,
    CalculationThreadPool,
    ProducerConsumerQueue,
    TaskFuture,
    TaskResult,
    TaskStatus,
)


class Lab15App(App):
    """GUI лабораторной работы №15 (Producer-Consumer + Thread Pool + Future)."""

    def __init__(self):
        # Инфраструктура concurrency-паттернов
        self.task_queue = ProducerConsumerQueue()
        self.pool = CalculationThreadPool(task_queue=self.task_queue, workers=3)

        # Inbox для уведомлений из воркеров (Tkinter не потокобезопасен)
        self._inbox: "queue_mod.Queue[TaskFuture]" = queue_mod.Queue()

        # Реестр задач
        self._tasks: list[TaskFuture] = []
        self._next_task_id: int = 1

        super().__init__()
        self.title("Моделирование популяции — ЛР15 (Многопоточность)")

        # Корректное завершение пула при закрытии
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        # Первый запуск поллинга inbox-очереди
        self.after(80, self._poll_inbox)

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------

    def _build_ui(self):
        super()._build_ui()

        left_panel = self.winfo_children()[0]

        # Находим кнопку «Рассчитать» базового App и переименовываем
        for w in left_panel.winfo_children():
            if isinstance(w, ttk.Button) and w.cget("text") == "Рассчитать":
                w.configure(text="Поставить в очередь")
                break

        ttk.Separator(left_panel, orient="horizontal").pack(fill=tk.X, pady=(10, 4))
        ttk.Label(left_panel, text="Многопоточность:").pack(anchor="w")

        # Имитация задержки для демонстрации параллельности
        self.delay_var = tk.StringVar(value="0")
        ttk.Label(left_panel, text="Имитация задержки (мс):").pack(anchor="w", pady=(4, 0))
        ttk.Entry(left_panel, textvariable=self.delay_var, width=10).pack(anchor="w")

        ttk.Button(
            left_panel,
            text="Батч из 4 задач (Thread Pool)",
            command=self.on_batch,
        ).pack(fill=tk.X, pady=(6, 2))

        ttk.Button(
            left_panel,
            text="Отменить все PENDING",
            command=self.on_cancel_pending,
        ).pack(fill=tk.X, pady=2)

        ttk.Button(
            left_panel,
            text="Показать результат выбранной",
            command=self.on_show_selected_result,
        ).pack(fill=tk.X, pady=2)

        self.pool_info_var = tk.StringVar(value="Очередь: 0 | В работе: 0 | Задач: 0")
        ttk.Label(
            left_panel,
            textvariable=self.pool_info_var,
            foreground="#555555",
            wraplength=230,
            justify="left",
        ).pack(anchor="w", pady=(6, 2))

        # Список задач (переиспользуем правую часть — создадим свой Treeview)
        right = self.winfo_children()[1]
        task_frame = ttk.Frame(right)

        self.task_tree = ttk.Treeview(
            task_frame,
            columns=("id", "name", "status", "wait", "elapsed"),
            show="headings",
            height=6,
        )
        for col, title, width in (
            ("id", "#", 40),
            ("name", "Задача", 220),
            ("status", "Статус", 90),
            ("wait", "Ожидание, мс", 100),
            ("elapsed", "Расчёт, мс", 100),
        ):
            self.task_tree.heading(col, text=title)
            self.task_tree.column(col, width=width, anchor="center")

        self.task_tree.pack(fill=tk.BOTH, expand=True)
        self.task_tree.bind("<Double-1>", lambda _e: self.on_show_selected_result())

        # Вставляем панель задач в существующий PanedWindow
        right.insert(0, task_frame)

    # ------------------------------------------------------------------
    # Жизненный цикл
    # ------------------------------------------------------------------

    def _on_close(self):
        try:
            # Сначала отменяем pending-задачи, потом останавливаем пул
            for tf in self._tasks:
                tf.cancel_if_pending()
            self.pool.shutdown(timeout=1.5)
        except Exception:
            pass
        self.destroy()

    # ------------------------------------------------------------------
    # Producer: постановка задач в очередь
    # ------------------------------------------------------------------

    def _make_task(self, name: str, steps: int, model: str) -> CalculationTask:
        try:
            N0, r, K, dt, _ = self._read_params()
        except ValidationError:
            raise

        try:
            delay_ms = max(0, int(self.delay_var.get() or "0"))
        except ValueError:
            delay_ms = 0

        task_id = self._next_task_id
        self._next_task_id += 1
        return CalculationTask(
            task_id=task_id,
            name=name,
            N0=N0,
            r=r,
            K=K,
            dt=dt,
            steps=steps,
            model=model,
            simulated_delay_ms=delay_ms,
        )

    def _submit_task(self, task: CalculationTask) -> TaskFuture:
        tf = TaskFuture(task)
        self._tasks.append(tf)

        # Подписка на завершение через Future: кладём в inbox, поллим в main-потоке
        tf.add_done_callback(lambda f: self._inbox.put(f))

        # Producer: помещаем в очередь (Consumer — воркеры ThreadPool)
        self.task_queue.put(tf)
        self._refresh_task_tree()
        return tf

    def on_calculate(self):
        # Переопределяем базовое поведение: теперь ставим задачу в очередь
        try:
            N0, r, K, dt, steps = self._read_params()
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        task = self._make_task(
            name=f"{self.model_var.get()}, steps={steps}",
            steps=steps,
            model=self.model_var.get(),
        )
        self._submit_task(task)

    def on_batch(self):
        """Ставит 4 задачи одновременно — демонстрация Thread Pool."""
        try:
            N0, r, K, dt, steps = self._read_params()
        except ValidationError as e:
            messagebox.showerror("Ошибка валидации", str(e))
            return

        # Разные steps и разные модели
        variants = [
            ("logistic", max(1, steps)),
            ("exponential", max(1, steps)),
            ("logistic", max(1, steps // 2)),
            ("exponential", max(1, steps // 2)),
        ]
        for model, st in variants:
            task = self._make_task(
                name=f"batch: {model}, steps={st}",
                steps=st,
                model=model,
            )
            self._submit_task(task)

    # ------------------------------------------------------------------
    # Отмена / просмотр результата
    # ------------------------------------------------------------------

    def on_cancel_pending(self):
        cancelled = 0
        for tf in self._tasks:
            if tf.cancel_if_pending():
                cancelled += 1
        self._refresh_task_tree()
        messagebox.showinfo(
            "Отмена", f"Отменено PENDING-задач: {cancelled}"
        )

    def on_show_selected_result(self):
        sel = self.task_tree.selection()
        if not sel:
            messagebox.showinfo("Результат", "Выберите задачу в списке")
            return
        iid = sel[0]
        try:
            idx = int(iid)
        except ValueError:
            return
        if not (0 <= idx < len(self._tasks)):
            return

        tf = self._tasks[idx]
        if tf.status != TaskStatus.DONE:
            messagebox.showinfo(
                "Результат",
                f"Задача #{tf.task.task_id} в статусе {tf.status.value}"
            )
            return

        try:
            result: TaskResult = tf.result(timeout=0)
        except Exception as e:
            messagebox.showerror("Ошибка результата", str(e))
            return

        self._times = list(result.times)
        self._values = list(result.values)
        self._fill_table(result.times, result.values)
        PlotBuilder.build(
            self.ax,
            result.times,
            result.values,
            title=f"Задача #{tf.task.task_id}: {tf.task.name}",
        )
        self.canvas.draw()

    # ------------------------------------------------------------------
    # Поллинг inbox (уведомления из воркеров)
    # ------------------------------------------------------------------

    def _poll_inbox(self):
        """Вызывается в main-потоке, безопасно обновляет Tkinter."""
        updated = False
        try:
            while True:
                tf = self._inbox.get_nowait()
                updated = True
                # Автоматически показываем результат последней завершённой задачи
                if tf.status == TaskStatus.DONE and not self._values:
                    # Показываем первый полученный результат
                    try:
                        result: TaskResult = tf.result(timeout=0)
                        self._times = list(result.times)
                        self._values = list(result.values)
                        self._fill_table(result.times, result.values)
                        PlotBuilder.build(
                            self.ax,
                            result.times,
                            result.values,
                            title=f"Задача #{tf.task.task_id}: {tf.task.name}",
                        )
                        self.canvas.draw()
                    except Exception:
                        pass
        except queue_mod.Empty:
            pass

        if updated:
            self._refresh_task_tree()

        self.after(80, self._poll_inbox)

    # ------------------------------------------------------------------
    # Отображение списка задач
    # ------------------------------------------------------------------

    def _refresh_task_tree(self):
        self.task_tree.delete(*self.task_tree.get_children())

        running = 0
        pending = 0
        for idx, tf in enumerate(self._tasks):
            status = tf.status
            if status == TaskStatus.RUNNING:
                running += 1
            elif status == TaskStatus.PENDING:
                pending += 1

            wait = f"{tf.wait_ms:.0f}" if tf.wait_ms is not None else "—"
            elapsed = f"{tf.elapsed_ms:.0f}" if tf.elapsed_ms is not None else "—"
            self.task_tree.insert(
                "",
                tk.END,
                iid=str(idx),
                values=(
                    tf.task.task_id,
                    tf.task.name,
                    status.value,
                    wait,
                    elapsed,
                ),
            )

        self.pool_info_var.set(
            f"Очередь: {self.task_queue.qsize()} | "
            f"В работе: {running} | "
            f"Ожидают: {pending} | "
            f"Всего задач: {len(self._tasks)}"
        )


def run():
    Lab15App().mainloop()


if __name__ == "__main__":
    run()