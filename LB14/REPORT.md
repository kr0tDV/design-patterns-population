# Отчёт по лабораторной работе №14

**Тема:** Системные паттерны и работа с данными: Repository, Data Mapper, Active Record, Unit of Work  
**Вариант 14:** «Моделирование популяции»  
**Направление подготовки:** 09.03.04 Программная инженерия  
**Студент:** _ФИО_  
**Группа:** _номер_  

---

## 1. Цель работы

Реализовать решение задачи «Моделирование популяции» (вариант 14) с
применением системных паттернов работы с данными: **Repository**,
**Data Mapper**, **Active Record**, **Unit of Work**, подтвердить факт
их реализации диаграммами классов.

---

## 2. Постановка задачи

В базовом приложении `population_app` результаты расчётов сохраняются
только в CSV-файлы через `FileManager`. Отсутствует:

- единое хранилище сохранённых прогонов моделирования с метаданными
  (имя, параметры, результат);
- слой абстракции между доменной моделью и БД;
- механизм отложенных изменений с возможностью пакетного сохранения
  или отката (транзакции).

В рамках ЛР14 требуется:

1. Применить **Data Mapper** для преобразования строк таблицы
   `simulation_runs` в доменные объекты `SimulationRun` и обратно.
2. Применить **Repository** для предоставления коллекционного
   интерфейса к сохранённым прогонам.
3. Продемонстрировать **Active Record** как альтернативный подход:
   класс `ActiveRecordRun` хранит и данные, и методы `save/delete/find`.
4. Применить **Unit of Work** для накопления изменений (новые,
   изменённые, удалённые) и их атомарного сохранения в БД (commit)
   либо отмены (rollback).

В качестве БД используется встроенный `sqlite3`.

---

## 3. Обоснование применения паттернов

### 3.1. Data Mapper (`SimulationRunMapper`)

**Проблема.** Доменная модель `SimulationRun` должна оставаться
независимой от деталей хранения (SQL, JSON-сериализации списков
`times`/`values`). Прямое добавление SQL-кода в `SimulationRun`
нарушает принцип единственной ответственности и затрудняет замену БД.

**Решение.** Класс `SimulationRunMapper`:

- читает строки `sqlite3.Row` и строит `SimulationRun`, десериализуя
  JSON-массивы `times_json` / `values_json`;
- сериализует доменный объект обратно в параметры SQL-запроса;
- инкапсулирует `insert`, `update`, `delete`, `find_by_id`, `find_all`.

### 3.2. Repository (`SimulationRepository`)

**Проблема.** Бизнес-логике (и GUI) удобно работать с сохранёнными
прогонами как с коллекцией объектов, а не с SQL-запросами.

**Решение.** `SimulationRepository` предоставляет методы:

- `add(run)`, `get(run_id)`, `list_all()`, `update(run)`, `remove(id)`,
  `count()`;
- внутри делегирует вызовы `SimulationRunMapper`.

### 3.3. Active Record (`ActiveRecordRun`)

**Проблема.** В некоторых сценариях нужен простой подход без
разделения на слои: объект сам хранит и данные, и CRUD-методы.

**Решение.** Класс `ActiveRecordRun`:

- хранит поля `id`, `name`, `N0..model`, `times`, `values`;
- содержит методы `save()`, `delete()`, `find(db, id)`, `all(db)`;
- используется в GUI по кнопке «Active Record: сохранить сразу».

Таким образом, демонстрируется сравнение двух подходов: строгого
разделения (Data Mapper + Repository) и «толстой» сущности
(Active Record).

### 3.4. Unit of Work (`UnitOfWork`)

**Проблема.** При массовой работе с записями (добавление нескольких
прогонов, переименование, удаление) каждый отдельный вызов SQL
сразу коммитится. Это неудобно, если пользователь хочет:

- сначала «накопить» изменения и просмотреть их;
- затем применить их все разом (атомарно);
- либо отменить все незафиксированные изменения.

**Решение.** `UnitOfWork`:

- хранит списки новых (`_new`), изменённых (`_dirty`) и удалённых
  (`_removed`) объектов;
- методы `register_new`, `register_dirty`, `register_removed`;
- `commit()` выполняет удаления, вставки и обновления внутри одной
  SQL-транзакции (`BEGIN` / `COMMIT`, при ошибке — `ROLLBACK`);
- `rollback()` очищает списки без обращения к БД;
- `pending_summary()` возвращает счётчики для отображения в GUI.

