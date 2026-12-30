from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from population_model import PopulationModel, ValidationError


# =====================================================================
# 1. ПАТТЕРН «СНИМОК» (Memento)
# =====================================================================


@dataclass(frozen=True)
class SimulationMemento:
    """
    Снимок (Memento) — неизменяемое сохранённое состояние
    SimulationOriginator.

    Поля доступны только для чтения (frozen=True). Originator
    записывает сюда своё внутреннее состояние при создании снимка
    и читает его при восстановлении.
    """

    label: str
    created_at: str

    # Параметры моделирования
    N0: float
    r: float
    K: float
    dt: float
    steps: int
    model: str

    # Результат расчёта
    times: Tuple[float, ...]
    values: Tuple[float, ...]


class SimulationOriginator:
    """
    Создатель (Originator) — объект, внутреннее состояние которого
    сохраняется в снимках и восстанавливается из них.

    Инкапсулирует параметры и результат последнего расчёта. Внешние
    объекты (GUI, посредник) не манипулируют полями напрямую — они
    работают через методы set_params / calculate / create_memento /
    restore_memento.
    """

    def __init__(self) -> None:
        self._N0: float = 10.0
        self._r: float = 0.3
        self._K: float = 1000.0
        self._dt: float = 1.0
        self._steps: int = 50
        self._model: str = "logistic"

        self._times: List[float] = []
        self._values: List[float] = []
        self._last_label: str = "—"

    # --- Параметры ---

    def set_params(
        self,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
    ) -> None:
        self._N0 = N0
        self._r = r
        self._K = K
        self._dt = dt
        self._steps = steps
        self._model = model

    def get_params(self) -> Dict[str, Any]:
        return {
            "N0": self._N0,
            "r": self._r,
            "K": self._K,
            "dt": self._dt,
            "steps": self._steps,
            "model": self._model,
        }

    # --- Расчёт ---

    def calculate(self) -> Tuple[List[float], List[float]]:
        pop_model = PopulationModel(
            N0=self._N0,
            r=self._r,
            K=self._K,
            dt=self._dt,
            model=self._model,
        )
        self._values = pop_model.calculate(self._steps)
        self._times = pop_model.time_axis(self._steps)
        return list(self._times), list(self._values)

    def get_result(self) -> Tuple[List[float], List[float]]:
        return list(self._times), list(self._values)

    @property
    def last_label(self) -> str:
        return self._last_label

    # --- Memento ---

    def create_memento(self, label: Optional[str] = None) -> SimulationMemento:
        now = datetime.now().strftime("%H:%M:%S")
        if label is None:
            label = (
                f"{now} | {self._model}, N0={self._N0:g}, "
                f"r={self._r:g}, K={self._K:g}, steps={self._steps}"
            )
        self._last_label = label
        return SimulationMemento(
            label=label,
            created_at=now,
            N0=self._N0,
            r=self._r,
            K=self._K,
            dt=self._dt,
            steps=self._steps,
            model=self._model,
            times=tuple(self._times),
            values=tuple(self._values),
        )

    def restore_memento(self, memento: SimulationMemento) -> None:
        self._N0 = memento.N0
        self._r = memento.r
        self._K = memento.K
        self._dt = memento.dt
        self._steps = memento.steps
        self._model = memento.model
        self._times = list(memento.times)
        self._values = list(memento.values)
        self._last_label = memento.label

    def set_result_from_external(
        self, times: List[float], values: List[float], label: str = "Загруженные данные"
    ) -> None:
        """Установка результата извне (например, после загрузки CSV)."""
        self._times = list(times)
        self._values = list(values)
        self._last_label = label

    def clear_result(self) -> None:
        self._times = []
        self._values = []
        self._last_label = "—"


class HistoryCaretaker:
    """
    Опекун (Caretaker) — хранит историю снимков, но не изменяет их
    и не заглядывает внутрь (для него снимок — «чёрный ящик»).
    """

    def __init__(self) -> None:
        self._mementos: List[SimulationMemento] = []

    def save(self, memento: SimulationMemento) -> int:
        self._mementos.append(memento)
        return len(self._mementos) - 1

    def get(self, index: int) -> SimulationMemento:
        if index < 0 or index >= len(self._mementos):
            raise IndexError(f"Снимок с индексом {index} не найден")
        return self._mementos[index]

    def last(self) -> Optional[SimulationMemento]:
        return self._mementos[-1] if self._mementos else None

    def labels(self) -> List[str]:
        return [m.label for m in self._mementos]

    def size(self) -> int:
        return len(self._mementos)

    def clear(self) -> None:
        self._mementos.clear()


# =====================================================================
# 2. ПАТТЕРН «ПОСРЕДНИК» (Mediator)
# =====================================================================


class Colleague(ABC):
    """
    Базовый коллега (Colleague) в паттерне «Посредник».

    Коллеги знают только о посреднике и взаимодействуют друг с другом
    исключительно через него.
    """

    def __init__(self, mediator: "SimulationMediator", name: str) -> None:
        self._mediator = mediator
        self.name = name

    def send(self, event: str, data: Any = None) -> None:
        self._mediator.notify(self, event, data)

    @abstractmethod
    def receive(self, event: str, data: Any = None) -> None:
        raise NotImplementedError


