# Отчёт по лабораторной работе №7

**Тема:** Поведенческие паттерны: Команда (Command), Итератор (Iterator)  
**Вариант 14:** «Моделирование популяции»  
**Направление подготовки:** 09.03.04 Программная инженерия  
**Студент:** _ФИО_  
**Группа:** _номер_  

---

## 1. Цель работы

Реализовать решение задачи «Моделирование популяции» (вариант 14) с
использованием поведенческих паттернов проектирования **«Команда»** и
**«Итератор / Индикатор»**, подтвердить факт их реализации диаграммами
классов.

---

## 2. Постановка задачи

Базовое приложение `population_app` выполняет операции напрямую из
обработчиков кнопок GUI:

- расчёт модели;
- сохранение и загрузка CSV;
- очистка таблицы и графика.

Отсутствуют:

- возможность отменить (undo) или повторить (redo) операцию;
- единый объект-запрос, который можно логировать, хранить в истории,
  расширять;
- удобный способ обходить точки результата в разных направлениях
  (прямом / обратном) без раскрытия внутреннего устройства данных.

В рамках ЛР7 требуется:

1. Применить **Команду** для инкапсуляции операций в объекты и
   реализовать историю команд с undo/redo.
2. Применить **Итератор** для обхода точек результата и истории
   расчётов без раскрытия внутреннего устройства коллекции.

---

## 3. Обоснование применения паттернов

### 3.1. Команда (Command)

**Проблема.** Если обработчики кнопок напрямую вызывают методы
получателя, невозможно централизованно:

- отменять и повторять операции;
- хранить историю действий;
- добавлять логирование или транзакционность;
- передавать операции как объекты (например, в очередь).

**Решение.** Введены:

- `Command` — абстрактный класс с методами `execute()` и `undo()`;
- конкретные команды:
  - `CalculateCommand` — расчёт модели;
  - `SaveCsvCommand` — сохранение результата;
  - `LoadCsvCommand` — загрузка из CSV;
  - `ClearCommand` — очистка;
  - `StatisticsCommand` — получение статистики через итератор;
- `SimulationReceiver` — получатель, выполняющий реальные операции;
- `CommandInvoker` — инициатор, который выполняет команды, хранит
  стек отмены и стек повтора.

Команды, изменяющие состояние, перед выполнением сохраняют снимок
состояния получателя (`snapshot`) и при `undo()` восстанавливают его.

### 3.2. Итератор (Iterator)

**Проблема.** Коллекция результатов и точки результата имеют разное
внутреннее устройство. Если GUI или команда статистики будут напрямую
индексировать списки `times` и `values`, клиентский код окажется
жёстко связан с представлением данных. Также нужен обратный обход и
фильтрация без изменения самой коллекции.

**Решение.** Введены:

- `SimulationResultCollection` — агрегат, умеющий создавать итераторы;
- `PointsIterator` — итератор точек `(t, N)` с поддержкой прямого /
  обратного обхода и фильтрации по предикату;
- `ResultsHistoryIterator` — итератор по истории расчётов.

GUI заполняет таблицу через `PointsIterator`, а `StatisticsCommand`
обходит точки также через итератор.

---

## 4. Структура проекта

```text
Паттерны проектирования/
├── LB7/
│   ├── patterns/
│   │   └── behavioral.py
│   ├── lab7_gui.py
│   ├── main.py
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

### 5.1. Команда

![alt text](image.png)

### 5.2. Итератор

![alt text](image-1.png)

### 5.3. Совместная работа в GUI

![alt text](image-2.png)

---

## 6. Ключевые фрагменты исходного кода

### 6.1. Команда (`LB7/patterns/behavioral.py`)

```python
class Command(ABC):
    undoable: bool = True

    def __init__(self, receiver: SimulationReceiver):
        self.receiver = receiver
        self._snapshot = None

    def _save_state(self):
        self._snapshot = self.receiver.snapshot()

    def _restore_state(self):
        if self._snapshot is not None:
            self.receiver.restore(self._snapshot)

    @abstractmethod
    def execute(self): ...

    @abstractmethod
    def undo(self) -> None: ...


class CalculateCommand(Command):
    def __init__(self, receiver, N0, r, K, dt, steps, model):
        super().__init__(receiver)
        self.N0, self.r, self.K = N0, r, K
        self.dt, self.steps, self.model = dt, steps, model

    def execute(self) -> SimulationResult:
        self._save_state()
        return self.receiver.calculate(
            N0=self.N0, r=self.r, K=self.K,
            dt=self.dt, steps=self.steps, model=self.model
        )

    def undo(self) -> None:
        self._restore_state()
