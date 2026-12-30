from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Tuple

from file_manager import FileManager
from population_model import ValidationError


# =====================================================================
# 1. ПАТТЕРН «АДАПТЕР» (Adapter)
# =====================================================================


@dataclass
class SimulationResult:
    """Объект-результат расчёта: время и численность популяции."""

    times: List[float]
    values: List[float]


class DataStoragePort(ABC):
    """
    Целевой интерфейс (Target) для сохранения/загрузки результатов
    моделирования в объектном стиле.
    """

    @abstractmethod
    def save(self, path: str, result: SimulationResult) -> None:
        raise NotImplementedError

    @abstractmethod
    def load(self, path: str) -> SimulationResult:
        raise NotImplementedError


class FileManagerAdapter(DataStoragePort):
    """
    Адаптер (Adapter).

    Адаптирует статический класс FileManager из population_app
    (методы save_csv(path, times, values) и load_csv(path) -> (times, values))
    к интерфейсу DataStoragePort, который работает с объектом SimulationResult.

    Клиентский код (GUI) больше не знает о статических вызовах и
    кортежах — он работает через единый объектный порт.
    """

    def save(self, path: str, result: SimulationResult) -> None:
        # Преобразование вызова: объект -> аргументы адаптируемого класса
        FileManager.save_csv(path, result.times, result.values)

    def load(self, path: str) -> SimulationResult:
        # Преобразование результата: кортеж -> объект SimulationResult
        times, values = FileManager.load_csv(path)
        return SimulationResult(times=times, values=values)


# =====================================================================
# 2. ПАТТЕРН «МОСТ» (Bridge)
# =====================================================================


class IntegrationImplementor(ABC):
    """
    Интерфейс реализации (Implementor) в паттерне «Мост».

    Отвечает за выполнение одного шага численного интегрирования
    дифференциального уравнения динамики популяции.
    """

    @abstractmethod
    def step(self, N: float, r: float, K: float, dt: float, model: str) -> float:
        raise NotImplementedError

    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError


class EulerImplementor(IntegrationImplementor):
    """Конкретная реализация: явный метод Эйлера (как в базовой модели)."""

    def step(self, N: float, r: float, K: float, dt: float, model: str) -> float:
        if model == "exponential":
            return N * (1.0 + r * dt)
        if model == "logistic":
            return N + r * N * (1.0 - N / K) * dt
        raise ValidationError(f"Неизвестная модель: {model}")

    def name(self) -> str:
        return "Метод Эйлера (1-й порядок)"


class HeunImplementor(IntegrationImplementor):
    """
    Конкретная реализация: метод Хойна (улучшенный метод Эйлера, 2-й порядок).
    Даёт более точное приближение при том же шаге dt.
    """

    @staticmethod
    def _f(N: float, r: float, K: float, model: str) -> float:
        if model == "exponential":
            return r * N
        if model == "logistic":
            return r * N * (1.0 - N / K)
        raise ValidationError(f"Неизвестная модель: {model}")

    def step(self, N: float, r: float, K: float, dt: float, model: str) -> float:
        k1 = self._f(N, r, K, model)
        predictor = N + dt * k1
        k2 = self._f(predictor, r, K, model)
        return N + 0.5 * dt * (k1 + k2)

    def name(self) -> str:
        return "Метод Хойна (2-й порядок)"


class SimulationBridge:
    """
    Абстракция (Abstraction) в паттерне «Мост».

    Содержит ссылку на реализацию IntegrationImplementor и выполняет
    полный цикл расчёта, не завися от конкретного численного метода.

    Абстракция и реализация могут изменяться независимо:
      - можно добавить новый метод интегрирования (Рунге-Кутта),
        не меняя SimulationBridge;
      - можно добавить новую абстракцию (например, с ограничением N >= 0),
        не меняя реализации шага.
    """

    def __init__(self, implementor: IntegrationImplementor):
        self._implementor = implementor

    @property
    def method_name(self) -> str:
        return self._implementor.name()

    def validate_params(self, N0: float, r: float, K: float, dt: float, steps: int) -> None:
        if N0 < 0:
            raise ValidationError("Начальная численность N0 не может быть отрицательной")
        if K <= 0:
            raise ValidationError("Ёмкость среды K должна быть больше нуля")
        if dt <= 0:
            raise ValidationError("Шаг моделирования dt должен быть больше нуля")
        if steps < 1:
            raise ValidationError("Количество шагов должно быть >= 1")

    def calculate(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        if model not in ("logistic", "exponential"):
            raise ValidationError(f"Неизвестная модель: {model}")

        self.validate_params(N0, r, K, dt, steps)

        values: List[float] = [N0]
        for _ in range(steps):
            next_n = self._implementor.step(values[-1], r, K, dt, model)
            values.append(next_n)

        times = [i * dt for i in range(steps + 1)]
        return SimulationResult(times=times, values=values)


class ClampedSimulationBridge(SimulationBridge):
    """
    Уточнённая абстракция (Refined Abstraction): дополнительно
    ограничивает численность снизу нулём (N >= 0).
    Демонстрирует независимое расширение иерархии абстракций.
    """

    def calculate(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        result = super().calculate(N0, r, K, dt, steps, model)
        result.values = [max(0.0, v) for v in result.values]
        return result


def get_implementor(method: str) -> IntegrationImplementor:
    if method == "euler":
        return EulerImplementor()
    if method == "heun":
        return HeunImplementor()
    raise ValidationError(f"Неизвестный метод интегрирования: {method}")