class SimulationMediator:
    """
    Посредник (Mediator) — централизует взаимодействие между
    коллегами (интерфейсными панелями), создателем (Originator) и
    опекуном (Caretaker).

    Поддерживаемые события:
      - "calculate_requested" — пользователь нажал «Рассчитать»;
      - "restore_requested"   — пользователь выбрал снимок и нажал
                                «Восстановить снимок»;
      - "clear_requested"     — пользователь нажал «Очистить»;
      - "data_loaded"         — данные загружены из CSV;
      - "snapshot_saved"      — внутреннее событие после сохранения снимка.
    """

    def __init__(
        self,
        originator: SimulationOriginator,
        caretaker: HistoryCaretaker,
    ) -> None:
        self.originator = originator
        self.caretaker = caretaker
        self._colleagues: Dict[str, Colleague] = {}

    def register(self, colleague: Colleague) -> None:
        self._colleagues[colleague.name] = colleague

    def notify(self, sender: Colleague, event: str, data: Any = None) -> None:
        if event == "calculate_requested":
            self._handle_calculate()
        elif event == "restore_requested":
            self._handle_restore(data)
        elif event == "clear_requested":
            self._handle_clear()
        elif event == "data_loaded":
            self._handle_data_loaded(data)
        # другие события могут быть добавлены без изменения коллег

    # --- Обработчики событий ---

    def _broadcast(self, event: str, data: Any = None) -> None:
        for colleague in self._colleagues.values():
            colleague.receive(event, data)

    def _handle_calculate(self) -> None:
        params_colleague = self._colleagues.get("parameters")
        if params_colleague is None:
            return

        try:
            params = params_colleague.receive_and_get_params()
        except ValidationError as e:
            self._broadcast("error", str(e))
            return

        self.originator.set_params(**params)
        try:
            times, values = self.originator.calculate()
        except ValidationError as e:
            self._broadcast("error", str(e))
            return

        memento = self.originator.create_memento()
        self.caretaker.save(memento)

        self._broadcast("result_updated", {
            "times": times,
            "values": values,
            "label": memento.label,
            "model": self.originator.get_params()["model"],
        })
        self._broadcast("history_updated", self.caretaker.labels())

    def _handle_restore(self, index: Optional[int]) -> None:
        if index is None:
            return
        try:
            memento = self.caretaker.get(index)
        except IndexError as e:
            self._broadcast("error", str(e))
            return

        self.originator.restore_memento(memento)
        params = self.originator.get_params()
        self._broadcast("params_updated", params)

        times = list(memento.times)
        values = list(memento.values)
        self._broadcast("result_updated", {
            "times": times,
            "values": values,
            "label": memento.label,
            "model": memento.model,
        })

    def _handle_clear(self) -> None:
        self.originator.clear_result()
        self._broadcast("cleared", None)

    def _handle_data_loaded(self, data: Dict[str, Any]) -> None:
        times = data["times"]
        values = data["values"]
        label = data.get("label", "Загруженные данные")
        self.originator.set_result_from_external(times, values, label=label)

        memento = self.originator.create_memento(label=label)
        self.caretaker.save(memento)

        self._broadcast("result_updated", {
            "times": list(times),
            "values": list(values),
            "label": label,
            "model": self.originator.get_params()["model"],
        })
        self._broadcast("history_updated", self.caretaker.labels())


# =====================================================================
# 3. Конкретные коллеги
# =====================================================================


class ParametersColleague(Colleague):
    """
    Коллега, управляющий полями ввода параметров модели.

    Читает значения из GUI и умеет применять параметры к полям
    (например, при восстановлении снимка).
    """

    def __init__(
        self,
        mediator: SimulationMediator,
        get_vars: Callable[[], Dict[str, Any]],
        set_params: Callable[[Dict[str, Any]], None],
    ) -> None:
        super().__init__(mediator, name="parameters")
        self._get_vars = get_vars
        self._set_params = set_params

    def receive_and_get_params(self) -> Dict[str, Any]:
        return self._get_vars()

    def receive(self, event: str, data: Any = None) -> None:
        if event == "params_updated" and isinstance(data, dict):
            self._set_params(data)


class ResultColleague(Colleague):
    """
    Коллега, отвечающий за отображение результата: таблицу и график.
    """

    def __init__(
        self,
        mediator: SimulationMediator,
        fill_table: Callable[[List[float], List[float]], None],
        plot_result: Callable[[List[float], List[float], str], None],
        clear_view: Callable[[], None],
    ) -> None:
        super().__init__(mediator, name="result")
        self._fill_table = fill_table
        self._plot_result = plot_result
        self._clear_view = clear_view

    def receive(self, event: str, data: Any = None) -> None:
        if event == "result_updated" and isinstance(data, dict):
            times = data["times"]
            values = data["values"]
            label = data.get("label", "Динамика популяции")
            self._fill_table(times, values)
            self._plot_result(times, values, label)
        elif event == "cleared":
            self._clear_view()


class HistoryColleague(Colleague):
    """
    Коллега, управляющий списком снимков (Memento).

    При получении события "history_updated" обновляет выпадающий список
    в GUI; при запросе восстановления — отправляет событие
    "restore_requested" посреднику.
    """

    def __init__(
        self,
        mediator: SimulationMediator,
        set_labels: Callable[[List[str]], None],
        on_error: Callable[[str], None],
    ) -> None:
        super().__init__(mediator, name="history")
        self._set_labels = set_labels
        self._on_error = on_error

    def request_restore(self, index: Optional[int]) -> None:
        self.send("restore_requested", index)

    def receive(self, event: str, data: Any = None) -> None:
        if event == "history_updated":
            self._set_labels(list(data or []))
        elif event == "error":
            self._on_error(str(data))