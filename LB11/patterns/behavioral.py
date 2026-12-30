from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from population_model import ValidationError


# =====================================================================
# Результат расчёта
# =====================================================================


@dataclass
class SimulationResult:
    """Результат моделирования популяции."""

    times: List[float]
    values: List[float]
    title: str = "Динамика популяции"
    metadata: Dict[str, Any] = field(default_factory=dict)


# =====================================================================
# 1. ПАТТЕРН «СТРАТЕГИЯ» (Strategy)
# =====================================================================


class GrowthStrategy(ABC):
    """
    Стратегия (Strategy) — алгоритм вычисления одного шага динамики
    численности популяции.

    Клиент (StrategyContext / Template) не знает конкретную формулу,
    а вызывает `step(...)`.
    """

    @abstractmethod
    def step(self, N: float, r: float, K: float, dt: float) -> float:
        raise NotImplementedError

    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def key(self) -> str:
        raise NotImplementedError


class LogisticEulerStrategy(GrowthStrategy):
    """Логистическая модель, явный метод Эйлера."""

    def step(self, N: float, r: float, K: float, dt: float) -> float:
        return N + r * N * (1.0 - N / K) * dt

    def name(self) -> str:
        return "Логистическая (Эйлер)"

    @property
    def key(self) -> str:
        return "logistic"


class ExponentialEulerStrategy(GrowthStrategy):
    """Экспоненциальная модель, явный метод Эйлера."""

    def step(self, N: float, r: float, K: float, dt: float) -> float:
        return N * (1.0 + r * dt)

    def name(self) -> str:
        return "Экспоненциальная (Эйлер)"

    @property
    def key(self) -> str:
        return "exponential"


class LogisticHeunStrategy(GrowthStrategy):
    """Логистическая модель, метод Хойна (2-й порядок точности)."""

    @staticmethod
    def _f(N: float, r: float, K: float) -> float:
        return r * N * (1.0 - N / K)

    def step(self, N: float, r: float, K: float, dt: float) -> float:
        k1 = self._f(N, r, K)
        predictor = N + dt * k1
        k2 = self._f(predictor, r, K)
        return N + 0.5 * dt * (k1 + k2)

    def name(self) -> str:
        return "Логистическая (Хойн, 2-й порядок)"

    @property
    def key(self) -> str:
        return "logistic_heun"


def get_growth_strategy(key: str) -> GrowthStrategy:
    """Фабричный помощник для выбора стратегии по строковому ключу."""
    mapping = {
        "logistic": LogisticEulerStrategy,
        "exponential": ExponentialEulerStrategy,
        "logistic_heun": LogisticHeunStrategy,
    }
    if key not in mapping:
        raise ValidationError(f"Неизвестная стратегия роста: {key}")
    return mapping[key]()


class StrategyContext:
    """
    Контекст стратегии (StrategyContext).

    Делегирует вычисление шага выбранной стратегии. Может быть
    использован как самостоятельный расчётчик или внутри шаблонного
    метода.
    """

    def __init__(self, strategy: GrowthStrategy) -> None:
        self._strategy = strategy

    @property
    def strategy(self) -> GrowthStrategy:
        return self._strategy

    def set_strategy(self, strategy: GrowthStrategy) -> None:
        self._strategy = strategy

    def step(self, N: float, r: float, K: float, dt: float) -> float:
        return self._strategy.step(N, r, K, dt)

    def calculate_series(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
    ) -> Tuple[List[float], List[float]]:
        values: List[float] = [N0]
        for _ in range(steps):
            values.append(self.step(values[-1], r, K, dt))
        times = [i * dt for i in range(steps + 1)]
        return times, values


# =====================================================================
# 2. ПАТТЕРН «ШАБЛОННЫЙ МЕТОД» (Template Method)
# =====================================================================


