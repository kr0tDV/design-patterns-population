from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterator, List, Optional, Tuple

from file_manager import FileManager
from population_model import PopulationModel, ValidationError


# =====================================================================
# Объект результата и коллекция результатов
# =====================================================================


@dataclass
class SimulationResult:
    """Результат одного расчёта модели популяции."""

    times: List[float]
    values: List[float]
    model: str
    steps: int
    metadata: Dict[str, object] = field(default_factory=dict)


@dataclass
class Point:
    """Точка ряда: время и численность."""

    t: float
    N: float


class PointsIterator(Iterator[Point]):
    """
    Итератор точек результата (паттерн «Итератор»).

    Позволяет обходить пары (t, N) без раскрытия внутреннего
    устройства SimulationResult. Поддерживает:
      - прямой обход (по умолчанию);
      - обратный обход (reverse=True);
      - фильтрацию по предикату (predicate).
    """

    def __init__(
        self,
        result: SimulationResult,
        reverse: bool = False,
        predicate: Optional[Callable[[Point], bool]] = None,
    ) -> None:
        points = [
            Point(t=t, N=n)
            for t, n in zip(result.times, result.values)
        ]
        if predicate is not None:
            points = [p for p in points if predicate(p)]
        if reverse:
            points.reverse()
        self._points = points
        self._index = 0

    def __iter__(self) -> "PointsIterator":
        return self

    def __next__(self) -> Point:
        if self._index >= len(self._points):
            raise StopIteration
        point = self._points[self._index]
        self._index += 1
        return point

    def __len__(self) -> int:
        return len(self._points)


class ResultsHistoryIterator(Iterator[SimulationResult]):
    """Итератор по истории расчётов коллекции."""

    def __init__(self, results: List[SimulationResult], reverse: bool = False):
        self._results = list(results)
        if reverse:
            self._results.reverse()
        self._index = 0

    def __iter__(self) -> "ResultsHistoryIterator":
        return self

    def __next__(self) -> SimulationResult:
        if self._index >= len(self._results):
            raise StopIteration
        result = self._results[self._index]
        self._index += 1
        return result


class SimulationResultCollection:
    """
    Агрегат (Aggregate) для паттерна «Итератор».

    Хранит историю результатов расчётов и умеет создавать итераторы
    для обхода точек и истории.
    """

    def __init__(self) -> None:
        self._results: List[SimulationResult] = []

    def add(self, result: SimulationResult) -> None:
        self._results.append(result)

    def clear(self) -> None:
        self._results.clear()

    def items(self) -> List[SimulationResult]:
        return list(self._results)

    def set_items(self, items: List[SimulationResult]) -> None:
        self._results = list(items)

    def create_point_iterator(
        self,
        result: SimulationResult,
        reverse: bool = False,
        predicate: Optional[Callable[[Point], bool]] = None,
    ) -> PointsIterator:
        return PointsIterator(result, reverse=reverse, predicate=predicate)

    def create_history_iterator(
        self, reverse: bool = False
    ) -> ResultsHistoryIterator:
        return ResultsHistoryIterator(self._results, reverse=reverse)


# =====================================================================
# Получатель команд (Receiver)
# =====================================================================


