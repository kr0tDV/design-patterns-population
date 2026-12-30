from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from population_model import PopulationModel, ValidationError


# =====================================================================
# Контекст запроса, передаваемый по цепочке обязанностей
# =====================================================================


@dataclass
class SimulationContext:
    """
    Контекст запроса моделирования.

    Передаётся по цепочке от звена к звену. Звенья валидации читают и
    (при автокоррекции) изменяют входные параметры; звено расчёта
    заполняет `times` и `values`; звенья диагностики добавляют
    предупреждения и метаданные в `diagnostics`.
    """

    # Входные параметры
    N0: float
    r: float
    K: float
    dt: float
    steps: int
    model: str = "logistic"

    # Флаги поведения цепочки
    auto_correct: bool = False
    max_steps: int = 1000

    # Результаты
    times: List[float] = field(default_factory=list)
    values: List[float] = field(default_factory=list)

    # Диагностика и журнал прохождения цепочки
    warnings: List[str] = field(default_factory=list)
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    trace: List[str] = field(default_factory=list)

    @property
    def is_calculated(self) -> bool:
        return bool(self.values)

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)

    def add_trace(self, message: str) -> None:
        self.trace.append(message)


# =====================================================================
# Базовый обработчик (Handler)
# =====================================================================


class SimulationHandler(ABC):
    """
    Базовый класс звена цепочки обязанностей (Handler).

    Каждое звено знает ссылку на следующее звено (`_next`) и при
    успешной обработке передаёт контекст дальше. Звено может:
      - обработать запрос и передать дальше (`call_next`);
      - прервать цепочку, выбросив ValidationError (или не вызвав
        `call_next`).
    """

    def __init__(self) -> None:
        self._next: Optional["SimulationHandler"] = None

    def set_next(self, handler: "SimulationHandler") -> "SimulationHandler":
        self._next = handler
        return handler

    def handle(self, context: SimulationContext) -> SimulationContext:
        self.process(context)
        if self._next is not None:
            return self._next.handle(context)
        return context

    @abstractmethod
    def process(self, context: SimulationContext) -> None:
        raise NotImplementedError

    @property
    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError


# =====================================================================
# Звенья валидации и нормализации входных параметров
# =====================================================================


class N0ValidationHandler(SimulationHandler):
    """Проверяет начальную численность N0 >= 0."""

    @property
    def name(self) -> str:
        return "N0ValidationHandler"

    def process(self, context: SimulationContext) -> None:
        context.add_trace(f"{self.name}: проверка N0={context.N0}")
        if context.N0 < 0:
            if context.auto_correct:
                context.add_warning(
                    f"N0={context.N0} < 0: исправлено на 0 (автокоррекция)"
                )
                context.N0 = 0.0
                context.diagnostics["N0_corrected"] = True
            else:
                raise ValidationError(
                    "Начальная численность N0 не может быть отрицательной"
                )


class CarryingCapacityHandler(SimulationHandler):
    """Проверяет ёмкость среды K > 0."""

    @property
    def name(self) -> str:
        return "CarryingCapacityHandler"

    def process(self, context: SimulationContext) -> None:
        context.add_trace(f"{self.name}: проверка K={context.K}")
        if context.K <= 0:
            if context.auto_correct:
                context.add_warning(
                    f"K={context.K} <= 0: исправлено на 1.0 (автокоррекция)"
                )
                context.K = 1.0
                context.diagnostics["K_corrected"] = True
            else:
                raise ValidationError(
                    "Ёмкость среды K должна быть больше нуля"
                )


class TimeStepHandler(SimulationHandler):
    """Проверяет шаг моделирования dt > 0."""

    @property
    def name(self) -> str:
        return "TimeStepHandler"

    def process(self, context: SimulationContext) -> None:
        context.add_trace(f"{self.name}: проверка dt={context.dt}")
        if context.dt <= 0:
            if context.auto_correct:
                context.add_warning(
                    f"dt={context.dt} <= 0: исправлено на 0.01 (автокоррекция)"
                )
                context.dt = 0.01
                context.diagnostics["dt_corrected"] = True
            else:
                raise ValidationError(
                    "Шаг моделирования dt должен быть больше нуля"
                )


