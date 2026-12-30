# Отчёт по лабораторной работе №5

**Тема:** Структурные паттерны: Фасад (Facade), Приспособленец / Легковес (Flyweight)  
**Вариант 14:** «Моделирование популяции»  
**Направление подготовки:** 09.03.04 Программная инженерия  
**Студент:** _ФИО_  
**Группа:** _номер_  

---

## 1. Цель работы

Реализовать решение задачи «Моделирование популяции» (вариант 14) с
использованием структурных паттернов проектирования **«Фасад»** и
**«Приспособленец (Легковес)»**, подтвердить факт их реализации
диаграммами классов.

---

## 2. Постановка задачи

Базовое приложение `population_app` содержит три независимые подсистемы:

- `PopulationModel` — валидация параметров и численный расчёт;
- `FileManager` — сохранение/загрузка CSV;
- `PlotBuilder` — построение графика.

GUI напрямую обращается к каждой из них. При добавлении новых
возможностей (например, сравнение нескольких моделей на одном графике)
код GUI усложняется, а стилевые параметры графиков дублируются для
каждого ряда.

В рамках ЛР5 требуется:

1. Ввести **Фасад** `SimulationFacade`, скрывающий работу с
   `PopulationModel`, `FileManager`, `PlotBuilder` за простым и
   стабильным интерфейсом.
2. Применить **Приспособленец (Легковес)** для хранения общих стилей
   отрисовки рядов (`PlotStyleFlyweight`) в едином пуле
   `PlotStyleFactory`, чтобы при отображении нескольких рядов данных
   стиль не дублировался в каждом ряду.

---

## 3. Обоснование применения паттернов

### 3.1. Фасад (Facade)

**Проблема.** GUI напрямую работает с тремя подсистемами:

- создаёт `PopulationModel`, вызывает `calculate` и `time_axis`;
- вызывает `FileManager.save_csv` / `load_csv`;
- вызывает `PlotBuilder.build`.

При изменении любой из подсистем (например, перехода с CSV на JSON или
изменения сигнатуры `PlotBuilder.build`) приходится править GUI. Кроме
того, логика валидации и связывания подсистем дублируется в разных
обработчиках кнопок.

**Решение.** Введён класс `SimulationFacade`, предоставляющий
клиенту (GUI) небольшой набор операций:

- `calculate(...) -> SimulationResult`;
- `save_csv(path, result)`;
- `load_csv(path) -> SimulationResult`;
- `render_single(ax, result, style_key)`;
- `render_series(ax, series_list, title)`.

GUI теперь взаимодействует только с фасадом и объектом
`SimulationResult`, не зная о деталях подсистем.

**Выгода:** уменьшение связанности, единая точка входа, упрощение
тестирования и замены подсистем.

### 3.2. Приспособленец / Легковес (Flyweight)

**Проблема.** При сравнении нескольких моделей на одном графике
(например, логистическая и экспоненциальная) для каждого ряда нужно
хранить стиль: цвет, маркер, тип линии, толщину. Если таких рядов
десятки (например, серии для разных возрастов/когорт), дублирование
стилей приводит к лишним объектам и риску рассогласования.

**Решение.** Введены:

- **Внутреннее состояние** — `PlotStyleFlyweight`: `color`, `marker`,
  `linestyle`, `linewidth`, `legend_prefix`. Объект неизменяемый и
  разделяется между всеми рядами одного стиля.
- **Внешнее состояние** — `PlotSeries` / аргументы метода
  `PlotStyleFlyweight.render`: конкретные `times`, `values`, `label`.
  Оно передаётся в метод отрисовки и не хранится в легковесе.
- **Фабрика пула** — `PlotStyleFactory.get_style(key)`: если стиль с
  данным ключом уже создан, возвращается тот же самый объект.

Таким образом, все ряды с `style_key="logistic"` используют один и тот
же экземпляр `PlotStyleFlyweight`, что гарантирует единообразие
оформления и экономит память.

---

## 4. Структура проекта

```text
Паттерны проектирования/
├── LB5/
│   ├── patterns/
│   │   └── structural.py
│   ├── lab5_gui.py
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

### 5.1. Фасад

![alt text](image.png)

### 5.2. Приспособленец (Легковес)

![alt text](image-1.png)

### 5.3. Совместная работа в GUI

![alt text](image-2.png)

---

## 6. Ключевые фрагменты исходного кода

### 6.1. Фасад (`LB5/patterns/structural.py`)

```python
class SimulationFacade:
    def __init__(self, style_factory: Optional[PlotStyleFactory] = None):
        self._style_factory = style_factory or PlotStyleFactory()

    def calculate(self, N0, r, K, dt, steps, model="logistic") -> SimulationResult:
        pop_model = PopulationModel(N0=N0, r=r, K=K, dt=dt, model=model)
        return SimulationResult(
            times=pop_model.time_axis(steps),
            values=pop_model.calculate(steps),
            title=f"Динамика популяции ({model})",
        )

    def save_csv(self, path: str, result: SimulationResult) -> None:
        FileManager.save_csv(path, result.times, result.values)

    def load_csv(self, path: str) -> SimulationResult:
        times, values = FileManager.load_csv(path)
        return SimulationResult(times=times, values=values)
