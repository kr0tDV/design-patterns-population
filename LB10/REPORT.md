
# Отчёт по лабораторной работе №10

**Тема:** Поведенческие паттерны: Наблюдатель (Observer), Состояние (State)  
**Вариант 14:** «Моделирование популяции»  
**Направление подготовки:** 09.03.04 Программная инженерия  
**Студент:** _ФИО_  
**Группа:** _номер_  


---

## 1. Цель работы

Реализовать решение задачи «Моделирование популяции» (вариант 14) с
использованием поведенческих паттернов проектирования **«Наблюдатель»** и
**«Состояние»**, подтвердить факт их реализации диаграммами классов.

---

## 2. Постановка задачи

Базовое приложение `population_app` выполняет расчёт, обновляет таблицу и
график напрямую из обработчика кнопки `on_calculate`, а состояние
(«есть ли данные», «была ли ошибка») хранится неявно в полях GUI.

В рамках ЛР10 требуется:

1. Применить **Состояние (State)** для явного управления жизненным циклом
   моделирования: `Idle` → `Error` / `Computed` → `Idle`. От поведения
   состояния должна зависеть доступность операций сохранения и очистки.
2. Применить **Наблюдатель (Observer)** для развязки источника данных
   (`SimulationDataStore`) и представления (таблица, график, статус,
   журнал). При изменении состояния или результата источник уведомляет
   подписчиков, а каждый наблюдатель обновляет только свою часть UI.

---

## 3. Обоснование применения паттернов

### 3.1. Состояние (State)

**Проблема.** В приложении есть неявные режимы: «расчёт ещё не выполнялся»,
«произошла ошибка валидации», «результат успешно рассчитан». Без явного
паттерна состояние выражается булевыми флагами и проверками в каждом
обработчике (`if not self._values: ...`, `if has_error: ...`), что
приводит к дублированию логики и риску рассогласования.

**Решение.** Введены классы состояний:

- `IdleState` — исходное состояние; сохранение запрещено;
- `ErrorState` — ошибка параметров; сохранение запрещено, можно сбросить
  ошибку или повторить расчёт;
- `ComputedState` — успешный результат; разрешены сохранение и очистка.

Контекст `SimulationStateMachine` хранит текущее состояние и делегирует
ему выполнение операций. Переходы между состояниями выполняются методами
самих состояний (`handle_calculate`, `handle_save`, `handle_clear`).

### 3.2. Наблюдатель (Observer)

**Проблема.** После расчёта GUI должен одновременно обновить таблицу,
график, метку состояния и доступность кнопок. Если эти действия
размазаны по обработчикам, то при добавлении нового элемента
представления (например, журнала переходов) приходится менять код
каждого обработчика.

**Решение.**

- `SimulationDataStore` — источник данных (Subject), хранит
  `result`, `state_name`, `error`, флаги `can_save` / `can_clear`.
- Наблюдатели (`Observer`):
  - `StatusObserver` — обновляет метку состояния и включает/выключает
    кнопки;
  - `TableObserver` — перестраивает таблицу;
  - `PlotObserver` — перерисовывает график;
  - `LogObserver` — пишет строку в журнал переходов состояний.

При каждом изменении `SimulationStateMachine` синхронизирует хранилище
и вызывает `store.notify()`. Наблюдатели читают актуальные поля и
обновляют своё представление.

---

## 4. Структура проекта

