from __future__ import annotations

import queue
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, List, Optional

from population_model import PopulationModel, ValidationError


# =====================================================================
# Статусы и результат задачи
# =====================================================================


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    DONE = "DONE"
    ERROR = "ERROR"
    CANCELLED = "CANCELLED"


@dataclass
class CalculationTask:
    """
    Описание задачи расчёта (данные, которые передаются в очередь
    от GUI к воркерам).
    """

    task_id: int
    name: str
    N0: float
    r: float
    K: float
    dt: float
    steps: int
    model: str
    # Имитация задержки для демонстрации параллельности (мс)
    simulated_delay_ms: int = 0

    def to_params_dict(self) -> dict:
        return {
            "N0": self.N0,
            "r": self.r,
            "K": self.K,
            "dt": self.dt,
            "steps": self.steps,
            "model": self.model,
        }


@dataclass
class TaskResult:
    """Результат выполненной задачи."""

    times: List[float]
    values: List[float]
    model: str
    steps: int


# =====================================================================
# 1. FUTURE / PROMISE
# =====================================================================


class TaskFuture:
    """
    Future/Promise — объект-«пустышка», представляющий результат
    задачи, которая будет выполнена асинхронно.

    Инкапсулирует `concurrent.futures.Future` и добавляет:
      - статус выполнения (PENDING / RUNNING / DONE / ERROR / CANCELLED);
      - метаданные задачи и тайминги;
      - потокобезопасные переходы состояний.
    """

    def __init__(self, task: CalculationTask) -> None:
        self.task = task
        self.created_at: float = time.time()
        self.started_at: Optional[float] = None
        self.finished_at: Optional[float] = None
        self._status: TaskStatus = TaskStatus.PENDING
        self._lock = threading.Lock()
        self._future: Future = Future()

    # --- Состояние ---

    @property
    def status(self) -> TaskStatus:
        with self._lock:
            return self._status

    @property
    def elapsed_ms(self) -> Optional[float]:
        if self.started_at is not None and self.finished_at is not None:
            return (self.finished_at - self.started_at) * 1000.0
        return None

    @property
    def wait_ms(self) -> Optional[float]:
        if self.finished_at is not None:
            return (self.finished_at - self.created_at) * 1000.0
        return None

    # --- Переходы состояний (вызываются воркерами) ---

    def mark_running(self) -> bool:
        """
        Переводит задачу PENDING → RUNNING.
        Возвращает False, если задача уже отменена.
        """
        with self._lock:
            if self._status != TaskStatus.PENDING:
                return False
            self._status = TaskStatus.RUNNING
            self.started_at = time.time()
            return True

    def mark_done(self, result: TaskResult) -> None:
        with self._lock:
            self._status = TaskStatus.DONE
            self.finished_at = time.time()
        self._future.set_result(result)

    def mark_error(self, exc: BaseException) -> None:
        with self._lock:
            self._status = TaskStatus.ERROR
            self.finished_at = time.time()
        self._future.set_exception(exc)

    def cancel_if_pending(self) -> bool:
        """
        Отмена из GUI. Если задача ещё PENDING — переводит в CANCELLED
        и возвращает True. Если RUNNING/DONE — вернёт False.
        """
        with self._lock:
            if self._status != TaskStatus.PENDING:
                return False
            self._status = TaskStatus.CANCELLED
            self.finished_at = time.time()
            self._future.cancel()
            return True

    # --- API Future ---

    def add_done_callback(self, callback: Callable[["TaskFuture"], None]) -> None:
        """Подписка на завершение задачи (вызывается в потоке воркера!)."""
        self._future.add_done_callback(lambda _f, tf=self: callback(tf))

    def result(self, timeout: Optional[float] = None) -> TaskResult:
        return self._future.result(timeout=timeout)

    def exception(self, timeout: Optional[float] = None) -> Optional[BaseException]:
        return self._future.exception(timeout=timeout)

    def done(self) -> bool:
        return self._future.done()


# =====================================================================
# 2. PRODUCER-CONSUMER (потокобезопасная очередь)
# =====================================================================


class ProducerConsumerQueue:
    """
    Producer-Consumer — обёртка над `queue.Queue`, инкапсулирующая
    протокол «положил-забрал» между GUI (producer) и рабочими потоками
    (consumers).
    """

    def __init__(self, maxsize: int = 0) -> None:
        self._queue: "queue.Queue[TaskFuture]" = queue.Queue(maxsize=maxsize)

    def put(self, task_future: TaskFuture) -> None:
        """Продюсер: положить задачу в очередь."""
        self._queue.put(task_future)

    def get(self, timeout: Optional[float] = None) -> TaskFuture:
        """Потребитель: забрать задачу (блокируется до появления)."""
        return self._queue.get(timeout=timeout)

    def qsize(self) -> int:
        return self._queue.qsize()

    def empty(self) -> bool:
        return self._queue.empty()


# =====================================================================
# 3. THREAD POOL (пул воркеров)
# =====================================================================


class CalculationThreadPool:
    """
    Thread Pool — фиксированное число потоков-демонов, которые
    переиспользуются для выполнения задач из очереди.

    Каждый воркер:
      1. забирает TaskFuture из ProducerConsumerQueue;
      2. переводит задачу в RUNNING;
      3. выполняет расчёт через PopulationModel (при необходимости —
         имитация задержки);
      4. публикует результат в Future.
    """

    def __init__(
        self,
        task_queue: ProducerConsumerQueue,
        workers: int = 3,
    ) -> None:
        if workers < 1:
            raise ValidationError("Количество воркеров должно быть >= 1")
        self.task_queue = task_queue
        self.workers = workers
        self._stop_event = threading.Event()
        self._threads: List[threading.Thread] = []
        self._start_workers()

    def _start_workers(self) -> None:
        for i in range(self.workers):
            t = threading.Thread(
                target=self._worker_loop,
                name=f"CalcWorker-{i}",
                daemon=True,
            )
            t.start()
            self._threads.append(t)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                task_future = self.task_queue.get(timeout=0.3)
            except queue.Empty:
                continue

            # Если задача уже отменена — пропускаем
            if not task_future.mark_running():
                continue

            self._run_task(task_future)

    def _run_task(self, task_future: TaskFuture) -> None:
        task = task_future.task
        try:
            if task.simulated_delay_ms > 0:
                time.sleep(task.simulated_delay_ms / 1000.0)

            pop_model = PopulationModel(
                N0=task.N0,
                r=task.r,
                K=task.K,
                dt=task.dt,
                model=task.model,
            )
            values = pop_model.calculate(task.steps)
            times = pop_model.time_axis(task.steps)

            result = TaskResult(
                times=times,
                values=values,
                model=task.model,
                steps=task.steps,
            )
            task_future.mark_done(result)
        except Exception as e:
            task_future.mark_error(e)

    def shutdown(self, timeout: float = 2.0) -> None:
        self._stop_event.set()
        for t in self._threads:
            t.join(timeout=timeout)
        self._threads.clear()