```

### 6.2. Приспособленец (`LB5/patterns/structural.py`)

```python
class PlotStyleFlyweight:
    """Внутреннее (общее) состояние стиля ряда."""
    def __init__(self, key, color, marker, linestyle="-",
                 linewidth=1.5, legend_prefix=""):
        self.key = key
        self.color = color
        self.marker = marker
        self.linestyle = linestyle
        self.linewidth = linewidth
        self.legend_prefix = legend_prefix

    def render(self, ax, times, values, label=None) -> None:
        """Применяет стиль к внешним данным ряда."""
        ax.plot(times, values,
                color=self.color, marker=self.marker,
                linestyle=self.linestyle, linewidth=self.linewidth,
                label=label or self.key)


class PlotStyleFactory:
    """Пул легковесов: один экземпляр стиля на ключ."""
    def __init__(self):
        self._pool: Dict[str, PlotStyleFlyweight] = {}

    def get_style(self, key: str) -> PlotStyleFlyweight:
        if key not in self._pool:
            self._pool[key] = PlotStyleFlyweight(
                key=key, color=..., marker=..., ...
            )
        return self._pool[key]
```

### 6.3. Использование в GUI (`LB5/lab5_gui.py`)

```python
def on_calculate(self):
    N0, r, K, dt, steps = self._read_params()
    model = self.model_var.get()

    primary = self.facade.calculate(N0, r, K, dt, steps, model=model)
    self._times, self._values = primary.times, primary.values

    if self.render_mode.get() == "single":
        self.facade.render_single(self.ax, primary, style_key=model)
    else:
        opposite = "exponential" if model == "logistic" else "logistic"
        secondary = self.facade.calculate(N0, r, K, dt, steps, model=opposite)

        series = [
            PlotSeries(model, primary.times, primary.values, f"{model} (основная)"),
            PlotSeries(opposite, secondary.times, secondary.values,
                       f"{opposite} (сравнение)"),
        ]
        self.facade.render_series(self.ax, series, "Сравнение моделей")

    self.canvas.draw()
```

---

## 7. Результат работы

При запуске `python main.py` из каталога `LB5`:

1. В левой панели появляется выбор режима отрисовки:
   - «Один ряд (стиль по модели)»;
   - «Сравнение: выбранная + противоположная модель».
   Также отображается строка состояния пула легковесов:
   `Пул стилей: N объектов [...]`.
2. При нажатии «Рассчитать»:
   - фасад выполняет расчёт через `PopulationModel`;
   - в режиме «Сравнение» создаются два `PlotSeries` с разными
     `style_key` (`"logistic"` и `"exponential"`); фабрика
     `PlotStyleFactory` возвращает по одному общему легковесу на
     каждый ключ;
   - при повторном расчёте количество объектов в пуле не растёт —
     используются ранее созданные легковесы;
   - график отображается с двумя рядами, оформленными согласованно.
3. Кнопки «Сохранить CSV» / «Загрузить CSV» используют методы фасада
   `save_csv` / `load_csv`; GUI не обращается к `FileManager` напрямую.

---

## 8. Выводы

В ходе лабораторной работы №5 реализованы и интегрированы в приложение
два структурных паттерна:

- **Фасад** `SimulationFacade` объединил работу с тремя подсистемами
  (`PopulationModel`, `FileManager`, `PlotBuilder`) за простым
  интерфейсом, сократив связанность GUI с подсистемами и упростив
  дальнейшее развитие приложения.
- **Приспособленец (Легковес)** разделил состояние стилей графиков на
  внутреннее (`PlotStyleFlyweight`) и внешнее (`PlotSeries` / аргументы
  `render`). Пул `PlotStyleFactory` гарантирует, что для каждого
  `style_key` существует ровно один экземпляр стиля, что экономит
  память и обеспечивает единообразие оформления рядов.

Оба паттерна соответствуют варианту 14 («Моделирование популяции»),
подтверждены диаграммами классов и демонстрируют практическую ценность
структурных паттернов в архитектуре приложения.
```