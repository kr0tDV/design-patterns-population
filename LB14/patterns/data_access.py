from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from population_model import PopulationModel, ValidationError


# =====================================================================
# Доменная модель
# =====================================================================


@dataclass
class SimulationRun:
    """
    Доменный объект «запуск моделирования».

    Не знает о SQL/SQLite: используется и Repository + Data Mapper,
    и Active Record (через композицию/наследование в отдельном классе).
    """

    id: Optional[int]
    name: str
    N0: float
    r: float
    K: float
    dt: float
    steps: int
    model: str
    times: List[float] = field(default_factory=list)
    values: List[float] = field(default_factory=list)

    def compute(self) -> None:
        """Выполняет расчёт через PopulationModel и заполняет times/values."""
        pop = PopulationModel(
            N0=self.N0, r=self.r, K=self.K, dt=self.dt, model=self.model
        )
        self.values = pop.calculate(self.steps)
        self.times = pop.time_axis(self.steps)

    def to_params_dict(self) -> Dict[str, Any]:
        return {
            "N0": self.N0,
            "r": self.r,
            "K": self.K,
            "dt": self.dt,
            "steps": self.steps,
            "model": self.model,
        }


# =====================================================================
# Подключение к БД и инициализация схемы
# =====================================================================


class Database:
    """Обёртка над sqlite3 с созданием таблицы simulation_runs."""

    def __init__(self, path: str = ":memory:") -> None:
        self.path = path
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self.connection.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS simulation_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                N0 REAL NOT NULL,
                r REAL NOT NULL,
                K REAL NOT NULL,
                dt REAL NOT NULL,
                steps INTEGER NOT NULL,
                model TEXT NOT NULL,
                times_json TEXT NOT NULL,
                values_json TEXT NOT NULL
            )
            """
        )
        self.connection.commit()

    def close(self) -> None:
        self.connection.close()


# =====================================================================
# 1. DATA MAPPER
# =====================================================================


class SimulationRunMapper:
    """
    Data Mapper — преобразует строки таблицы simulation_runs в доменные
    объекты SimulationRun и обратно.

    Ни SimulationRun, ни Repository не содержат SQL-кода: вся
    трансляция «БД ↔ объект» сосредоточена здесь.
    """

    def __init__(self, db: Database) -> None:
        self.db = db

    # --- Row -> Domain ---

    @staticmethod
    def _row_to_domain(row: sqlite3.Row) -> SimulationRun:
        return SimulationRun(
            id=row["id"],
            name=row["name"],
            N0=float(row["N0"]),
            r=float(row["r"]),
            K=float(row["K"]),
            dt=float(row["dt"]),
            steps=int(row["steps"]),
            model=str(row["model"]),
            times=json.loads(row["times_json"]),
            values=json.loads(row["values_json"]),
        )

    # --- Domain -> params (для SQL) ---

    @staticmethod
    def _domain_to_sql_params(run: SimulationRun) -> Tuple:
        return (
            run.name,
            run.N0,
            run.r,
            run.K,
            run.dt,
            run.steps,
            run.model,
            json.dumps(run.times),
            json.dumps(run.values),
        )

    # --- CRUD через Data Mapper ---

    def insert(self, run: SimulationRun) -> int:
        params = self._domain_to_sql_params(run)
        cur = self.db.connection.cursor()
        cur.execute(
            """
            INSERT INTO simulation_runs
                (name, N0, r, K, dt, steps, model, times_json, values_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            params,
        )
        self.db.connection.commit()
        run.id = cur.lastrowid
        return run.id

    def update(self, run: SimulationRun) -> None:
        if run.id is None:
            raise ValidationError("Нельзя обновить запись без id")
        params = self._domain_to_sql_params(run) + (run.id,)
        cur = self.db.connection.cursor()
        cur.execute(
            """
            UPDATE simulation_runs
               SET name=?, N0=?, r=?, K=?, dt=?, steps=?,
                   model=?, times_json=?, values_json=?
             WHERE id=?
            """,
            params,
        )
        self.db.connection.commit()

    def delete(self, run_id: int) -> None:
        cur = self.db.connection.cursor()
        cur.execute("DELETE FROM simulation_runs WHERE id=?", (run_id,))
        self.db.connection.commit()

    def find_by_id(self, run_id: int) -> Optional[SimulationRun]:
        cur = self.db.connection.cursor()
        cur.execute("SELECT * FROM simulation_runs WHERE id=?", (run_id,))
        row = cur.fetchone()
        return self._row_to_domain(row) if row is not None else None

    def find_all(self) -> List[SimulationRun]:
        cur = self.db.connection.cursor()
        cur.execute("SELECT * FROM simulation_runs ORDER BY id")
        return [self._row_to_domain(row) for row in cur.fetchall()]


