from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from population_model import PopulationModel, ValidationError


# =====================================================================
# Объект результата расчёта
# =====================================================================


@dataclass
class SimulationResult:
    """Результат расчёта модели популяции."""

    times: List[float]
    values: List[float]
    model: str
    steps: int
    metadata: Dict[str, object] = field(default_factory=dict)


# =====================================================================
# ПАТТЕРН «ЗАМЕСТИТЕЛЬ» (Proxy)
# =====================================================================


class SimulationSubject(ABC):
    """
    Субъект (Subject) — общий интерфейс для реального объекта
    и его заместителя. Клиент (GUI) работает только с этим интерфейсом.
    """

    @abstractmethod
    def calculate(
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
    def stats(self) -> Dict[str, object]:
        raise NotImplementedError


class RealSimulationSubject(SimulationSubject):
    """
    Реальный субъект (RealSubject) — непосредственно выполняет
    численное моделирование через PopulationModel из population_app.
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
        pop_model = PopulationModel(N0=N0, r=r, K=K, dt=dt, model=model)
        values = pop_model.calculate(steps)
        times = pop_model.time_axis(steps)
        return SimulationResult(
            times=times,
            values=values,
            model=model,
            steps=steps,
            metadata={"computed_by": "RealSimulationSubject"},
        )

    def stats(self) -> Dict[str, object]:
        return {"role": "RealSimulationSubject"}


class SimulationProxy(SimulationSubject):
    """
    Заместитель (Proxy).

    Реализует три функции:
      1. Виртуальный заместитель (ленивая инициализация):
         RealSimulationSubject создаётся только при первом реальном
         вычислении.
      2. Кэширующий заместитель:
         хранит результаты по ключу (N0, r, K, dt, steps, model) и
         возвращает их при повторном запросе без пересчёта.
      3. Заместитель защиты (Protection Proxy):
         блокирует вычисления с steps > max_steps, если не включён
         флаг allow_heavy.

    Также ведёт статистику обращений (для наглядности работы паттерна).
    """

    def __init__(
        self,
        max_steps: int = 500,
        allow_heavy: bool = False,
    ) -> None:
        self.max_steps = max_steps
        self.allow_heavy = allow_heavy

        # Ленивая инициализация реального субъекта
        self._real_subject: Optional[RealSimulationSubject] = None

        # Кэш результатов
        self._cache: Dict[Tuple[float, float, float, float, int, str], SimulationResult] = {}

        # Статистика
        self._requests_count: int = 0
        self._cache_hits: int = 0
        self._cache_misses: int = 0
        self._blocked_count: int = 0

    # --- Внутренние помощники ---

    def _ensure_real_subject(self) -> RealSimulationSubject:
        if self._real_subject is None:
            self._real_subject = RealSimulationSubject()
        return self._real_subject

    @staticmethod
    def _make_key(
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ) -> Tuple[float, float, float, float, int, str]:
        return (round(N0, 6), round(r, 6), round(K, 6), round(dt, 6), int(steps), str(model))

    # --- Интерфейс SimulationSubject ---

    def calculate(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str = "logistic",
    ) -> SimulationResult:
        self._requests_count += 1

        # 1. Защита: блокируем слишком тяжёлый расчёт
        if steps > self.max_steps and not self.allow_heavy:
            self._blocked_count += 1
            raise ValidationError(
                f"Заместитель заблокировал расчёт: steps={steps} > "
                f"max_steps={self.max_steps}. Снимите защиту в настройках."
            )

        # 2. Кэш
        key = self._make_key(N0, r, K, dt, steps, model)
        if key in self._cache:
            self._cache_hits += 1
            cached = self._cache[key]
            # Возвращаем копию с обновлёнными метаданными, чтобы клиент
            # видел, что результат получен из кэша Proxy
            return SimulationResult(
                times=list(cached.times),
                values=list(cached.values),
                model=cached.model,
                steps=cached.steps,
                metadata={
                    **cached.metadata,
                    "served_by": "SimulationProxy (cache hit)",
                },
            )

        # 3. Промах кэша -> ленивая инициализация и реальный расчёт
        self._cache_misses += 1
        real = self._ensure_real_subject()
        result = real.calculate(N0, r, K, dt, steps, model)
        result.metadata["served_by"] = "SimulationProxy (real calculation)"

        # Сохраняем в кэш (храним независимую копию списков)
        self._cache[key] = SimulationResult(
            times=list(result.times),
            values=list(result.values),
            model=result.model,
            steps=result.steps,
            metadata=dict(result.metadata),
        )
        return result

    def stats(self) -> Dict[str, object]:
        return {
            "role": "SimulationProxy",
            "real_subject_created": self._real_subject is not None,
            "requests": self._requests_count,
            "cache_hits": self._cache_hits,
            "cache_misses": self._cache_misses,
            "blocked": self._blocked_count,
            "cache_size": len(self._cache),
            "max_steps": self.max_steps,
            "allow_heavy": self.allow_heavy,
        }

    # --- Дополнительные методы управления заместителем ---

    def clear_cache(self) -> int:
        """Очищает кэш результатов. Возвращает число удалённых записей."""
        removed = len(self._cache)
        self._cache.clear()
        return removed

    def set_protection(self, allow_heavy: bool, max_steps: Optional[int] = None) -> None:
        self.allow_heavy = allow_heavy
        if max_steps is not None:
            self.max_steps = max_steps