class AbstractSimulationTemplate(ABC):
    """
    Шаблонный метод (Template Method).

    Задаёт общий скелет алгоритма моделирования в методе `run(...)`:
      1. validate(...)         — проверка параметров;
      2. initialize(...)       — инициализация начального состояния;
      3. calculate_series(...) — цикл шагов через Strategy;
      4. post_process(...)     — постобработка результата;
      5. build_result(...)     — сборка SimulationResult.

    Шаги 1, 2, 4 могут переопределяться в подклассах; шаги 3 и 5 —
    конкретные и используют `StrategyContext`.
    """

    @property
    @abstractmethod
    def template_name(self) -> str:
        raise NotImplementedError

    # --- Переопределяемые шаги ---

    def validate(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
    ) -> None:
        if N0 < 0:
            raise ValidationError("Начальная численность N0 не может быть отрицательной")
        if K <= 0:
            raise ValidationError("Ёмкость среды K должна быть больше нуля")
        if dt <= 0:
            raise ValidationError("Шаг моделирования dt должен быть больше нуля")
        if steps < 1:
            raise ValidationError("Количество шагов должно быть >= 1")

    def initialize(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
    ) -> Dict[str, Any]:
        return {"N0": N0, "r": r, "K": K, "dt": dt}

    def post_process(
        self,
        times: List[float],
        values: List[float],
        state: Dict[str, Any],
        strategy: GrowthStrategy,
    ) -> Tuple[List[float], List[float], Dict[str, Any]]:
        return times, values, {}

    def build_result(
        self,
        times: List[float],
        values: List[float],
        extra: Dict[str, Any],
        strategy: GrowthStrategy,
    ) -> SimulationResult:
        metadata = {
            "strategy": strategy.key,
            "strategy_name": strategy.name(),
            "template": self.template_name,
            **extra,
        }
        title = f"Динамика популяции — {strategy.name()} [{self.template_name}]"
        return SimulationResult(
            times=times,
            values=values,
            title=title,
            metadata=metadata,
        )

    # --- Конкретный шаг: цикл расчёта через стратегию ---

    def calculate_series(
        self,
        state: Dict[str, Any],
        strategy: GrowthStrategy,
        steps: int,
    ) -> Tuple[List[float], List[float]]:
        context = StrategyContext(strategy)
        return context.calculate_series(
            N0=state["N0"],
            r=state["r"],
            K=state["K"],
            dt=state["dt"],
            steps=steps,
        )

    # --- Шаблонный метод ---

    def run(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        strategy: GrowthStrategy,
    ) -> SimulationResult:
        # 1. Валидация
        self.validate(N0, r, K, dt, steps)

        # 2. Инициализация
        state = self.initialize(N0, r, K, dt)

        # 3. Расчёт по шагам (делегирование стратегии)
        times, values = self.calculate_series(state, strategy, steps)

        # 4. Постобработка
        times, values, extra = self.post_process(times, values, state, strategy)

        # 5. Сборка результата
        return self.build_result(times, values, extra, strategy)


class StandardTemplate(AbstractSimulationTemplate):
    """Стандартный шаблон: без дополнительной постобработки."""

    @property
    def template_name(self) -> str:
        return "Стандартный"


class ClampedNonNegativeTemplate(AbstractSimulationTemplate):
    """
    Шаблон с ограничением численности снизу нулём.
    Полезен для моделей с отрицательным r или большим dt.
    """

    @property
    def template_name(self) -> str:
        return "N≥0"

    def post_process(
        self,
        times: List[float],
        values: List[float],
        state: Dict[str, Any],
        strategy: GrowthStrategy,
    ) -> Tuple[List[float], List[float], Dict[str, Any]]:
        clamped_count = sum(1 for v in values if v < 0)
        clamped_values = [max(0.0, v) for v in values]
        return times, clamped_values, {"clamped_count": clamped_count}


class DiagnosticTemplate(AbstractSimulationTemplate):
    """
    Шаблон с диагностикой результата:
      - вымирание популяции;
      - перелёт ёмкости среды K;
      - взрывной рост / нечисловые значения.
    """

    EXTINCTION_THRESHOLD = 1e-3
    OVERSHOOT_TOLERANCE = 1.05
    EXPLOSIVE_LIMIT = 1e6

    @property
    def template_name(self) -> str:
        return "Диагностика"

    def post_process(
        self,
        times: List[float],
        values: List[float],
        state: Dict[str, Any],
        strategy: GrowthStrategy,
    ) -> Tuple[List[float], List[float], Dict[str, Any]]:
        warnings: List[str] = []
        diagnostics: Dict[str, Any] = {}

        if not values:
            return times, values, {"warnings": warnings, "diagnostics": diagnostics}

        finite_values = [v for v in values if math.isfinite(v)]
        non_finite = len(values) - len(finite_values)

        final_n = values[-1]
        min_n = min(finite_values) if finite_values else 0.0
        max_n = max(finite_values) if finite_values else 0.0
        K = state["K"]

        if non_finite:
            diagnostics["non_finite"] = non_finite
            warnings.append(f"Обнаружено {non_finite} нечисловых/бесконечных значений")

        if min_n <= self.EXTINCTION_THRESHOLD:
            diagnostics["extinction"] = True
            warnings.append(
                f"Вымирание: минимальная численность {min_n:.3g}"
            )

        if strategy.key in ("logistic", "logistic_heun") and max_n > K * self.OVERSHOOT_TOLERANCE:
            diagnostics["overshoot"] = True
            warnings.append(
                f"Перелёт ёмкости среды: max N={max_n:.2f} > K={K:.2f}"
            )

        if max_n > self.EXPLOSIVE_LIMIT:
            diagnostics["explosive_growth"] = True
            warnings.append(f"Взрывной рост: max N={max_n:.2e}")

        diagnostics["min"] = min_n
        diagnostics["max"] = max_n
        diagnostics["final"] = final_n

        return times, values, {
            "warnings": warnings,
            "diagnostics": diagnostics,
        }


def get_template(key: str) -> AbstractSimulationTemplate:
    """Фабричный помощник для выбора шаблона."""
    mapping = {
        "standard": StandardTemplate,
        "clamped": ClampedNonNegativeTemplate,
        "diagnostic": DiagnosticTemplate,
    }
    if key not in mapping:
        raise ValidationError(f"Неизвестный шаблон расчёта: {key}")
    return mapping[key]()