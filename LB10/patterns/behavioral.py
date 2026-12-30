from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from file_manager import FileManager
from population_model import PopulationModel, ValidationError


# =====================================================================
# Объект результата и источник данных (Subject)
# =====================================================================


@dataclass
class SimulationResult:
    """Результат одного расчёта модели популяции."""

    times: List[float]
    values: List[float]
    model: str
    steps: int
    label: str = "Динамика популяции"
    metadata: Dict[str, object] = field(default_factory=dict)


class Observer(ABC):
    """
    Наблюдатель (Observer).

    Получает уведомление от источника данных и синхронизирует
    представление (таблицу, график, статус, журнал).
    """

    @abstractmethod
    def update(self, store: "SimulationDataStore") -> None:
        raise NotImplementedError


class SimulationDataStore:
    """
    Источник данных (Subject) — хранит текущее состояние, результат и
    сообщение об ошибке, уведомляет подписчиков об изменениях.

    Наблюдатели не зависят друг от друга и от GUI: они получают
    ссылку на хранилище и читают нужные поля.
    """

    def __init__(self) -> None:
        self._observers: List[Observer] = []
        self.result: Optional[SimulationResult] = None
        self.state_name: str = ""
        self.state_description: str = ""
        self.message: str = ""
        self.error: str = ""
        self.can_save: bool = False
        self.can_clear: bool = False

    def attach(self, observer: Observer) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: Observer) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(self) -> None:
        for observer in list(self._observers):
            observer.update(self)


# =====================================================================
# 1. ПАТТЕРН «СОСТОЯНИЕ» (State)
# =====================================================================


class SimulationState(ABC):
    """
    Состояние (State) — базовый класс состояния контекста
    SimulationStateMachine.

    Каждое состояние определяет:
      - имя и описание (для GUI);
      - разрешены ли сохранение и очистка;
      - поведение при расчёте / сохранении / очистке / загрузке.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def description(self) -> str:
        raise NotImplementedError

    def can_save(self) -> bool:
        return False

    def can_clear(self) -> bool:
        return False

    def handle_calculate(
        self,
        context: "SimulationStateMachine",
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ) -> SimulationResult:
        raise NotImplementedError

    def handle_save(
        self,
        context: "SimulationStateMachine",
        path: str,
    ) -> None:
        raise ValidationError("В текущем состоянии сохранение невозможно")

    def handle_clear(self, context: "SimulationStateMachine") -> None:
        raise NotImplementedError


class IdleState(SimulationState):
    """Исходное состояние: расчёт ещё не выполнялся (или результат очищен)."""

    @property
    def name(self) -> str:
        return "Idle"

    @property
    def description(self) -> str:
        return "Ожидание расчёта: задайте параметры и нажмите «Рассчитать»"

    def can_save(self) -> bool:
        return False

    def can_clear(self) -> bool:
        return False

    def handle_calculate(
        self,
        context: "SimulationStateMachine",
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ) -> SimulationResult:
        return _compute_result(N0, r, K, dt, steps, model)

    def handle_clear(self, context: "SimulationStateMachine") -> None:
        # В Idle очищать нечего — оставляем состояние без изменений
        context.store.message = "Очистка: данных ещё нет"
        context.store.error = ""
        context.notify()


class ErrorState(SimulationState):
    """Состояние ошибки: параметры не прошли валидацию."""

    @property
    def name(self) -> str:
        return "Error"

    @property
    def description(self) -> str:
        return "Ошибка параметров: исправьте ввод и повторите расчёт"

    def can_save(self) -> bool:
        return False

    def can_clear(self) -> bool:
        return True

    def handle_calculate(
        self,
        context: "SimulationStateMachine",
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ) -> SimulationResult:
        return _compute_result(N0, r, K, dt, steps, model)

    def handle_save(
        self,
        context: "SimulationStateMachine",
        path: str,
    ) -> None:
        raise ValidationError(
            "Сохранение невозможно: сначала исправьте ошибки параметров"
        )

    def handle_clear(self, context: "SimulationStateMachine") -> None:
        context.store.result = None
        context.store.error = ""
        context.store.message = "Ошибка сброшена"
        context.transition_to(IdleState())


class ComputedState(SimulationState):
    """Состояние успешного расчёта: доступны сохранение и очистка."""

    @property
    def name(self) -> str:
        return "Computed"

    @property
    def description(self) -> str:
        return "Результат рассчитан: можно сохранить в CSV или очистить"

    def can_save(self) -> bool:
        return True

    def can_clear(self) -> bool:
        return True

    def handle_calculate(
        self,
        context: "SimulationStateMachine",
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ) -> SimulationResult:
        return _compute_result(N0, r, K, dt, steps, model)

    def handle_save(
        self,
        context: "SimulationStateMachine",
        path: str,
    ) -> None:
        result = context.store.result
        if result is None:
            raise ValidationError("Нет данных для сохранения")
        FileManager.save_csv(path, result.times, result.values)
        context.store.message = f"Сохранено: {path}"

    def handle_clear(self, context: "SimulationStateMachine") -> None:
        context.store.result = None
        context.store.error = ""
        context.store.message = "Результат очищен"
        context.transition_to(IdleState())


def _compute_result(
    N0: float,
    r: float,
    K: float,
    dt: float,
    steps: int,
    model: str,
) -> SimulationResult:
    pop_model = PopulationModel(N0=N0, r=r, K=K, dt=dt, model=model)
    values = pop_model.calculate(steps)
    times = pop_model.time_axis(steps)
    return SimulationResult(
        times=times,
        values=values,
        model=model,
        steps=steps,
        label=f"{model} | N0={N0:g}, r={r:g}, K={K:g}, steps={steps}",
    )


class SimulationStateMachine:
    """
    Контекст (Context) для паттерна «Состояние».

    Хранит текущее состояние, делегирует ему выполнение операций и
    координирует обновление SimulationDataStore.
    """

    def __init__(self, store: SimulationDataStore) -> None:
        self.store = store
        self._state: SimulationState = IdleState()
        self._sync_store()

    @property
    def state(self) -> SimulationState:
        return self._state

    def transition_to(self, new_state: SimulationState) -> None:
        self._state = new_state
        self._sync_store()
        self.store.notify()

    def notify(self) -> None:
        self._sync_store()
        self.store.notify()

    def _sync_store(self) -> None:
        self.store.state_name = self._state.name
        self.store.state_description = self._state.description
        self.store.can_save = self._state.can_save()
        self.store.can_clear = self._state.can_clear()

    def calculate(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ) -> SimulationResult:
        try:
            result = self._state.handle_calculate(
                self, N0, r, K, dt, steps, model
            )
        except ValidationError as e:
            self.store.result = None
            self.store.error = str(e)
            self.store.message = "Ошибка расчёта"
            self.transition_to(ErrorState())
            raise

        self.store.result = result
        self.store.error = ""
        self.store.message = "Расчёт выполнен успешно"
        self.transition_to(ComputedState())
        return result

    def save(self, path: str) -> None:
        self._state.handle_save(self, path)
        self.notify()

    def clear(self) -> None:
        self._state.handle_clear(self)

    def load_external(self, times: List[float], values: List[float], label: str) -> None:
        result = SimulationResult(
            times=list(times),
            values=list(values),
            model="loaded",
            steps=max(0, len(times) - 1),
            label=label,
            metadata={"source": "csv"},
        )
        self.store.result = result
        self.store.error = ""
        self.store.message = f"Загружено: {label}"
        self.transition_to(ComputedState())