class StepsRangeHandler(SimulationHandler):
    """Проверяет количество шагов: 1 <= steps <= max_steps."""

    @property
    def name(self) -> str:
        return "StepsRangeHandler"

    def process(self, context: SimulationContext) -> None:
        context.add_trace(
            f"{self.name}: проверка steps={context.steps} (max={context.max_steps})"
        )
        if context.steps < 1:
            if context.auto_correct:
                context.add_warning(
                    f"steps={context.steps} < 1: исправлено на 1"
                )
                context.steps = 1
            else:
                raise ValidationError("Количество шагов должно быть >= 1")
        if context.steps > context.max_steps:
            if context.auto_correct:
                context.add_warning(
                    f"steps={context.steps} > {context.max_steps}: "
                    f"ограничено значением {context.max_steps}"
                )
                context.steps = context.max_steps
            else:
                raise ValidationError(
                    f"Количество шагов превышает допустимый предел "
                    f"({context.max_steps})"
                )


class ModelTypeHandler(SimulationHandler):
    """Проверяет допустимость типа модели."""

    ALLOWED = ("logistic", "exponential")

    @property
    def name(self) -> str:
        return "ModelTypeHandler"

    def process(self, context: SimulationContext) -> None:
        context.add_trace(
            f"{self.name}: проверка model='{context.model}'"
        )
        if context.model not in self.ALLOWED:
            if context.auto_correct:
                context.add_warning(
                    f"Неизвестная модель '{context.model}': "
                    f"исправлено на 'logistic'"
                )
                context.model = "logistic"
            else:
                raise ValidationError(
                    f"Неизвестная модель: {context.model}. "
                    f"Допустимые: {', '.join(self.ALLOWED)}"
                )


# =====================================================================
# Звено расчёта
# =====================================================================


class SimulationCalculationHandler(SimulationHandler):
    """
    Выполняет расчёт модели популяции, используя нормализованные
    предыдущими звеньями параметры.
    """

    @property
    def name(self) -> str:
        return "SimulationCalculationHandler"

    def process(self, context: SimulationContext) -> None:
        context.add_trace(
            f"{self.name}: расчёт (N0={context.N0}, r={context.r}, "
            f"K={context.K}, dt={context.dt}, steps={context.steps}, "
            f"model={context.model})"
        )
        pop_model = PopulationModel(
            N0=context.N0,
            r=context.r,
            K=context.K,
            dt=context.dt,
            model=context.model,
        )
        context.values = pop_model.calculate(context.steps)
        context.times = pop_model.time_axis(context.steps)


# =====================================================================
# Звенья диагностики результата
# =====================================================================


class ExtinctionDiagnosticHandler(SimulationHandler):
    """Диагностирует вымирание популяции (N → 0)."""

    THRESHOLD = 1e-3

    @property
    def name(self) -> str:
        return "ExtinctionDiagnosticHandler"

    def process(self, context: SimulationContext) -> None:
        if not context.is_calculated:
            return
        final_n = context.values[-1]
        min_n = min(context.values)
        context.add_trace(
            f"{self.name}: final={final_n:.6g}, min={min_n:.6g}"
        )
        if final_n <= self.THRESHOLD or min_n <= 0.0:
            context.diagnostics["extinction"] = True
            context.add_warning(
                "Популяция вымирает: численность достигла нуля или близка к нему"
            )


