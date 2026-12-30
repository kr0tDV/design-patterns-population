from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from file_manager import FileManager
from plot_builder import PlotBuilder
from population_model import PopulationModel, ValidationError


# =====================================================================
# Вспомогательная модель результата
# =====================================================================


@dataclass
class SimulationResult:
    """Результат расчёта, возвращаемый фасадом."""

    times: List[float]
    values: List[float]
    title: str = "Динамика популяции"
    metadata: Dict[str, object] = field(default_factory=dict)


# =====================================================================
# 1. ПАТТЕРН «ПРИСПОСОБЛЕНЕЦ» (Flyweight)
# =====================================================================


class PlotStyleFlyweight:
    """
    Приспособленец (Flyweight) — хранит ВНУТРЕННЕЕ (общее) состояние
    стиля отрисовки ряда на графике.

    Внутреннее состояние (неизменяемое):
      - color       — цвет линии;
      - marker      — маркер точки;
      - linestyle   — тип линии;
      - linewidth   — толщина линии;
      - legend_prefix — префикс легенды.

    Внешнее состояние (передаётся в метод render и НЕ хранится в объекте):
      - times, values — данные конкретного ряда;
      - label         — подпись конкретного ряда.
    """

    def __init__(
        self,
        key: str,
        color: str,
        marker: str,
        linestyle: str = "-",
        linewidth: float = 1.5,
        legend_prefix: str = "",
    ):
        self.key = key
        self.color = color
        self.marker = marker
        self.linestyle = linestyle
        self.linewidth = linewidth
        self.legend_prefix = legend_prefix

    def render(
        self,
        ax,
        times: List[float],
        values: List[float],
        label: Optional[str] = None,
    ) -> None:
        """Применяет внутренний стиль к внешним данным ряда."""
        full_label = (
            f"{self.legend_prefix}{label}"
            if self.legend_prefix and label
            else (label or self.legend_prefix or self.key)
        )
        ax.plot(
            times,
            values,
            color=self.color,
            marker=self.marker,
            linestyle=self.linestyle,
            linewidth=self.linewidth,
            markersize=3,
            label=full_label,
        )

    def __repr__(self) -> str:
        return f"PlotStyleFlyweight(key={self.key!r}, color={self.color!r})"


class PlotStyleFactory:
    """
    Фабрика приспособленцев (FlyweightFactory).

    Хранит пул уже созданных легковесов. Если стиль с таким ключом уже
    существует — возвращается тот же самый объект (экономия памяти и
    гарантия согласованности стиля на всех рядах).
    """

    def __init__(self) -> None:
        self._pool: Dict[str, PlotStyleFlyweight] = {}

    def get_style(self, key: str) -> PlotStyleFlyweight:
        if key not in self._pool:
            if key == "logistic":
                self._pool[key] = PlotStyleFlyweight(
                    key=key,
                    color="#1f77b4",
                    marker="o",
                    linestyle="-",
                    linewidth=1.8,
                    legend_prefix="Логистическая: ",
                )
            elif key == "exponential":
                self._pool[key] = PlotStyleFlyweight(
                    key=key,
                    color="#d62728",
                    marker="s",
                    linestyle="--",
                    linewidth=1.8,
                    legend_prefix="Экспоненциальная: ",
                )
            elif key == "comparison":
                self._pool[key] = PlotStyleFlyweight(
                    key=key,
                    color="#2ca02c",
                    marker="^",
                    linestyle=":",
                    linewidth=1.5,
                    legend_prefix="Сравнение: ",
                )
            else:
                self._pool[key] = PlotStyleFlyweight(
                    key=key,
                    color="#7f7f7f",
                    marker=None,
                    linestyle="-",
                    linewidth=1.2,
                    legend_prefix="",
                )
        return self._pool[key]

    def pool_size(self) -> int:
        return len(self._pool)

    def pool_keys(self) -> List[str]:
        return list(self._pool.keys())


@dataclass
class PlotSeries:
    """
    Внешнее состояние для легковеса: конкретный ряд данных.
    Сами стилевые характеристики берутся из переданного легковеса.
    """

    style_key: str
    times: List[float]
    values: List[float]
    label: str


# =====================================================================
# 2. ПАТТЕРН «ФАСАД» (Facade)
# =====================================================================


class SimulationFacade:
    """
    Фасад (Facade) — предоставляет простой унифицированный интерфейс
    к сложной подсистеме моделирования популяции.

    Скрывает от клиента (GUI) взаимодействие сразу с несколькими классами:
      - PopulationModel  — валидация и расчёт;
      - FileManager      — сохранение/загрузка CSV;
      - PlotBuilder      — базовая отрисовка;
      - PlotStyleFactory — пул стилей (Приспособленец).

    Клиент вызывает только методы фасада и ничего не знает о внутреннем
    устройстве подсистем.
    """

    def __init__(self, style_factory: Optional[PlotStyleFactory] = None):
        self._style_factory = style_factory or PlotStyleFactory()

    # --- Расчёт модели ---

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
            title=f"Динамика популяции ({model})",
            metadata={"model": model, "steps": steps},
        )

    # --- Работа с CSV ---

    def save_csv(self, path: str, result: SimulationResult) -> None:
        FileManager.save_csv(path, result.times, result.values)

    def load_csv(self, path: str) -> SimulationResult:
        times, values = FileManager.load_csv(path)
        return SimulationResult(
            times=times,
            values=values,
            title="Загруженные данные",
        )

    # --- Построение графика ---

    def render_single(self, ax, result: SimulationResult, style_key: str) -> None:
        """
        Простая отрисовка одного ряда через Приспособленец.
        """
        self._prepare_axes(ax, title=result.title)
        flyweight = self._style_factory.get_style(style_key)
        flyweight.render(ax, result.times, result.values, label=result.title)
        ax.legend(loc="best")
        ax.grid(True)

    def render_series(self, ax, series_list: List[PlotSeries], title: str) -> None:
        """
        Отрисовка нескольких рядов. Все ряды с одинаковым style_key
        используют ОДИН И ТОТ ЖЕ объект PlotStyleFlyweight из пула.
        """
        self._prepare_axes(ax, title=title)
        for series in series_list:
            flyweight = self._style_factory.get_style(series.style_key)
            flyweight.render(ax, series.times, series.values, label=series.label)
        ax.legend(loc="best")
        ax.grid(True)

    @staticmethod
    def _prepare_axes(ax, title: str) -> None:
        ax.clear()
        ax.set_xlabel("Время t")
        ax.set_ylabel("Численность N")
        ax.set_title(title)

    # --- Диагностика пула легковесов ---

    @property
    def style_factory(self) -> PlotStyleFactory:
        return self._style_factory

    def pool_info(self) -> str:
        return (
            f"Пул стилей: {self._style_factory.pool_size()} "
            f"объектов {self._style_factory.pool_keys()}"
        )