---

## 4. Структура проекта

```text
Паттерны проектирования/
├── LB14/
│   ├── patterns/
│   │   └── data_access.py
│   ├── lab14_gui.py
│   ├── main.py
│   ├── lab14_population.sqlite3   (создаётся при запуске)
│   └── REPORT.md
└── population_app/
    ├── file_manager.py
    ├── gui.py
    ├── main.py
    ├── plot_builder.py
    └── population_model.py
```

---

## 5. Диаграммы классов

### 5.1. Data Mapper + Repository + Unit of Work

```mermaid
classDiagram
    class SimulationRun {
        +id: Optional~int~
        +name: str
        +N0: float
        +r: float
        +K: float
        +dt: float
        +steps: int
        +model: str
        +times: List~float~
        +values: List~float~
        +compute() None
        +to_params_dict() Dict
    }

    class Database {
        +path: str
        +connection: sqlite3.Connection
        -_init_schema() None
        +close() None
    }

    class SimulationRunMapper {
        +db: Database
        +insert(run) int
        +update(run) None
        +delete(run_id) None
        +find_by_id(run_id) SimulationRun
        +find_all() List~SimulationRun~
    }

    class SimulationRepository {
        -_mapper: SimulationRunMapper
        +add(run) int
        +get(run_id) SimulationRun
        +list_all() List~SimulationRun~
        +update(run) None
        +remove(run_id) None
        +count() int
    }

    class UnitOfWork {
        +repository: SimulationRepository
        -_new: List~SimulationRun~
        -_dirty: List~SimulationRun~
        -_removed: Set~int~
        +register_new(run) None
        +register_dirty(run) None
        +register_removed(run_id) None
        +pending_summary() Dict
        +has_pending() bool
        +commit() Dict
        +rollback() Dict
    }

    Database ..> SimulationRunMapper : передаётся
    SimulationRunMapper ..> SimulationRun : преобразует
    SimulationRepository o-- SimulationRunMapper
    UnitOfWork o-- SimulationRepository
    UnitOfWork ..> SimulationRun : отслеживает
```

### 5.2. Active Record

```mermaid
classDiagram
    class ActiveRecordRun {
        +db: Database
        +id: Optional~int~
        +name: str
        +N0: float
        +r: float
        +K: float
        +dt: float
        +steps: int
        +model: str
        +times: List~float~
        +values: List~float~
        +compute() None
        +save() int
        +delete() None
        +find(db, run_id)$ ActiveRecordRun
        +all(db)$ List~ActiveRecordRun~
    }

    class Database
    ActiveRecordRun --> Database : хранит ссылку
```

### 5.3. Совместная работа в GUI

```mermaid
classDiagram
    class Lab14App {
        +db: Database
        +mapper: SimulationRunMapper
        +repository: SimulationRepository
        +uow: UnitOfWork
        +on_calc_and_stage_uow() None
        +on_calc_and_save_active_record() None
        +on_commit_uow() None
        +on_rollback_uow() None
        +on_load_selected_repository() None
        +on_rename_selected_uow() None
        +on_delete_selected_uow() None
    }

    class SimulationRepository
    class UnitOfWork
    class ActiveRecordRun

    Lab14App o-- SimulationRepository
    Lab14App o-- UnitOfWork
    Lab14App ..> ActiveRecordRun : демонстрация
```

---

## 6. Ключевые фрагменты исходного кода

### 6.1. Data Mapper (`LB14/patterns/data_access.py`)

```python
class SimulationRunMapper:
    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def _row_to_domain(row: sqlite3.Row) -> SimulationRun:
        return SimulationRun(
            id=row["id"],
            name=row["name"],
            N0=float(row["N0"]), r=float(row["r"]),
            K=float(row["K"]), dt=float(row["dt"]),
            steps=int(row["steps"]), model=str(row["model"]),
            times=json.loads(row["times_json"]),
            values=json.loads(row["values_json"]),
        )

    def insert(self, run: SimulationRun) -> int:
        cur = self.db.connection.cursor()
        cur.execute(
            "INSERT INTO simulation_runs (...) VALUES (?, ...)",
            (...),
        )
        self.db.connection.commit()
        run.id = cur.lastrowid
        return run.id
```

### 6.2. Repository