class SimulationReceiver:
    """
    Получатель команд (Receiver) для паттерна «Команда».

    Инкапсулирует реальные операции:
      - расчёт модели;
      - сохранение и загрузка CSV;
      - очистка;
      - доступ к текущему результату и коллекции.
    """

    def __init__(self) -> None:
        self.collection = SimulationResultCollection()
        self._current: Optional[SimulationResult] = None

    def calculate(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        pop_model = PopulationModel(N0=N0, r=r, K=K, dt=dt, model=model)
        values = pop_model.calculate(steps)
        times = pop_model.time_axis(steps)
        result = SimulationResult(
            times=times,
            values=values,
            model=model,
            steps=steps,
            metadata={"source": "calculate"},
        )
        self.collection.add(result)
        self._current = result
        return result

    def save_csv(self, path: str, result: SimulationResult) -> None:
        FileManager.save_csv(path, result.times, result.values)

    def load_csv(self, path: str) -> SimulationResult:
        times, values = FileManager.load_csv(path)
        result = SimulationResult(
            times=times,
            values=values,
            model="loaded",
            steps=max(0, len(times) - 1),
            metadata={"source": "load_csv", "path": path},
        )
        self.collection.add(result)
        self._current = result
        return result

    def clear(self) -> None:
        self._current = None
        self.collection.clear()

    def get_current(self) -> Optional[SimulationResult]:
        return self._current

    def set_current(self, result: Optional[SimulationResult]) -> None:
        self._current = result

    def snapshot(self) -> Tuple[Optional[SimulationResult], List[SimulationResult]]:
        return self._current, self.collection.items()

    def restore(
        self,
        snapshot: Tuple[Optional[SimulationResult], List[SimulationResult]],
    ) -> None:
        current, items = snapshot
        self._current = current
        self.collection.set_items(items)


# =====================================================================
# 1. ПАТТЕРН «КОМАНДА» (Command)
# =====================================================================


class Command(ABC):
    """
    Команда (Command) — базовый класс для всех операций.

    Каждая команда инкапсулирует запрос, знает получателя
    (`SimulationReceiver`) и умеет выполниться и отмениться.
    """

    undoable: bool = True

    def __init__(self, receiver: SimulationReceiver) -> None:
        self.receiver = receiver
        self._snapshot: Optional[
            Tuple[Optional[SimulationResult], List[SimulationResult]]
        ] = None

    def _save_state(self) -> None:
        self._snapshot = self.receiver.snapshot()

    def _restore_state(self) -> None:
        if self._snapshot is not None:
            self.receiver.restore(self._snapshot)

    @abstractmethod
    def execute(self):
        raise NotImplementedError

    @abstractmethod
    def undo(self) -> None:
        raise NotImplementedError


class CalculateCommand(Command):
    """Команда расчёта модели."""

    def __init__(
        self,
        receiver: SimulationReceiver,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ) -> None:
        super().__init__(receiver)
        self.N0 = N0
        self.r = r
        self.K = K
        self.dt = dt
        self.steps = steps
        self.model = model

    def execute(self) -> SimulationResult:
        self._save_state()
        return self.receiver.calculate(
            N0=self.N0,
            r=self.r,
            K=self.K,
            dt=self.dt,
            steps=self.steps,
            model=self.model,
        )

    def undo(self) -> None:
        self._restore_state()


class SaveCsvCommand(Command):
    """Команда сохранения текущего результата в CSV."""

    undoable = False

    def __init__(self, receiver: SimulationReceiver, path: str) -> None:
        super().__init__(receiver)
        self.path = path

    def execute(self) -> None:
        current = self.receiver.get_current()
        if current is None:
            raise ValidationError("Нет данных для сохранения")
        self.receiver.save_csv(self.path, current)

    def undo(self) -> None:
        pass


class LoadCsvCommand(Command):
    """Команда загрузки результата из CSV."""

    def __init__(self, receiver: SimulationReceiver, path: str) -> None:
        super().__init__(receiver)
        self.path = path

    def execute(self) -> SimulationResult:
        self._save_state()
        return self.receiver.load_csv(self.path)

    def undo(self) -> None:
        self._restore_state()


class ClearCommand(Command):
    """Команда очистки текущего результата и коллекции."""

    def execute(self) -> None:
        self._save_state()
        self.receiver.clear()

    def undo(self) -> None:
        self._restore_state()


class StatisticsCommand(Command):
    """
    Команда получения статистики через Итератор.

    Обходит точки текущего результата с помощью PointsIterator
    и вычисляет min / max / avg / final.
    """

    undoable = False

    def execute(self) -> Dict[str, object]:
        current = self.receiver.get_current()
        if current is None:
            raise ValidationError("Нет данных для статистики")

        iterator = self.receiver.collection.create_point_iterator(current)
        values = [point.N for point in iterator]
        if not values:
            raise ValidationError("Результат не содержит точек")

        return {
            "points": len(values),
            "min": min(values),
            "max": max(values),
            "avg": sum(values) / len(values),
            "final": values[-1],
            "model": current.model,
        }

    def undo(self) -> None:
        pass


class CommandInvoker:
    """
    Инициатор команд (Invoker).

    Выполняет команды, хранит историю и поддерживает undo / redo.
    """

    def __init__(self, receiver: SimulationReceiver) -> None:
        self.receiver = receiver
        self._undo_stack: List[Command] = []
        self._redo_stack: List[Command] = []

    def execute(self, command: Command):
        result = command.execute()
        if getattr(command, "undoable", True):
            self._undo_stack.append(command)
            self._redo_stack.clear()
        return result

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        command = self._undo_stack.pop()
        command.undo()
        self._redo_stack.append(command)
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        command = self._redo_stack.pop()
        command.execute()
        self._undo_stack.append(command)
        return True