from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from population_model import PopulationModel, ValidationError


# =====================================================================
# Общий результат расчёта
# =====================================================================


@dataclass
class SimulationResult:
    """Результат моделирования: временная ось, значения и метаданные."""

    times: List[float]
    values: List[float]
    title: str = "Динамика популяции"
    metadata: Dict[str, object] = field(default_factory=dict)

    def summary(self) -> str:
        if not self.values:
            return "Нет данных"
        return (
            f"Точек: {len(self.values)} | "
            f"min={min(self.values):.2f}, "
            f"max={max(self.values):.2f}, "
            f"final={self.values[-1]:.2f}"
        )


# =====================================================================
# 1. ПАТТЕРН «КОМПОНОВЩИК» (Composite)
# =====================================================================


class SimulationComponent(ABC):
    """
    Общий интерфейс компонента (Component) для паттерна «Компоновщик».

    И лист (один этап), и компоновщик (сценарий из этапов) реализуют
    этот интерфейс, поэтому клиент работает с ними единообразно.
    """

    @abstractmethod
    def run(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        raise NotImplementedError

    @abstractmethod
    def describe(self) -> str:
        raise NotImplementedError


class LeafStage(SimulationComponent):
    """
    Лист (Leaf): один этап моделирования с фиксированными параметрами
    или параметрами, передаваемыми извне.

    Если задан `use_external_params=True`, этап использует переданные
    из GUI параметры (N0, r, K, dt, steps, model). Если `False` —
    использует собственные сохранённые параметры (нужно для второй
    стадии компоновщика).
    """

    def __init__(
        self,
        name: str,
        N0: Optional[float] = None,
        r: Optional[float] = None,
        K: Optional[float] = None,
        dt: Optional[float] = None,
        steps: Optional[int] = None,
        model: Optional[str] = None,
        use_external_params: bool = True,
        k_factor: float = 1.0,
        r_factor: float = 1.0,
    ):
        self.name = name
        self._N0 = N0
        self._r = r
        self._K = K
        self._dt = dt
        self._steps = steps
        self._model = model
        self.use_external_params = use_external_params
        self.k_factor = k_factor
        self.r_factor = r_factor

    def _resolve_params(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ):
        if self.use_external_params:
            return N0, r, K, dt, steps, model
        return (
            self._N0 if self._N0 is not None else N0,
            self._r if self._r is not None else r,
            self._K if self._K is not None else K,
            self._dt if self._dt is not None else dt,
            self._steps if self._steps is not None else steps,
            self._model if self._model is not None else model,
        )

    def run(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        n0, r_, k_, dt_, steps_, model_ = self._resolve_params(
            N0, r, K, dt, steps, model
        )

        # Применяем коэффициенты (для второй стадии сценария)
        k_adj = k_ * self.k_factor
        r_adj = r_ * self.r_factor

        pop_model = PopulationModel(
            N0=n0, r=r_adj, K=k_adj, dt=dt_, model=model_
        )
        values = pop_model.calculate(steps_)
        times = pop_model.time_axis(steps_)

        return SimulationResult(
            times=times,
            values=values,
            title=self.name,
            metadata={
                "stage": self.name,
                "r": r_adj,
                "K": k_adj,
                "steps": steps_,
                "model": model_,
            },
        )

    def describe(self) -> str:
        return f"Этап «{self.name}»"


class CompositeScenario(SimulationComponent):
    """
    Компоновщик (Composite): сценарий из нескольких последовательных
    этапов. Последняя численность предыдущего этапа становится
    начальной численностью следующего; временные оси склеиваются
    с накоплением времени.

    Дочерние элементы могут быть как листьями (`LeafStage`), так и
    другими компоновщиками — структура древовидная.
    """

    def __init__(self, name: str = "Составной сценарий"):
        self.name = name
        self._children: List[SimulationComponent] = []
        self._child_steps_override: List[Optional[int]] = []

    def add(
        self,
        component: SimulationComponent,
        steps_override: Optional[int] = None,
    ) -> "CompositeScenario":
        self._children.append(component)
        self._child_steps_override.append(steps_override)
        return self

    def remove(self, component: SimulationComponent) -> None:
        idx = self._children.index(component)
        self._children.pop(idx)
        self._child_steps_override.pop(idx)

    def run(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        if not self._children:
            raise ValidationError("Составной сценарий пуст")

        merged_times: List[float] = []
        merged_values: List[float] = []
        stages_info: List[str] = []

        current_n0 = N0
        current_time_offset = 0.0

        for idx, child in enumerate(self._children):
            override_steps = self._child_steps_override[idx]
            child_steps = override_steps if override_steps is not None else steps

            res = child.run(
                N0=current_n0,
                r=r,
                K=K,
                dt=dt,
                steps=child_steps,
                model=model,
            )

            if idx == 0:
                merged_times.extend(res.times)
                merged_values.extend(res.values)
            else:
                # Пропускаем первую точку, чтобы не дублировать стык
                merged_times.extend(
                    t + current_time_offset for t in res.times[1:]
                )
                merged_values.extend(res.values[1:])

            current_time_offset = merged_times[-1]
            current_n0 = res.values[-1]
            stages_info.append(child.describe())

        return SimulationResult(
            times=merged_times,
            values=merged_values,
            title=f"{self.name}: " + " → ".join(stages_info),
            metadata={"stages": stages_info, "children_count": len(self._children)},
        )

    def describe(self) -> str:
        return f"Сценарий «{self.name}» ({len(self._children)} этапов)"


# =====================================================================
# 2. ПАТТЕРН «ДЕКОРАТОР» (Decorator)
# =====================================================================


class SimulationDecorator(SimulationComponent):
    """
    Базовый декоратор (Decorator).

    Реализует тот же интерфейс `SimulationComponent`, что и декорируемый
    компонент, и хранит ссылку на него. Конкретные декораторы
    переопределяют `run`, вызывая `super().run(...)` и модифицируя
    результат.
    """

    def __init__(self, wrapped: SimulationComponent):
        self._wrapped = wrapped

    def run(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        return self._wrapped.run(N0, r, K, dt, steps, model)

    def describe(self) -> str:
        return self._wrapped.describe()


class SeasonalFluctuationDecorator(SimulationDecorator):
    """
    Конкретный декоратор: добавляет сезонные колебания численности.

    Формула: N'(t) = N(t) * (1 + amplitude * sin(2π * t / period)).
    Период по умолчанию 10 единиц времени.
    """

    def __init__(
        self,
        wrapped: SimulationComponent,
        amplitude: float = 0.1,
        period: float = 10.0,
    ):
        super().__init__(wrapped)
        self.amplitude = amplitude
        self.period = period

    def run(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        result = super().run(N0, r, K, dt, steps, model)
        adjusted: List[float] = []
        for t, n in zip(result.times, result.values):
            factor = 1.0 + self.amplitude * math.sin(
                2.0 * math.pi * t / self.period
            )
            adjusted.append(n * factor)
        result.values = adjusted
        result.title = f"{result.title} + сезонные колебания"
        result.metadata["seasonal_amplitude"] = self.amplitude
        result.metadata["seasonal_period"] = self.period
        return result

    def describe(self) -> str:
        return f"{super().describe()} + Сезонные колебания"


class NonNegativeDecorator(SimulationDecorator):
    """
    Конкретный декоратор: ограничивает численность снизу нулём.
    Полезен при экспоненциальной модели с отрицательным r или
    при сильных сезонных колебаниях.
    """

    def run(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        result = super().run(N0, r, K, dt, steps, model)
        result.values = [max(0.0, v) for v in result.values]
        result.title = f"{result.title} + N≥0"
        result.metadata["non_negative"] = True
        return result

    def describe(self) -> str:
        return f"{super().describe()} + Ограничение N≥0"


class StatisticsDecorator(SimulationDecorator):
    """
    Конкретный декоратор: добавляет в результат сводную статистику
    (min, max, среднее, конечное значение).
    """

    def run(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        result = super().run(N0, r, K, dt, steps, model)
        if result.values:
            result.metadata["statistics"] = {
                "min": min(result.values),
                "max": max(result.values),
                "avg": sum(result.values) / len(result.values),
                "final": result.values[-1],
            }
            result.title = f"{result.title} + статистика"
        return result

    def describe(self) -> str:
        return f"{super().describe()} + Статистика"


# =====================================================================
# Вспомогательная функция сборки сценария по флагу
# =====================================================================


def build_two_stage_scenario(base_model: str) -> CompositeScenario:
    """
    Собирает двухэтапный сценарий для демонстрации Компоновщика:
      1. Первый этап: модель с параметрами пользователя (половина шагов).
      2. Второй этап: продолжение с сокращением ёмкости среды K в 0.6 раза
         и замедлением роста r в 0.8 раза (имитация ухудшения условий).
    """
    scenario = CompositeScenario("Двухфазный сценарий")
    stage1 = LeafStage(
        name="Фаза 1: начальные условия",
        use_external_params=True,
    )
    stage2 = LeafStage(
        name="Фаза 2: ухудшение среды (K×0.6, r×0.8)",
        use_external_params=False,
        dt=None,
        model=base_model,
        k_factor=0.6,
        r_factor=0.8,
    )
    return scenario