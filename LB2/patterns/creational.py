from __future__ import annotations

import copy
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List

from population_model import PopulationModel


# =====================================================================
# 1. ПАТТЕРН «АБСТРАКТНАЯ ФАБРИКА» (Abstract Factory)
# =====================================================================


class AbstractPopulationModel(PopulationModel, ABC):
    """
    Абстрактный продукт №1 — модель популяции.
    Наследует базовую логику PopulationModel из population_app,
    но фиксирует тип модели в конкретных подклассах.
    """

    @abstractmethod
    def model_description(self) -> str:
        raise NotImplementedError


class LogisticPopulationModel(AbstractPopulationModel):
    """Конкретный продукт №1: логистическая модель."""

    def __init__(self, N0: float, r: float, K: float, dt: float):
        super().__init__(N0=N0, r=r, K=K, dt=dt, model="logistic")

    def model_description(self) -> str:
        return "Логистическая модель (ограничение ёмкостью K)"


class ExponentialPopulationModel(AbstractPopulationModel):
    """Конкретный продукт №1: экспоненциальная модель."""

    def __init__(self, N0: float, r: float, K: float, dt: float):
        super().__init__(N0=N0, r=r, K=K, dt=dt, model="exponential")

    def model_description(self) -> str:
        return "Экспоненциальная модель (неограниченный рост)"


class AbstractPlotBuilder(ABC):
    """Абстрактный продукт №2 — построитель графика."""

    @abstractmethod
    def build(self, ax, times: List[float], values: List[float]) -> None:
        raise NotImplementedError


class LogisticPlotBuilder(AbstractPlotBuilder):
    """Конкретный продукт №2: оформление графика логистической модели."""

    def build(self, ax, times: List[float], values: List[float]) -> None:
        ax.clear()
        ax.plot(times, values, marker="o", markersize=3, linestyle="-",
                color="#1f77b4")
        ax.set_xlabel("Время t")
        ax.set_ylabel("Численность N")
        ax.set_title("Логистическая динамика популяции")
        ax.grid(True)


class ExponentialPlotBuilder(AbstractPlotBuilder):
    """Конкретный продукт №2: оформление графика экспоненциальной модели."""

    def build(self, ax, times: List[float], values: List[float]) -> None:
        ax.clear()
        ax.plot(times, values, marker="s", markersize=3, linestyle="--",
                color="#d62728")
        ax.set_xlabel("Время t")
        ax.set_ylabel("Численность N")
        ax.set_title("Экспоненциальная динамика популяции")
        ax.grid(True)


class PopulationFactory(ABC):
    """
    Абстрактная фабрика — создаёт семейство связанных продуктов
    (модель + построитель графика) для конкретного типа динамики.
    """

    @abstractmethod
    def create_model(
        self, N0: float, r: float, K: float, dt: float
    ) -> AbstractPopulationModel:
        raise NotImplementedError

    @abstractmethod
    def create_plot_builder(self) -> AbstractPlotBuilder:
        raise NotImplementedError


class LogisticFactory(PopulationFactory):
    """Конкретная фабрика логистического семейства."""

    def create_model(
        self, N0: float, r: float, K: float, dt: float
    ) -> AbstractPopulationModel:
        return LogisticPopulationModel(N0, r, K, dt)

    def create_plot_builder(self) -> AbstractPlotBuilder:
        return LogisticPlotBuilder()


class ExponentialFactory(PopulationFactory):
    """Конкретная фабрика экспоненциального семейства."""

    def create_model(
        self, N0: float, r: float, K: float, dt: float
    ) -> AbstractPopulationModel:
        return ExponentialPopulationModel(N0, r, K, dt)

    def create_plot_builder(self) -> AbstractPlotBuilder:
        return ExponentialPlotBuilder()


def get_factory(model_type: str) -> PopulationFactory:
    """Вспомогательная функция выбора конкретной фабрики по типу модели."""
    if model_type == "logistic":
        return LogisticFactory()
    if model_type == "exponential":
        return ExponentialFactory()
    raise ValueError(f"Неизвестный тип модели: {model_type}")


# =====================================================================
# 2. ПАТТЕРН «ПРОТОТИП» (Prototype)
# =====================================================================


@dataclass
class SimulationPreset:
    """
    Прототип — сохранённый профиль параметров моделирования.
    Поддерживает глубокое клонирование и клонирование с переопределением
    отдельных полей.
    """

    name: str = "Пользовательский профиль"
    N0: float = 10.0
    r: float = 0.3
    K: float = 1000.0
    dt: float = 1.0
    steps: int = 50
    model: str = "logistic"

    def clone(self) -> "SimulationPreset":
        """Глубокое копирование прототипа."""
        return copy.deepcopy(self)

    def clone_with(self, **overrides: Any) -> "SimulationPreset":
        """Клонирование с изменением отдельных параметров."""
        cloned = self.clone()
        for key, value in overrides.items():
            if hasattr(cloned, key):
                setattr(cloned, key, value)
        return cloned

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "N0": self.N0,
            "r": self.r,
            "K": self.K,
            "dt": self.dt,
            "steps": self.steps,
            "model": self.model,
        }


class PresetRegistry:
    """
    Реестр прототипов: хранит эталонные пресеты и по запросу
    возвращает их клоны.
    """

    def __init__(self) -> None:
        self._prototypes: Dict[str, SimulationPreset] = {
            "logistic_default": SimulationPreset(
                name="Логистический рост (по умолчанию)",
                N0=10.0, r=0.3, K=1000.0, dt=1.0, steps=50, model="logistic",
            ),
            "exponential_fast": SimulationPreset(
                name="Быстрый экспоненциальный рост",
                N0=5.0, r=0.5, K=1000.0, dt=0.5, steps=30, model="exponential",
            ),
            "decline_population": SimulationPreset(
                name="Спад численности (r < 0)",
                N0=500.0, r=-0.2, K=1000.0, dt=1.0, steps=40, model="logistic",
            ),
        }

    def register(self, key: str, prototype: SimulationPreset) -> None:
        self._prototypes[key] = prototype

    def get_clone(self, key: str) -> SimulationPreset:
        if key not in self._prototypes:
            raise KeyError(f"Прототип не найден: {key}")
        return self._prototypes[key].clone()

    def keys(self) -> List[str]:
        return list(self._prototypes.keys())

    def names(self) -> Dict[str, str]:
        return {k: p.name for k, p in self._prototypes.items()}