```python
class SimulationRepository:
    def __init__(self, mapper: SimulationRunMapper):
        self._mapper = mapper

    def add(self, run: SimulationRun) -> int:
        return self._mapper.insert(run)

    def get(self, run_id: int) -> Optional[SimulationRun]:
        return self._mapper.find_by_id(run_id)

    def list_all(self) -> List[SimulationRun]:
        return self._mapper.find_all()

    def remove(self, run_id: int) -> None:
        self._mapper.delete(run_id)
```

### 6.3. Active Record

```python
class ActiveRecordRun:
    def save(self) -> int:
        cur = self.db.connection.cursor()
        if self.id is None:
            cur.execute("INSERT INTO simulation_runs ...", (...))
            self.id = cur.lastrowid
        else:
            cur.execute("UPDATE simulation_runs SET ... WHERE id=?", (...))
        self.db.connection.commit()
        return self.id

    def delete(self) -> None:
        if self.id is not None:
            self.db.connection.cursor().execute(
                "DELETE FROM simulation_runs WHERE id=?", (self.id,)
            )
            self.db.connection.commit()
            self.id = None
```

### 6.4. Unit of Work

```python
class UnitOfWork:
    def __init__(self, repository: SimulationRepository):
        self.repository = repository
        self._new: List[SimulationRun] = []
        self._dirty: List[SimulationRun] = []
        self._removed: Set[int] = set()

    def register_new(self, run: SimulationRun) -> None:
        self._new.append(run)

    def register_dirty(self, run: SimulationRun) -> None:
        self._dirty.append(run)

    def register_removed(self, run_id: int) -> None:
        self._removed.add(run_id)

    def commit(self) -> Dict[str, int]:
        conn = self.repository._mapper.db.connection
        conn.execute("BEGIN")
        try:
            for run_id in self._removed:
                conn.execute("DELETE FROM simulation_runs WHERE id=?", (run_id,))
            for run in self._new:
                conn.execute("INSERT INTO simulation_runs ...", (...))
            for run in self._dirty:
                conn.execute("UPDATE simulation_runs SET ... WHERE id=?", (...))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
```

---

## 7. Результат работы

При запуске `python main.py` из каталога `LB14`:

1. Создаётся SQLite-БД `lab14_population.sqlite3` с таблицей
   `simulation_runs`. В левой панели отображается список записей БД
   и счётчик UoW (`new`, `dirty`, `removed`).
2. При нажатии **«Рассчитать и добавить в UoW»**:
   - выполняется расчёт;
   - создаётся доменный объект `SimulationRun`;
   - `UnitOfWork.register_new(run)` помещает его в очередь новых;
   - в БД запись НЕ попадает до `commit`.
3. При нажатии **«Commit UoW»**:
   - все новые / изменённые / удалённые объекты применяются в одной
     транзакции (`BEGIN ... COMMIT`);
   - список БД обновляется, появляется сохранённая запись.
4. При нажатии **«Rollback UoW»** — незафиксированные изменения
   отбрасываются.
5. При нажатии **«Active Record: сохранить сразу»** создаётся
   `ActiveRecordRun`, выполняется расчёт и `record.save()` сразу
   записывает строку в БД (демонстрация альтернативного подхода).
6. Выбранная в списке запись:
   - загружается через `repository.get(id)` и отображается в полях,
     таблице и на графике;
   - может быть переименована через `uow.register_dirty(run)` с
     последующим `commit`;
   - может быть помечена на удаление через
     `uow.register_removed(run.id)` с последующим `commit`.

---

## 8. Выводы

В ходе лабораторной работы №14 реализованы четыре системных паттерна
работы с данными:

- **Data Mapper** изолировал трансляцию «БД ↔ доменный объект» от
  модели предметной области и репозитория.
- **Repository** предоставил коллекционный интерфейс к сохранённым
  прогонам моделирования, скрыв подробности SQL/SQLite.
- **Active Record** продемонстрировал альтернативный подход, когда
  сущность сама инкапсулирует CRUD-методы. Сравнение двух подходов
  показано на примере `ActiveRecordRun` vs `SimulationRun` +
  `SimulationRunMapper` + `SimulationRepository`.
- **Unit of Work** обеспечил отложенное пакетное сохранение изменений
  с возможностью отката, что особенно полезно при работе с
  несколькими записями в рамках одной бизнес-транзакции.

Все паттерны соответствуют варианту 14 («Моделирование популяции»),
подтверждены диаграммами классов и продемонстрированы через
интерактивный GUI.
