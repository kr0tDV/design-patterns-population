# Отчёт по лабораторной работе №6

**Тема:** Структурные паттерны: Заместитель (Proxy)  
**Вариант 14:** «Моделирование популяции»  
**Направление подготовки:** 09.03.04 Программная инженерия  
**Студент:** _ФИО_  
**Группа:** _номер_  

---

## 1. Цель работы

Реализовать решение задачи «Моделирование популяции» (вариант 14) с
использованием структурного паттерна проектирования **«Заместитель»
(Proxy)**, подтвердить факт его реализации диаграммой классов.

---

## 2. Постановка задачи

Базовое приложение `population_app` выполняет расчёт модели популяции
при каждом нажатии «Рассчитать». При повторных расчётах с одинаковыми
параметрами (типичная ситуация при исследовании модели — подборе
коэффициентов и сравнении графиков) вычисления выполняются заново.
Кроме того, при большом числе шагов `steps` расчёт может занимать
заметное время, и было бы полезно ограничить слишком тяжёлые запросы.

В рамках ЛР6 требуется применить паттерн **Заместитель**, который:

1. **Лениво создаёт** реальный объект расчёта только при первом
   реальном вычислении (виртуальный заместитель).
2. **Кэширует результаты** по ключу параметров `(N0, r, K, dt, steps, model)`.
3. **Защищает** систему от слишком тяжёлых расчётов (ограничение
   `steps > max_steps`, пока пользователь не разрешит тяжёлый режим).
4. **Ведёт статистику** обращений, чтобы наглядно показать работу
   заместителя.

---

## 3. Обоснование применения паттерна

### Заместитель (Proxy)

**Проблема.** В базовом приложении GUI напрямую создаёт `PopulationModel`
и вызывает `calculate(steps)`. Это приводит к:

- повторным вычислениям при неизменных параметрах;
- отсутствию контроля над «тяжёлыми» запросами;
- невозможности прозрачно добавить кэширование и логирование, не
  изменяя ни GUI, ни `PopulationModel`.

**Решение.** Введены:

- `SimulationSubject` — общий интерфейс с методом `calculate(...)` и
  `stats()`;
- `RealSimulationSubject` — реальный субъект, оборачивающий
  `PopulationModel`;
- `SimulationProxy` — заместитель, реализующий `SimulationSubject`,
  содержащий ссылку на `RealSimulationSubject` (создаваемую лениво),
  кэш результатов и защиту от тяжёлых расчётов.

GUI работает только с `SimulationSubject`, не зная, получен ли результат
из реального вычисления или из кэша.

**Выгода:**
- повторный расчёт с теми же параметрами мгновенный;
- тяжёлые расчёты можно заблокировать;
- реальный объект не создаётся до первого реального запроса;
- статистика работы заместителя видна пользователю.

---

## 4. Структура проекта

```text
Паттерны проектирования/
├── LB6/
│   ├── patterns/
│   │   └── structural.py
│   ├── lab6_gui.py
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

## 5. Диаграмма классов

### 5.1. Заместитель

![alt text](image.png)

### 5.2. Совместная работа в GUI

![alt text](image-1.png)

---

## 6. Ключевые фрагменты исходного кода

### 6.1. Интерфейс и реальный субъект (`LB6/patterns/structural.py`)

```python
class SimulationSubject(ABC):
    @abstractmethod
    def calculate(self, N0, r, K, dt, steps, model="logistic") -> SimulationResult: ...

    @abstractmethod
    def stats(self) -> Dict[str, object]: ...


class RealSimulationSubject(SimulationSubject):
    def calculate(self, N0, r, K, dt, steps, model="logistic"):
        pop_model = PopulationModel(N0=N0, r=r, K=K, dt=dt, model=model)
        return SimulationResult(
            times=pop_model.time_axis(steps),
            values=pop_model.calculate(steps),
            model=model,
            steps=steps,
        )
```

### 6.2. Заместитель (`LB6/patterns/structural.py`)

```python
class SimulationProxy(SimulationSubject):
    def __init__(self, max_steps=500, allow_heavy=False):
        self.max_steps = max_steps
        self.allow_heavy = allow_heavy
        self._real_subject = None
        self._cache = {}
        self._requests_count = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._blocked_count = 0

    def _ensure_real_subject(self) -> RealSimulationSubject:
        if self._real_subject is None:
            self._real_subject = RealSimulationSubject()
        return self._real_subject

    def calculate(self, N0, r, K, dt, steps, model="logistic"):
        self._requests_count += 1

        if steps > self.max_steps and not self.allow_heavy:
            self._blocked_count += 1
            raise ValidationError("Заместитель заблокировал тяжёлый расчёт")

        key = self._make_key(N0, r, K, dt, steps, model)
        if key in self._cache:
            self._cache_hits += 1
            cached = self._cache[key]
            return SimulationResult(
                times=list(cached.times),
                values=list(cached.values),
                model=cached.model,
                steps=cached.steps,
                metadata={**cached.metadata, "served_by": "Proxy (cache hit)"},
            )

        self._cache_misses += 1
        real = self._ensure_real_subject()
        result = real.calculate(N0, r, K, dt, steps, model)
        result.metadata["served_by"] = "Proxy (real calculation)"
        self._cache[key] = SimulationResult(
            times=list(result.times),
            values=list(result.values),
            model=result.model,
            steps=result.steps,
            metadata=dict(result.metadata),
        )
        return result
```

### 6.3. Использование в GUI (`LB6/lab6_gui.py`)

```python
class Lab6App(App):
    def __init__(self):
        self.proxy: SimulationSubject = SimulationProxy(max_steps=500)
        super().__init__()

    def on_calculate(self):
        N0, r, K, dt, steps = self._read_params()
        result = self.proxy.calculate(N0, r, K, dt, steps, self.model_var.get())
        ...
```

---

## 7. Результат работы

При запуске `python main.py` из каталога `LB6`:

1. При первом запуске реальный субъект ещё не создан
   (`real_subject: False` в статистике).
2. После нажатия «Рассчитать»:
   - создаётся `RealSimulationSubject`;
   - выполняется реальный расчёт (`misses = 1`, `hits = 0`);
   - результат отображается в таблице и на графике, в заголовке
     указывается `served_by: Proxy (real calculation)`.
3. Повторное нажатие «Рассчитать» с теми же параметрами:
   - реальный расчёт не выполняется;
   - значение берётся из кэша (`hits = 1`, `misses = 1`);
   - заголовок содержит `served_by: Proxy (cache hit)`.
4. Изменение любого параметра (например, `r` или `steps`):
   - приводит к промаху кэша и новому реальному расчёту
     (`misses` увеличивается).
5. Если задать `steps > 500` без снятия защиты:
   - Proxy блокирует расчёт и выводит сообщение об ошибке;
   - счётчик `blocked` увеличивается.
6. Кнопка «Очистить кэш Proxy» сбрасывает кэш (размер становится 0).
7. Кнопка «Разрешить тяжёлые расчёты» снимает защиту Proxy.

---

## 8. Выводы

В ходе лабораторной работы №6 реализован структурный паттерн
**«Заместитель»**. Класс `SimulationProxy`:

- лениво инициализирует реальный субъект `RealSimulationSubject`;
- кэширует результаты по ключу параметров;
- блокирует чрезмерно тяжёлые вычисления;
- ведёт статистику обращений (запросы, hits/misses, блокировки).

GUI при этом работает исключительно с интерфейсом `SimulationSubject`
и не зависит от того, получен ли результат из реального расчёта или
из кэша. Это подтверждает корректное применение паттерна Proxy и
соответствует варианту 14 («Моделирование популяции»).