# =====================================================================
# 2. REPOSITORY
# =====================================================================


class SimulationRepository:
    """
    Repository — посредник между слоем бизнес-логики и слоем данных.

    Предоставляет коллекционный интерфейс для SimulationRun и
    скрывает подробности SQL/Data Mapper.
    """

    def __init__(self, mapper: SimulationRunMapper) -> None:
        self._mapper = mapper

    def add(self, run: SimulationRun) -> int:
        if run.id is not None:
            raise ValidationError("Объект уже сохранён (id уже задан)")
        return self._mapper.insert(run)

    def get(self, run_id: int) -> Optional[SimulationRun]:
        return self._mapper.find_by_id(run_id)

    def list_all(self) -> List[SimulationRun]:
        return self._mapper.find_all()

    def update(self, run: SimulationRun) -> None:
        self._mapper.update(run)

    def remove(self, run_id: int) -> None:
        self._mapper.delete(run_id)

    def count(self) -> int:
        cur = self._mapper.db.connection.cursor()
        cur.execute("SELECT COUNT(*) AS cnt FROM simulation_runs")
        return int(cur.fetchone()["cnt"])


# =====================================================================
# 3. ACTIVE RECORD
# =====================================================================


class ActiveRecordRun:
    """
    Active Record — объект содержит и данные, и методы работы с БД.

    Отличается от пары Data Mapper + Repository тем, что CRUD-методы
    (save, delete, find) находятся прямо в классе сущности.
    """

    _db: Optional[Database] = None

    def __init__(
        self,
        db: Database,
        id: Optional[int],
        name: str,
        N0: float,
        r: float,
        K: float,
        dt: float,
        steps: int,
        model: str,
        times: Optional[List[float]] = None,
        values: Optional[List[float]] = None,
    ) -> None:
        self.db = db
        self.id = id
        self.name = name
        self.N0 = N0
        self.r = r
        self.K = K
        self.dt = dt
        self.steps = steps
        self.model = model
        self.times = times or []
        self.values = values or []

    def compute(self) -> None:
        pop = PopulationModel(
            N0=self.N0, r=self.r, K=self.K, dt=self.dt, model=self.model
        )
        self.values = pop.calculate(self.steps)
        self.times = pop.time_axis(self.steps)

    # --- CRUD прямо в Active Record ---

    def save(self) -> int:
        cur = self.db.connection.cursor()
        if self.id is None:
            cur.execute(
                """
                INSERT INTO simulation_runs
                    (name, N0, r, K, dt, steps, model, times_json, values_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    self.name, self.N0, self.r, self.K, self.dt,
                    self.steps, self.model,
                    json.dumps(self.times), json.dumps(self.values),
                ),
            )
            self.db.connection.commit()
            self.id = cur.lastrowid
        else:
            cur.execute(
                """
                UPDATE simulation_runs
                   SET name=?, N0=?, r=?, K=?, dt=?, steps=?,
                       model=?, times_json=?, values_json=?
                 WHERE id=?
                """,
                (
                    self.name, self.N0, self.r, self.K, self.dt,
                    self.steps, self.model,
                    json.dumps(self.times), json.dumps(self.values),
                    self.id,
                ),
            )
            self.db.connection.commit()
        return self.id

    def delete(self) -> None:
        if self.id is not None:
            self.db.connection.cursor().execute(
                "DELETE FROM simulation_runs WHERE id=?", (self.id,)
            )
            self.db.connection.commit()
            self.id = None

    @classmethod
    def find(cls, db: Database, run_id: int) -> Optional["ActiveRecordRun"]:
        cur = db.connection.cursor()
        cur.execute("SELECT * FROM simulation_runs WHERE id=?", (run_id,))
        row = cur.fetchone()
        if row is None:
            return None
        return cls(
            db=db,
            id=row["id"],
            name=row["name"],
            N0=row["N0"],
            r=row["r"],
            K=row["K"],
            dt=row["dt"],
            steps=row["steps"],
            model=row["model"],
            times=json.loads(row["times_json"]),
            values=json.loads(row["values_json"]),
        )

    @classmethod
    def all(cls, db: Database) -> List["ActiveRecordRun"]:
        cur = db.connection.cursor()
        cur.execute("SELECT * FROM simulation_runs ORDER BY id")
        return [
            cls(
                db=db,
                id=row["id"],
                name=row["name"],
                N0=row["N0"],
                r=row["r"],
                K=row["K"],
                dt=row["dt"],
                steps=row["steps"],
                model=row["model"],
                times=json.loads(row["times_json"]),
                values=json.loads(row["values_json"]),
            )
            for row in cur.fetchall()
        ]


# =====================================================================
# 4. UNIT OF WORK
# =====================================================================


class UnitOfWork:
    """
    Единица работы (Unit of Work) — отслеживает изменения доменных
    объектов (новые, изменённые, удалённые) в рамках одной
    бизнес-транзакции и сохраняет их одним пакетом.

    Использует Repository + Data Mapper для записи изменений.
    """

    def __init__(self, repository: SimulationRepository) -> None:
        self.repository = repository
        self._new: List[SimulationRun] = []
        self._dirty: List[SimulationRun] = []
        self._removed: Set[int] = set()

    # --- Регистрация изменений ---

    def register_new(self, run: SimulationRun) -> None:
        if run not in self._new:
            self._new.append(run)

    def register_dirty(self, run: SimulationRun) -> None:
        if run.id is None:
            raise ValidationError("Новый объект нужно регистрировать через register_new")
        if run not in self._dirty:
            self._dirty.append(run)

    def register_removed(self, run_id: int) -> None:
        self._removed.add(run_id)

    # --- Информация о состоянии ---

    def pending_summary(self) -> Dict[str, int]:
        return {
            "new": len(self._new),
            "dirty": len(self._dirty),
            "removed": len(self._removed),
        }

    def has_pending(self) -> bool:
        return bool(self._new or self._dirty or self._removed)

    # --- Commit / Rollback ---

    def commit(self) -> Dict[str, int]:
        summary = self.pending_summary()
        conn = self.repository._mapper.db.connection
        try:
            conn.execute("BEGIN")
            # Сначала удаления
            for run_id in self._removed:
                cur = conn.cursor()
                cur.execute("DELETE FROM simulation_runs WHERE id=?", (run_id,))

            # Затем новые записи
            mapper = self.repository._mapper
            for run in self._new:
                params = mapper._domain_to_sql_params(run)
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO simulation_runs
                        (name, N0, r, K, dt, steps, model, times_json, values_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    params,
                )
                run.id = cur.lastrowid

            # Затем обновления
            for run in self._dirty:
                if run.id is None:
                    continue
                params = mapper._domain_to_sql_params(run) + (run.id,)
                cur = conn.cursor()
                cur.execute(
                    """
                    UPDATE simulation_runs
                       SET name=?, N0=?, r=?, K=?, dt=?, steps=?,
                           model=?, times_json=?, values_json=?
                     WHERE id=?
                    """,
                    params,
                )
            conn.commit()
        except Exception:
            conn.rollback()
            raise

        # Очистка после успешного коммита
        self._new.clear()
        self._dirty.clear()
        self._removed.clear()
        return summary

    def rollback(self) -> Dict[str, int]:
        summary = self.pending_summary()
        self._new.clear()
        self._dirty.clear()
        self._removed.clear()
        return summary