```

### 6.2. Инициатор команд (`LB7/patterns/behavioral.py`)

```python
class CommandInvoker:
    def __init__(self, receiver: SimulationReceiver):
        self.receiver = receiver
        self._undo_stack: List[Command] = []
        self._redo_stack: List[Command] = []

    def execute(self, command: Command):
        result = command.execute()
        if getattr(command, "undoable", True):
            self._undo_stack.append(command)
            self._redo_stack.clear()
        return result

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        cmd = self._undo_stack.pop()
        cmd.undo()
        self._redo_stack.append(cmd)
        return True
```

### 6.3. Итератор (`LB7/patterns/behavioral.py`)

```python
class PointsIterator(Iterator[Point]):
    def __init__(self, result, reverse=False, predicate=None):
        points = [Point(t=t, N=n)
                  for t, n in zip(result.times, result.values)]
        if predicate is not None:
            points = [p for p in points if predicate(p)]
        if reverse:
            points.reverse()
        self._points = points
        self._index = 0

    def __iter__(self):
        return self

    def __next__(self) -> Point:
        if self._index >= len(self._points):
            raise StopIteration
        point = self._points[self._index]
        self._index += 1
        return point
```

### 6.4. Использование в GUI (`LB7/lab7_gui.py`)

```python
def _fill_table_via_iterator(self, result: SimulationResult):
    self.tree.delete(*self.tree.get_children())
    iterator = self.receiver.collection.create_point_iterator(
        result, reverse=bool(self.reverse_var.get())
    )
    for point in iterator:
        self.tree.insert("", tk.END,
                         values=(f"{point.t:.3f}", f"{point.N:.3f}"))

def on_calculate(self):
    N0, r, K, dt, steps = self._read_params()
    command = CalculateCommand(
        receiver=self.receiver,
        N0=N0, r=r, K=K, dt=dt, steps=steps,
        model=self.model_var.get(),
    )
    self.invoker.execute(command)
    self._sync_from_receiver()
```

---

## 7. Результат работы

При запуске `python main.py` из каталога `LB7`:

1. В левой панели появляются:
   - кнопки «Отменить (Undo)», «Повторить (Redo)»,
     «Статистика через Итератор»;
   - флажок «Обратный обход точек»;
   - строка состояния итератора: направление обхода и число точек.
2. При нажатии «Рассчитать»:
   - создаётся `CalculateCommand`;
   - `CommandInvoker` выполняет её и помещает в стек отмены;
   - результат сохраняется в `SimulationReceiver`, таблица заполняется
     через `PointsIterator`.
3. При нажатии «Отменить (Undo)»:
   - последняя команда отменяется;
   - состояние получателя восстанавливается из снимка;
   - таблица и график синхронизируются.
4. При нажатии «Повторить (Redo)» — отменённая команда выполняется снова.
5. Флажок «Обратный обход точек» переключает направление обхода
   `PointsIterator`, таблица перестраивается в обратном порядке.
6. Кнопка «Статистика через Итератор» выполняет `StatisticsCommand`,
   которая обходит точки через `PointsIterator` и выводит
   `min/max/avg/final`.
7. Сохранение и загрузка CSV также выполняются через команды
   (`SaveCsvCommand`, `LoadCsvCommand`).

---

## 8. Выводы

В ходе лабораторной работы №7 реализованы поведенческие паттерны
**Команда** и **Итератор**:

- **Команда** позволила инкапсулировать операции приложения в объекты,
  централизовать их выполнение в `CommandInvoker` и реализовать
  историю с отменой и повтором (`undo` / `redo`). Получатель
  `SimulationReceiver` выполняет реальные операции, а команды хранят
  снимки состояния для отмены.
- **Итератор** отделил обход точек результата и истории расчётов от
  внутреннего представления коллекции. `PointsIterator` поддерживает
  прямой/обратный обход и фильтрацию, `ResultsHistoryIterator` —
  обход истории. GUI и команда статистики используют итераторы, не
  обращаясь к спискам напрямую.

Оба паттерна соответствуют варианту 14 («Моделирование популяции»),
подтверждены диаграммами классов и демонстрируют практическую ценность
поведенческих паттернов при развитии приложения.
