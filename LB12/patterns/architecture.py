from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from file_manager import FileManager
from population_model import PopulationModel, ValidationError


# =====================================================================
# Слой Domain (Model): предметная область
# =====================================================================


@dataclass
class SimulationParams:
    """Параметры моделирования (доменная модель)."""

    N0: float
    r: float
    K: float
    dt: float
    steps: int
    model: str = "logistic"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SimulationParams":
        try:
            return cls(
                N0=float(data["N0"]),
                r=float(data["r"]),
                K=float(data["K"]),
                dt=float(data["dt"]),
                steps=int(data["steps"]),
                model=str(data.get("model", "logistic")),
            )
        except (KeyError, ValueError, TypeError) as e:
            raise ValidationError(f"Некорректные параметры: {e}")

    def validate(self) -> None:
        if self.N0 < 0:
            raise ValidationError(
                "Начальная численность N0 не может быть отрицательной"
            )
        if self.K <= 0:
            raise ValidationError("Ёмкость среды K должна быть больше нуля")
        if self.dt <= 0:
            raise ValidationError("Шаг моделирования dt должен быть больше нуля")
        if self.steps < 1:
            raise ValidationError("Количество шагов должно быть >= 1")
        if self.model not in ("logistic", "exponential"):
            raise ValidationError(f"Неизвестная модель: {self.model}")


@dataclass
class SimulationResult:
    """Результат моделирования (доменная модель)."""

    times: List[float]
    values: List[float]
    label: str = "Динамика популяции"
    metadata: Dict[str, Any] = field(default_factory=dict)


# =====================================================================
# Слой Application (Use Cases) и порты
# =====================================================================


class SimulationStoragePort(ABC):
    """
    Порт (Port) для работы с хранилищем результатов.

    UseCase зависит только от этого интерфейса, а не от CSV/JSON/БД.
    """

    @abstractmethod
    def save(self, path: str, result: SimulationResult) -> None:
        raise NotImplementedError

    @abstractmethod
    def load(self, path: str) -> SimulationResult:
        raise NotImplementedError


class SimulationUseCase:
    """
    Бизнес-сценарий моделирования (Use Case).

    Не зависит от Tkinter, matplotlib и FileManager напрямую:
      - расчёт выполняет через доменную модель PopulationModel;
      - сохранение/загрузку — через порт SimulationStoragePort.
    """

    def __init__(self, storage: SimulationStoragePort) -> None:
        self.storage = storage

    def calculate(self, params: SimulationParams) -> SimulationResult:
        params.validate()
        model = PopulationModel(
            N0=params.N0,
            r=params.r,
            K=params.K,
            dt=params.dt,
            model=params.model,
        )
        values = model.calculate(params.steps)
        times = model.time_axis(params.steps)
        label = (
            f"{params.model} | N0={params.N0:g}, r={params.r:g}, "
            f"K={params.K:g}, steps={params.steps}"
        )
        return SimulationResult(times=times, values=values, label=label)

    def save(self, path: str, result: SimulationResult) -> None:
        self.storage.save(path, result)

    def load(self, path: str) -> SimulationResult:
        return self.storage.load(path)


# =====================================================================
# Слой Interface Adapters: адаптер хранилища CSV
# =====================================================================


class CsvStorageAdapter(SimulationStoragePort):
    """Адаптер (Adapter) порта хранилища к FileManager из population_app."""

    def save(self, path: str, result: SimulationResult) -> None:
        FileManager.save_csv(path, result.times, result.values)

    def load(self, path: str) -> SimulationResult:
        times, values = FileManager.load_csv(path)
        return SimulationResult(
            times=times,
            values=values,
            label="Загруженные данные",
            metadata={"source": "csv"},
        )


# =====================================================================
# Слой Interface Adapters: MVP для UI
# =====================================================================


class SimulationView(ABC):
    """
    Интерфейс View в паттерне MVP.

    View полностью «тупое»: только собирает ввод и отображает результат.
    Никакой бизнес-логики и обращений к UseCase/Domain внутри View нет.
    """

    @abstractmethod
    def get_inputs(self) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def show_result(self, result: SimulationResult) -> None:
        raise NotImplementedError

    @abstractmethod
    def show_error(self, message: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def show_info(self, message: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def set_save_enabled(self, enabled: bool) -> None:
        raise NotImplementedError

    @abstractmethod
    def clear(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def ask_save_path(self) -> Optional[str]:
        raise NotImplementedError

    @abstractmethod
    def ask_load_path(self) -> Optional[str]:
        raise NotImplementedError


class SimulationPresenter:
    """
    Presenter в паттерне MVP.

    Связывает View и UseCase:
      - получает от View сырые данные;
      - преобразует их в доменные параметры и валидирует;
      - вызывает UseCase;
      - обновляет View результатом или сообщением об ошибке.

    Presenter не зависит от конкретных виджетов Tkinter — только от
    интерфейса SimulationView.
    """

    def __init__(self, view: SimulationView, use_case: SimulationUseCase) -> None:
        self.view = view
        self.use_case = use_case
        self._current_result: Optional[SimulationResult] = None
        self.view.set_save_enabled(False)

    def calculate(self) -> None:
        try:
            raw = self.view.get_inputs()
            params = SimulationParams.from_dict(raw)
            result = self.use_case.calculate(params)
        except ValidationError as e:
            self.view.show_error(str(e))
            return

        self._current_result = result
        self.view.show_result(result)
        self.view.set_save_enabled(True)

    def save(self) -> None:
        if self._current_result is None:
            self.view.show_error("Нет данных для сохранения")
            return

        path = self.view.ask_save_path()
        if not path:
            return

        try:
            self.use_case.save(path, self._current_result)
            self.view.show_info(f"Сохранено:\n{path}")
        except Exception as e:
            self.view.show_error(str(e))

    def load(self) -> None:
        path = self.view.ask_load_path()
        if not path:
            return

        try:
            result = self.use_case.load(path)
        except Exception as e:
            self.view.show_error(str(e))
            return

        self._current_result = result
        self.view.show_result(result)
        self.view.set_save_enabled(True)

    def clear(self) -> None:
        self._current_result = None
        self.view.clear()
        self.view.set_save_enabled(False)