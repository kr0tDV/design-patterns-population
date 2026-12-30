from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from file_manager import FileManager
from population_model import PopulationModel, ValidationError


# =====================================================================
# Доменные объекты
# =====================================================================


@dataclass
class SimulationParams:
    N0: float
    r: float
    K: float
    dt: float
    steps: int
    model: str = "logistic"

    def validate(self) -> None:
        if self.N0 < 0:
            raise ValidationError("N0 не может быть отрицательной")
        if self.K <= 0:
            raise ValidationError("K должна быть больше нуля")
        if self.dt <= 0:
            raise ValidationError("dt должен быть больше нуля")
        if self.steps < 1:
            raise ValidationError("steps должно быть >= 1")
        if self.model not in ("logistic", "exponential"):
            raise ValidationError(f"Неизвестная модель: {self.model}")


@dataclass
class SimulationResult:
    times: List[float]
    values: List[float]
    label: str = "Динамика популяции"
    metadata: Dict[str, Any] = field(default_factory=dict)


# =====================================================================
# 1. EVENT SOURCING (журнал событий)
# =====================================================================


@dataclass(frozen=True)
class DomainEvent:
    """Доменное событие журнала (Event Sourcing)."""

    event_type: str
    timestamp: str
    payload: Dict[str, Any]


class EventStore:
    """
    Хранилище событий (Event Store).

    Текущее состояние восстанавливается воспроизведением событий.
    Никакие поля состояния не перезаписываются — только дописываются
    новые события.
    """

    def __init__(self) -> None:
        self._events: List[DomainEvent] = []

    def append(self, event_type: str, payload: Dict[str, Any]) -> DomainEvent:
        event = DomainEvent(
            event_type=event_type,
            timestamp=datetime.now().strftime("%H:%M:%S.%f")[:-3],
            payload=dict(payload),
        )
        self._events.append(event)
        return event

    def all_events(self) -> List[DomainEvent]:
        return list(self._events)

    def events_by_type(self, event_type: str) -> List[DomainEvent]:
        return [e for e in self._events if e.event_type == event_type]

    def size(self) -> int:
        return len(self._events)

    def replay_state(self) -> Dict[str, Any]:
        """
        Восстановление проекции текущего состояния воспроизведением
        событий (Event Sourcing replay).
        """
        state: Dict[str, Any] = {
            "last_result": None,
            "last_params": None,
            "failed_count": 0,
            "saved_count": 0,
        }
        for event in self._events:
            if event.event_type == "SimulationCompleted":
                state["last_result"] = {
                    "times": list(event.payload["times"]),
                    "values": list(event.payload["values"]),
                    "label": event.payload.get("label", "—"),
                }
                state["last_params"] = event.payload.get("params")
            elif event.event_type == "SimulationFailed":
                state["failed_count"] += 1
            elif event.event_type == "ResultSaved":
                state["saved_count"] += 1
            elif event.event_type == "ResultCleared":
                state["last_result"] = None
        return state


# =====================================================================
# 2. CIRCUIT BREAKER
# =====================================================================


class CircuitBreakerOpen(RuntimeError):
    """Исключение: предохранитель разомкнут."""


