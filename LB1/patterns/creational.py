from __future__ import annotations

from typing import Any, Dict

from population_model import PopulationModel


class SimulationConfigSingleton:
    """
    Порождающий паттерн «Одиночка» (Singleton).

    Хранит единые значения по умолчанию для параметров моделирования
    (N0, r, K, dt, model, steps). Используется GUI при запуске и
    обновляется после каждого расчёта.
    """

    _instance: "SimulationConfigSingleton | None" = None

    def __new__(cls) -> "SimulationConfigSingleton":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._defaults: Dict[str, Any] = {
                "N0": 10.0,
                "r": 0.3,
                "K": 1000.0,
                "dt": 1.0,
                "model": "logistic",
                "steps": 50,
            }
        return cls._instance

    def get(self, key: str, default: Any = None) -> Any:
        return self._defaults.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self._defaults[key] = value

    def snapshot(self) -> Dict[str, Any]:
        """Копия текущей конфигурации."""
        return dict(self._defaults)


class PopulationModelBuilder:
    """
    Порождающий паттерн «Строитель» (Builder).

    Пошагово собирает объект PopulationModel. Начальные значения
    берутся из SimulationConfigSingleton.
    """

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> "PopulationModelBuilder":
        cfg = SimulationConfigSingleton()
        self._N0: float = float(cfg.get("N0", 10.0))
        self._r: float = float(cfg.get("r", 0.3))
        self._K: float = float(cfg.get("K", 1000.0))
        self._dt: float = float(cfg.get("dt", 1.0))
        self._model: str = str(cfg.get("model", "logistic"))
        return self

    def set_N0(self, value: float) -> "PopulationModelBuilder":
        self._N0 = value
        return self

    def set_r(self, value: float) -> "PopulationModelBuilder":
        self._r = value
        return self

    def set_K(self, value: float) -> "PopulationModelBuilder":
        self._K = value
        return self

    def set_dt(self, value: float) -> "PopulationModelBuilder":
        self._dt = value
        return self

    def set_model(self, value: str) -> "PopulationModelBuilder":
        self._model = value
        return self

    def build(self) -> PopulationModel:
        return PopulationModel(
            N0=self._N0,
            r=self._r,
            K=self._K,
            dt=self._dt,
            model=self._model,
        )