class OvershootDiagnosticHandler(SimulationHandler):
    """Диагностирует перелёт численности выше ёмкости среды K."""

    TOLERANCE = 1.05  # превышение более чем на 5%

    @property
    def name(self) -> str:
        return "OvershootDiagnosticHandler"

    def process(self, context: SimulationContext) -> None:
        if not context.is_calculated:
            return
        if context.model != "logistic":
            context.add_trace(
                f"{self.name}: пропуск (модель не логистическая)"
            )
            return

        max_n = max(context.values)
        context.add_trace(
            f"{self.name}: max={max_n:.6g}, K={context.K:.6g}"
        )
        if max_n > context.K * self.TOLERANCE:
            context.diagnostics["overshoot"] = True
            context.diagnostics["overshoot_max"] = max_n
            context.add_warning(
                f"Перелёт ёмкости среды K: max N={max_n:.2f} > K={context.K:.2f}"
            )


class ExplosiveGrowthHandler(SimulationHandler):
    """Диагностирует взрывной рост и переполнение чисел."""

    LIMIT = 1e6

    @property
    def name(self) -> str:
        return "ExplosiveGrowthHandler"

    def process(self, context: SimulationContext) -> None:
        if not context.is_calculated:
            return
        non_finite = [
            i for i, v in enumerate(context.values)
            if not math.isfinite(v)
        ]
        max_n = max(
            (v for v in context.values if math.isfinite(v)),
            default=0.0,
        )
        context.add_trace(
            f"{self.name}: max_finite={max_n:.6g}, non_finite={len(non_finite)}"
        )
        if non_finite:
            context.diagnostics["non_finite"] = True
            context.add_warning(
                f"Обнаружены нечисловые/бесконечные значения в точках "
                f"{non_finite[:5]}"
            )
        if max_n > self.LIMIT:
            context.diagnostics["explosive_growth"] = True
            context.add_warning(
                f"Взрывной рост: max N={max_n:.2e} > {self.LIMIT:.0e}"
            )


class DeclineTrendHandler(SimulationHandler):
    """Фиксирует тренд спада численности."""

    @property
    def name(self) -> str:
        return "DeclineTrendHandler"

    def process(self, context: SimulationContext) -> None:
        if not context.is_calculated:
            return
        initial = context.values[0]
        final = context.values[-1]
        context.add_trace(
            f"{self.name}: initial={initial:.6g}, final={final:.6g}, r={context.r}"
        )
        if context.r < 0 or final < initial:
            context.diagnostics["declining"] = True
            context.add_warning(
                "Тренд спада численности (r<0 или конечное N меньше начального)"
            )


# =====================================================================
# Сборщик цепочки (Builder)
# =====================================================================


class SimulationChainBuilder:
    """
    Сборщик цепочки обязанностей.

    Позволяет собрать стандартную цепочку и при необходимости добавить
    собственные звенья в конец или изменить порядок.
    """

    @staticmethod
    def build_default(max_steps: int = 1000) -> SimulationHandler:
        """
        Собирает стандартную цепочку:
          валидация -> расчёт -> диагностика.
        """
        n0 = N0ValidationHandler()
        k = CarryingCapacityHandler()
        dt = TimeStepHandler()
        steps = StepsRangeHandler()
        model = ModelTypeHandler()
        calc = SimulationCalculationHandler()
        extinction = ExtinctionDiagnosticHandler()
        overshoot = OvershootDiagnosticHandler()
        explosive = ExplosiveGrowthHandler()
        decline = DeclineTrendHandler()

        n0.set_next(k).set_next(dt).set_next(steps).set_next(model) \
          .set_next(calc).set_next(extinction).set_next(overshoot) \
          .set_next(explosive).set_next(decline)
        return n0

    @staticmethod
    def build_validation_only() -> SimulationHandler:
        """Цепочка только из звеньев валидации (без расчёта)."""
        n0 = N0ValidationHandler()
        k = CarryingCapacityHandler()
        dt = TimeStepHandler()
        steps = StepsRangeHandler()
        model = ModelTypeHandler()
        n0.set_next(k).set_next(dt).set_next(steps).set_next(model)
        return n0