class CircuitBreaker:
    """
    Предохранитель (Circuit Breaker).

    Состояния:
      - CLOSED    — вызовы проходят;
      - OPEN      — вызовы блокируются на `reset_timeout` секунд;
      - HALF_OPEN — после таймаута пропускается пробный вызов.
    """

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"

    def __init__(
        self,
        failure_threshold: int = 3,
        reset_timeout: float = 5.0,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.reset_timeout = reset_timeout
        self._state = self.CLOSED
        self._failures = 0
        self._opened_at: Optional[float] = None

    @property
    def state(self) -> str:
        if (
            self._state == self.OPEN
            and self._opened_at is not None
            and time.time() - self._opened_at >= self.reset_timeout
        ):
            self._state = self.HALF_OPEN
        return self._state

    def call(self, func: Callable, *args, **kwargs):
        state = self.state
        if state == self.OPEN:
            raise CircuitBreakerOpen(
                f"CircuitBreaker OPEN: вызовы заблокированы "
                f"(повтор через {self.reset_timeout - (time.time() - self._opened_at):.1f} с)"
            )

        try:
            result = func(*args, **kwargs)
        except Exception:
            self._failures += 1
            if self._failures >= self.failure_threshold:
                self._state = self.OPEN
                self._opened_at = time.time()
            raise

        # успех
        self._failures = 0
        self._state = self.CLOSED
        self._opened_at = None
        return result

    def reset(self) -> None:
        self._state = self.CLOSED
        self._failures = 0
        self._opened_at = None


# =====================================================================
# 3. SAGA (распределённая транзакция расчёта)
# =====================================================================


@dataclass
class SagaStep:
    name: str
    action: Callable[[], None]
    compensation: Optional[Callable[[], None]] = None


class SagaError(RuntimeError):
    pass


class SimulationSaga:
    """
    Saga — управляет распределённой транзакцией расчёта:
      1. validate
      2. compute
      3. persist (в Event Store)
      4. notify (уведомить подписчиков)

    При сбое на любом шаге запускаются компенсирующие действия
    выполненных шагов в обратном порядке.
    """

    def __init__(self) -> None:
        self.steps: List[SagaStep] = []
        self.completed_steps: List[SagaStep] = []
        self.aborted: bool = False

    def add_step(self, step: SagaStep) -> None:
        self.steps.append(step)

    def run(self) -> None:
        self.completed_steps = []
        self.aborted = False
        try:
            for step in self.steps:
                step.action()
                self.completed_steps.append(step)
        except Exception as e:
            self.aborted = True
            for step in reversed(self.completed_steps):
                if step.compensation is not None:
                    try:
                        step.compensation()
                    except Exception:
                        pass
            raise SagaError(f"Сбой на шаге '{step.name}': {e}") from e


# =====================================================================
# 4. CQRS: разделение чтения и записи
# =====================================================================


class SimulationWriteService:
    """
    Сервис записи (Command side в CQRS).

    Отвечает за расчёт и запись событий в Event Store. Не занимается
    запросами на чтение.
    """

    def __init__(self, event_store: EventStore) -> None:
        self.event_store = event_store
        self.fail_next: bool = False  # для демонстрации сбоя Saga

    def calculate(self, params: SimulationParams) -> SimulationResult:
        if self.fail_next:
            self.fail_next = False
            self.event_store.append("SimulationFailed", {
                "reason": "Имитация сбоя сервиса расчёта",
                "params": self._params_to_dict(params),
            })
            raise ValidationError("Имитация сбоя сервиса расчёта")

        params.validate()
        model = PopulationModel(
            N0=params.N0, r=params.r, K=params.K,
            dt=params.dt, model=params.model,
        )
        values = model.calculate(params.steps)
        times = model.time_axis(params.steps)
        label = (
            f"{params.model} | N0={params.N0:g}, r={params.r:g}, "
            f"K={params.K:g}, steps={params.steps}"
        )

        self.event_store.append("SimulationCompleted", {
            "times": times,
            "values": values,
            "label": label,
            "params": self._params_to_dict(params),
        })
        return SimulationResult(times=times, values=values, label=label)

    def save_result(self, path: str, result: SimulationResult) -> None:
        FileManager.save_csv(path, result.times, result.values)
        self.event_store.append("ResultSaved", {"path": path})

    def clear(self) -> None:
        self.event_store.append("ResultCleared", {})

    @staticmethod
    def _params_to_dict(p: SimulationParams) -> Dict[str, Any]:
        return {
            "N0": p.N0, "r": p.r, "K": p.K,
            "dt": p.dt, "steps": p.steps, "model": p.model,
        }


class SimulationQueryService:
    """
    Сервис чтения (Query side в CQRS).

    Не изменяет состояние. Читает проекцию состояния из Event Store
    или журнал событий.
    """

    def __init__(self, event_store: EventStore) -> None:
        self.event_store = event_store

    def current_result(self) -> Optional[SimulationResult]:
        state = self.event_store.replay_state()
        last = state.get("last_result")
        if last is None:
            return None
        return SimulationResult(
            times=list(last["times"]),
            values=list(last["values"]),
            label=last.get("label", "Динамика популяции"),
        )

    def event_log(self) -> List[DomainEvent]:
        return self.event_store.all_events()

    def summary(self) -> Dict[str, Any]:
        state = self.event_store.replay_state()
        return {
            "events_total": self.event_store.size(),
            "failed": state["failed_count"],
            "saved": state["saved_count"],
            "has_result": state["last_result"] is not None,
        }


# =====================================================================
# 5. API GATEWAY
# =====================================================================


class SimulationGateway:
    """
    API Gateway — единая точка входа для GUI.

    Маршрутизирует запросы к Write/Query сервисам, проверяет ключ
    доступа (упрощённо), ведёт журнал обращений и координирует
    Circuit Breaker + Saga вокруг операции расчёта.
    """

    def __init__(
        self,
        write_service: SimulationWriteService,
        query_service: SimulationQueryService,
        event_store: EventStore,
        api_key: str = "population-demo-key",
    ) -> None:
        self.write_service = write_service
        self.query_service = query_service
        self.event_store = event_store
        self.api_key = api_key
        self.breaker = CircuitBreaker(failure_threshold=3, reset_timeout=5.0)
        self.request_log: List[str] = []

    # --- Аутентификация ---

    def _check_key(self, api_key: str) -> None:
        if api_key != self.api_key:
            self.request_log.append("401 Unauthorized")
            raise PermissionError("Неверный API-ключ")

    # --- Маршрутизация ---

    def calculate(
        self,
        api_key: str,
        params: SimulationParams,
    ) -> SimulationResult:
        self._check_key(api_key)
        self.request_log.append(
            f"POST /calculate | N0={params.N0:g}, r={params.r:g}, "
            f"K={params.K:g}, steps={params.steps}, model={params.model}"
        )

        holder: Dict[str, Any] = {"result": None}

        saga = SimulationSaga()
        saga.add_step(SagaStep(
            name="validate",
            action=lambda: params.validate(),
        ))
        saga.add_step(SagaStep(
            name="compute",
            action=lambda: holder.__setitem__(
                "result",
                self.breaker.call(self.write_service.calculate, params),
            ),
            compensation=lambda: self.event_store.append(
                "SimulationCompensated", {"reason": "Откат расчёта"}
            ),
        ))
        saga.add_step(SagaStep(
            name="notify",
            action=lambda: None,
        ))

        saga.run()
        return holder["result"]

    def save_result(self, api_key: str, path: str) -> None:
        self._check_key(api_key)
        self.request_log.append(f"POST /save | path={path}")
        result = self.query_service.current_result()
        if result is None:
            raise ValidationError("Нет данных для сохранения")
        self.write_service.save_result(path, result)

    def load_result(self, api_key: str, path: str) -> SimulationResult:
        self._check_key(api_key)
        self.request_log.append(f"POST /load | path={path}")
        times, values = FileManager.load_csv(path)
        result = SimulationResult(
            times=times,
            values=values,
            label=f"CSV: {path}",
        )
        self.event_store.append("ResultLoaded", {
            "path": path,
            "times": times,
            "values": values,
        })
        return result

    def clear(self, api_key: str) -> None:
        self._check_key(api_key)
        self.request_log.append("POST /clear")
        self.write_service.clear()

    def current_result(self, api_key: str) -> Optional[SimulationResult]:
        self._check_key(api_key)
        self.request_log.append("GET /result")
        return self.query_service.current_result()

    def summary(self, api_key: str) -> Dict[str, Any]:
        self._check_key(api_key)
        self.request_log.append("GET /summary")
        s = self.query_service.summary()
        s["breaker_state"] = self.breaker.state
        return s

    def event_log(self, api_key: str) -> List[DomainEvent]:
        self._check_key(api_key)
        self.request_log.append("GET /events")
        return self.query_service.event_log()