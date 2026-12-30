# Отчёт по лабораторной работе №1

**Тема:** Порождающие паттерны: Одиночка (Singleton), Строитель (Builder)  
**Вариант 14:** «Моделирование популяции»  
**Направление подготовки:** 09.03.04 Программная инженерия  
**Студент:** Шевченко Руслан Евгеньевич 
**Группа:** ПИЖ-б-о-23-2

---

## 1. Цель работы

Реализовать приложение «Моделирование популяции» с применением порождающих
паттернов проектирования «Одиночка» (Singleton) и «Строитель» (Builder),
подтвердить факт их реализации диаграммами классов.

---

## 2. Постановка задачи

Согласно варианту 14, приложение моделирует динамику численности популяции
(логистическая или экспоненциальная модель), выводит результаты в таблицу и
на график, сохраняет и загружает CSV, валидирует входные параметры.

В лабораторной работе №1 требуется интегрировать в приложение паттерны
Singleton и Builder без нарушения работы базового приложения
(`population_app`).

---

## 3. Обоснование применения паттернов

### 3.1. Одиночка (Singleton)

**Проблема.** Значения по умолчанию для параметров модели (`N0`, `r`, `K`,
`dt`, `steps`, `model`) нужны и при инициализации интерфейса, и при создании
модели. Хранение их в разных местах привело бы к дублированию и
рассинхронизации.

**Решение.** Класс `SimulationConfigSingleton` гарантирует существование
единственного экземпляра конфигурации и предоставляет глобальную точку
доступа.

### 3.2. Строитель (Builder)

**Проблема.** `PopulationModel` создаётся из пяти параметров, часть из которых
имеет значения по умолчанию. Прямой вызов конструктора с длинным списком
аргументов снижает читаемость кода.

**Решение.** Класс `PopulationModelBuilder` реализует пошаговую сборку
объекта с fluent-интерфейсом. Метод `reset()` заполняет строитель значениями
из Singleton, демонстрируя совместную работу паттернов.

---

## 4. Структура проекта

```text
Паттерны проектирования/
├── LB1/
│   ├── patterns/
│   │   └── creational.py
│   ├── lab1_gui.py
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

### 5.1. Одиночка

![alt text](image.png)

### 5.2. Строитель

![alt text](image-1.png)

### 5.3. Совместная работа

![alt text](image-2.png)

---

## 6. Ключевые фрагменты исходного кода

### 6.1. Singleton (`LB1/patterns/creational.py`)

```python
class SimulationConfigSingleton:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._defaults = {
                "N0": 10.0, "r": 0.3, "K": 1000.0,
                "dt": 1.0, "model": "logistic", "steps": 50,
            }
        return cls._instance

    def get(self, key, default=None):
        return self._defaults.get(key, default)

    def set(self, key, value):
        self._defaults[key] = value
```

### 6.2. Builder (`LB1/patterns/creational.py`)

```python
class PopulationModelBuilder:
    def __init__(self):
        self.reset()

    def reset(self):
        cfg = SimulationConfigSingleton()
        self._N0 = float(cfg.get("N0", 10.0))
        self._r = float(cfg.get("r", 0.3))
        self._K = float(cfg.get("K", 1000.0))
        self._dt = float(cfg.get("dt", 1.0))
        self._model = str(cfg.get("model", "logistic"))
        return self

    def set_N0(self, value): self._N0 = value; return self
    def set_r(self, value): self._r = value; return self
    def set_K(self, value): self._K = value; return self
    def set_dt(self, value): self._dt = value; return self
    def set_model(self, value): self._model = value; return self

    def build(self):
        return PopulationModel(self._N0, self._r, self._K, self._dt, self._model)
```

### 6.3. Интеграция в GUI (`LB1/lab1_gui.py`)

```python
def on_calculate(self):
    try:
        N0, r, K, dt, steps = self._read_params()
        model = (
            PopulationModelBuilder()
            .set_N0(N0).set_r(r).set_K(K).set_dt(dt)
            .set_model(self.model_var.get())
            .build()
        )
        values = model.calculate(steps)
        times = model.time_axis(steps)
    except ValidationError as e:
        messagebox.showerror("Ошибка валидации", str(e))
        return

    cfg = SimulationConfigSingleton()
    cfg.set("N0", N0); cfg.set("r", r); cfg.set("K", K)
    cfg.set("dt", dt); cfg.set("steps", steps)
    cfg.set("model", self.model_var.get())
    ...
```

---

## 7. Результат работы

При запуске `python main.py` из каталога `LB1`:

1. Поля ввода заполняются значениями по умолчанию из Singleton.
2. При нажатии «Рассчитать» модель собирается через Builder и выполняется расчёт.
3. Таблица и график обновляются.
4. Введённые пользователем параметры сохраняются в Singleton и используются
   при следующем запуске приложения.

---

## 8. Выводы

В ходе работы реализованы паттерны Singleton и Builder. Паттерн Singleton
обеспечил единое хранение параметров по умолчанию, а Builder — пошаговую и
читаемую сборку объекта модели. Совместное использование паттернов позволило
интегрировать их в существующее приложение без изменения базовых классов
`population_app`.