```text
Паттерны проектирования/
├── LB10/
│   ├── patterns/
│   │   └── behavioral.py
│   ├── lab10_gui.py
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

### 5.1. Состояние (State)

![alt text](image.png)

### 5.2. Наблюдатель (Observer)

![alt text](image-1.png)

### 5.3. Совместная работа в GUI

![alt text](image-2.png)

---

## 6. Ключевые фрагменты исходного кода

### 6.1. Базовое состояние и конкретные состояния (`LB10/patterns/behavioral.py`)

```python
class SimulationState(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def description(self) -> str: ...

    def can_save(self) -> bool:
        return False

    def can_clear(self) -> bool:
        return False

    def handle_calculate(self, context, N0, r, K, dt, steps, model):
        raise NotImplementedError

    def handle_save(self, context, path):
        raise ValidationError("В текущем состоянии сохранение невозможно")

    def handle_clear(self, context):
        raise NotImplementedError


class ComputedState(SimulationState):
    @property
    def name(self) -> str:
        return "Computed"

    def can_save(self) -> bool:
        return True

    def can_clear(self) -> bool:
        return True

    def handle_save(self, context, path):
        result = context.store.result
        if result is None:
            raise ValidationError("Нет данных для сохранения")
        FileManager.save_csv(path, result.times, result.values)
        context.store.message = f"Сохранено: {path}"
```

### 6.2. Контекст (`LB10/patterns/behavioral.py`)

```python
class SimulationStateMachine:
    def __init__(self, store: SimulationDataStore):
        self.store = store
        self._state: SimulationState = IdleState()
        self._sync_store()

    def calculate(self, N0, r, K, dt, steps, model):
        try:
            result = self._state.handle_calculate(
                self, N0, r, K, dt, steps, model
            )
        except ValidationError as e:
            self.store.result = None
            self.store.error = str(e)
            self.transition_to(ErrorState())
            raise

        self.store.result = result
        self.store.error = ""
        self.transition_to(ComputedState())
        return result

    def transition_to(self, new_state: SimulationState):
        self._state = new_state
        self._sync_store()
        self.store.notify()
```

### 6.3. Наблюдатели (`LB10/lab10_gui.py`)

```python
class StatusObserver(Observer):
    def __init__(self, app: "Lab10App"):
        self.app = app

    def update(self, store: SimulationDataStore):
        self.app.state_var.set(
            f"Состояние: {store.state_name} — {store.state_description}"
        )
        self.app.error_var.set(f"Ошибка: {store.error}" if store.error else "")
        if self.app.btn_save is not None:
            self.app.btn_save.configure(
                state="normal" if store.can_save else "disabled"
            )
        if self.app.btn_clear is not None:
            self.app.btn_clear.configure(
                state="normal" if store.can_clear else "disabled"
            )


class PlotObserver(Observer):
    def __init__(self, app: "Lab10App"):
        self.app = app

    def update(self, store: SimulationDataStore):
        if store.result is None:
            self.app.ax.clear()
            self.app.canvas.draw()
            return
        PlotBuilder.build(
            self.app.ax,
            store.result.times,
            store.result.values,
            title=store.result.label,
        )
        self.app.canvas.draw()
```

---

## 7. Результат работы

При запуске `python main.py` из каталога `LB10`:

1. Сразу после запуска приложение находится в состоянии **Idle**:
   - метка состояния: «Ожидание расчёта»;
   - кнопки «Сохранить CSV» и «Очистить» недоступны;
   - в журнале состояний появляется запись `[Idle]`.
2. При вводе некорректных параметров (например, `N0 = -5`) и нажатии
   «Рассчитать»:
   - контекст переходит в **Error**;
   - метка состояния и поле ошибки обновляются через `StatusObserver`;
   - кнопка «Сохранить CSV» остаётся недоступной;
   - в журнал добавляется запись `[Error]`.
3. При корректных параметрах и нажатии «Рассчитать»:
   - контекст переходит в **Computed**;
   - `TableObserver` заполняет таблицу, `PlotObserver` рисует график;
   - кнопки «Сохранить CSV» и «Очистить» становятся доступны;
   - в журнале появляется запись `[Computed]`.
4. При нажатии «Очистить»:
   - контекст возвращается в **Idle**;
   - таблица и график очищаются наблюдателями;
   - кнопки сохранения/очистки блокируются.
5. При загрузке CSV контекст переходит в **Computed** с меткой загруженного
   файла.

---

## 8. Выводы

В ходе лабораторной работы №10 реализованы поведенческие паттерны
**Наблюдатель** и **Состояние**:

- **Состояние** сделало явным жизненный цикл моделирования
  (`Idle` / `Error` / `Computed`) и централизовало правила доступности
  операций сохранения и очистки. Логика переходов инкапсулирована в
  конкретных классах состояний.
- **Наблюдатель** развязал источник данных и элементы представления.
  `SimulationDataStore` уведомляет наблюдателей (`StatusObserver`,
  `TableObserver`, `PlotObserver`, `LogObserver`), и каждый из них
  обновляет только свою часть интерфейса. Добавление нового
  представления (например, экспорта в другой формат) не требует
  изменения машины состояний.

Оба паттерна соответствуют варианту 14 («Моделирование популяции»),
подтверждены диаграммами классов и демонстрируют практическую ценность
поведенческих паттернов при организации взаимодействия состояния и
представления.
