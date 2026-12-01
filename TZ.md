# Техническое задание на проект: «Вело-Прогноз» (BikeCast)

## 1. Цель проекта

Сервис планирования велопоездок, который помогает городскому велосипедисту выбрать **безопасное и комфортное время выезда** на конкретном маршруте.

Проблема: человек знает маршрут, но не понимает, стоит ли ехать сегодня вечером — будет ли ветер в лицо, дождь, жара, и сколько времени и сил реально уйдёт с учётом рельефа. Сервис хранит маршруты с профилем высот, получает почасовой прогноз погоды для каждой точки маршрута, считает **индекс комфортности (0–100)**, **оценку времени в пути** и **калорий**, и показывает ближайшие 48 часов в виде графика и таблицы лучших окон для выезда.

Главная функция (одна): **«подобрать лучшее время выезда на выбранном маршруте на основе рельефа и прогноза погоды»**.

## 2. Роли пользователей

| Роль | Возможности |
|---|---|
| Гость | Просмотр списка и карточек публичных маршрутов, графиков профиля высот и комфортности, сводной аналитики. Создание плана поездки недоступно. |
| Зарегистрированный пользователь | Всё, что гость + создание/редактирование/удаление своих маршрутов, создание планов поездок, личный кабинет с профилем райдера (вес, уровень подготовки, допустимый ветер), страница «Мои планы» с агрегированной статистикой. |
| Администратор (staff) | Полный доступ через Django Admin, регистрация/редактирование всех сущностей, принудительное обновление прогноза (кнопка на карточке маршрута), управление пользователями. |

Регистрация — стандартная Django-аутентификация (email не обязателен), с обязательным заполнением профиля райдера при первом создании плана.

## 3. Схема данных (6 кастомных моделей)

Все модели в приложении `routes` (`routes/models.py`). Связи — только осмысленные, «мусорных» таблиц ради количества быть не должно.

### 3.1 `BikeType` — тип велосипеда
- `name` — `CharField(max_length=50, unique=True)` (городской, гравийный, шоссейный, горный)
- `slug` — `SlugField(unique=True)`
- `Meta`: `ordering = ['name']`, `verbose_name` по-русски
- `__str__` → `name`

### 3.2 `Route` — маршрут
- `name` — `CharField(max_length=120)`
- `city` — `CharField(max_length=80, db_index=True)`
- `description` — `TextField(blank=True)`
- `distance_km` — `DecimalField(max_digits=5, decimal_places=1)`, валидатор `MinValueValidator(0.5)`
- `elevation_gain_m` — `PositiveIntegerField(default=0)`
- `bike_types` — `ManyToManyField(BikeType, related_name='routes', blank=True)`
- `created_by` — `ForeignKey(settings.AUTH_USER_MODEL, on_delete=SET_NULL, null=True, blank=True, related_name='routes')`
- `is_public` — `BooleanField(default=True)`
- `difficulty` — `CharField(max_length=10, choices=DIFFICULTY_CHOICES)` — вычисляется в `save()`, в форме не редактируется
- `created_at` / `updated_at` — `DateTimeField(auto_now_add=True)` / `auto_now=True`
- `Meta`: `ordering = ['city', 'name']`, индексы по `city` и `difficulty`
- Методы: `difficulty_index` (property, см. §5.3), `__str__` → `f'{city}: {name}'`

### 3.3 `RoutePoint` — точка трека
- `route` — `ForeignKey(Route, on_delete=CASCADE, related_name='points')`
- `order` — `PositiveSmallIntegerField()`
- `latitude` / `longitude` — `DecimalField(max_digits=9, decimal_places=6)` с валидаторами диапазонов (-90..90 / -180..180)
- `elevation_m` — `IntegerField(default=0)`
- `Meta`: `ordering = ['route', 'order']`, `unique_together = ('route', 'order')`
- `__str__` → `f'{route.name} #{order}'`

### 3.4 `WeatherSnapshot` — снимок прогноза
- `route` — `ForeignKey(Route, on_delete=CASCADE, related_name='weather')`
- `forecast_time` — `DateTimeField(db_index=True)` (локальное время, `timezone.aware`)
- `temperature_c` — `DecimalField(max_digits=4, decimal_places=1)`
- `wind_speed_kmh` — `DecimalField(max_digits=4, decimal_places=1)`
- `precipitation_mm` — `DecimalField(max_digits=4, decimal_places=1)`
- `humidity` — `SmallIntegerField()` (0–100)
- `cloud_cover` — `SmallIntegerField()` (0–100, default 0)
- `weather_code` — `SmallIntegerField(null=True, blank=True)` (WMO-код)
- `comfort_score` — `DecimalField(max_digits=4, decimal_places=1)` (считается в `save()` через сервис)
- `fetched_at` — `DateTimeField(auto_now_add=True)`
- `Meta`: `ordering = ['forecast_time']`, `unique_together = ('route', 'forecast_time')`, индекс `(route, forecast_time)`
- `clean()` проверяет диапазоны (влажность/облачность 0–100, ветер ≥ 0, осадки ≥ 0)
- `comfort_label` (property) → «отлично / хорошо / приемлемо / плохо» по порогам 80/60/40

### 3.5 `RiderProfile` — профиль райдера
- `user` — `OneToOneField(settings.AUTH_USER_MODEL, on_delete=CASCADE, related_name='rider_profile')`
- `weight_kg` — `DecimalField(max_digits=5, decimal_places=1)`, валидаторы 30–200
- `fitness_level` — `CharField(choices=[('low','Низкий'),('medium','Средний'),('high','Высокий')], default='medium')`
- `max_wind_kmh` — `PositiveSmallIntegerField(default=25)`, валидаторы 5–80
- `created_at` — `auto_now_add`
- `__str__` → `f'Профиль {user.username}'`

### 3.6 `RidePlan` — план поездки
- `user` — `ForeignKey(settings.AUTH_USER_MODEL, on_delete=CASCADE, related_name='ride_plans')`
- `route` — `ForeignKey(Route, on_delete=CASCADE, related_name='plans')`
- `planned_at` — `DateTimeField()`
- `target_pace_kmh` — `DecimalField(max_digits=4, decimal_places=1)`, валидаторы 8–35
- `status` — `CharField(choices=[('planned','Запланирована'),('done','Выполнена'),('cancelled','Отменена')], default='planned')`
- `estimated_duration_min` — `PositiveIntegerField(editable=False)`
- `estimated_calories` — `PositiveIntegerField(editable=False)`
- `comfort_score` — `DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, editable=False)`
- `note` — `TextField(blank=True)`
- `created_at` — `auto_now_add`
- `Meta`: `ordering = ['-planned_at']`, индекс `(user, status)`
- `save()` при создании рассчитывает длительность/калории/комфорт через сервисы (см. §5), значения из формы не принимаются.

## 4. Ключевой функционал (User Stories)

1. **Каталог маршрутов.** Гость открывает главную страницу, видит карточки публичных маршрутов, фильтрует по городу, сложности и типу велосипеда, сортирует по дистанции/набору высоты. Фильтры — через GET-параметры, состояние сохраняется в URL.
2. **Карточка маршрута.** Пользователь видит описание, характеристики, профиль высот (SVG-график по `RoutePoint`), таблицу точек, и график комфортности на ближайшие 48 часов с отметкой «лучшее окно».
3. **План поездки.** Авторизованный пользователь указывает маршрут, дату/время, целевой темп и сохраняет план; сервис сразу показывает расчётное время, калории и комфортность в выбранный момент.
4. **Мои планы.** Пользователь видит список своих планов с фильтром по статусу и сводкой: суммарные километры, суммарное время, средний комфорт, количество выполненных поездок.
5. **Аналитика.** Любой посетитель открывает дашборд: сравнение городов (количество маршрутов, средняя дистанция, средний набор высоты), распределение маршрутов по сложности, топ-5 маршрутов по средней комфортности за 48 часов, зависимость расчётного времени от набора высоты.
6. **Администрирование.** Администратор управляет маршрутами, точками, типами велосипедов, планами и профилями через админку, обновляет прогноз кнопкой/командой.

## 5. Расчётная логика (реализовать точно по формулам)

Вся логика — в модуле сервисов, **не** во views и **не** в шаблонах.

### 5.1 Индекс комфортности (0–100)
```
score = 100
score -= 6 * abs(temperature_c - 20)                     # комфортная температура 20 °C
score -= 5 * max(0, wind_speed_kmh - 10)                 # ветер свыше 10 км/ч
score -= 15 * precipitation_mm                           # осадки, мм/ч
score -= 0.5 * max(0, humidity - 60)                     # влажность свыше 60 %
score -= 0.2 * max(0, cloud_cover - 80)                  # сплошная облачность
score = round(max(0.0, min(100.0, score)), 1)
```
Пороги: `>= 80` — отлично, `>= 60` — хорошо, `>= 40` — приемлемо, иначе — плохо.

### 5.2 Время в пути
```
minutes = distance_km / target_pace_kmh * 60 + elevation_gain_m * 0.06
estimated_duration_min = round(minutes)
```

### 5.3 Сложность маршрута
```
index = distance_km + elevation_gain_m / 10
easy: index < 20;  medium: 20 <= index <= 50;  hard: index > 50
```
Пересчитывается в `Route.save()` при каждом сохранении.

### 5.4 Калории
```
MET = 4.0 при pace < 12; 6.8 при 12 <= pace < 16; 8.0 при 16 <= pace < 20;
      10.0 при 20 <= pace < 25; 12.0 при pace >= 25
hours = estimated_duration_min / 60
kcal = MET * weight_kg * hours + 0.5 * elevation_gain_m
estimated_calories = round(kcal)
```
Вес берётся из `RiderProfile`; если профиля нет — создать его с весом 75 кг и уровнем `medium` перед расчётом.

### 5.5 Комфортность плана
`RidePlan.comfort_score` — `comfort_score` ближайшего `WeatherSnapshot` маршрута к `planned_at` (в пределах ±3 часов). Если прогноза нет — `None` и плашка «нет прогноза».

### 5.6 Лучшее окно выезда
Среди снимков на ближайшие 48 часов выбрать снимок с максимальным `comfort_score`. При равенстве — более ранний.

## 6. Внешние интеграции и аналитика

### 6.1 Внешний API (обязательно)
Провайдер — **Open-Meteo**, без API-ключа, два эндпоинта:

1. **Почасовой прогноз:**
```
GET https://api.open-meteo.com/v1/forecast
    ?latitude={lat}&longitude={lon}
    &hourly=temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,cloud_cover,weather_code
    &forecast_days=3&timezone=auto
```
2. **Высоты точек трека** (до 100 координат за запрос, батчинг по 100):
```
GET https://api.open-meteo.com/v1/elevation?latitude={lat1,lat2,...}&longitude={lon1,lon2,...}
→ {"elevation": [120.0, 118.4, ...]}
```

Требования к клиенту (`routes/services/weather.py`):
- `requests.get(..., timeout=10)`, `headers={'User-Agent': 'BikeCast/1.0'}`;
- 2 повтора с паузой 1 с при сетевой ошибке/5xx;
- ошибки оборачиваются в `WeatherServiceError` (свой класс исключения);
- разбор ответа — в `WeatherSnapshot` через `update_or_create(route=..., forecast_time=...)`;
- повторный вызов обновляет существующие снимки, а не дублирует их;
- **никогда не падать из-за недоступности сети**: команда/вьюха ловит `WeatherServiceError`, пишет сообщение в `messages`/stderr, сайт продолжает работать на сохранённых данных.

### 6.2 Аналитика (обязательно, Pandas)
Модуль `routes/services/analytics.py`, все функции возвращают `pandas.DataFrame`, без побочных эффектов:
- `city_summary()` — по городам: количество маршрутов, средняя/максимальная дистанция, средний набор высоты, средняя сложность (`index`), сортировка по количеству маршрутов убыв.;
- `difficulty_distribution()` — количество и доля маршрутов по сложности;
- `top_comfort_routes(limit=5)` — средний комфорт по маршрутам за 48 часов, только маршруты с ≥ 24 снимками;
- `duration_vs_elevation()` — таблица `distance_km`, `elevation_gain_m`, `estimated_duration_min` (для скорости 15 км/ч) и коэффициент корреляции Пирсона;
- `plan_stats(user)` — по планам пользователя: сумма км, сумма минут, средний комфорт, число планов по статусам.

### 6.3 Визуализация (обязательно, Matplotlib)
Модуль `routes/services/charts.py`, backend `Agg`, отдача — **inline SVG** (`FigureCanvasSVG` → `HttpResponse(content_type='image/svg+xml')`), файлы на диск не пишутся:
- профиль высот маршрута (линия по `RoutePoint`);
- график комфортности на 48 часов (линия + подсветка лучшего окна);
- столбчатая диаграмма распределения сложности;
- горизонтальная диаграмма «средний комфорт по маршрутам» (топ-5).

Графики обязательно вставляются в шаблоны тегом `<img src="{% url ... %}">`.

## 7. Маршруты URL

| URL | View | Доступ |
|---|---|---|
| `/` | `RouteListView` (фильтры: `city`, `difficulty`, `bike_type`, `sort`) | все |
| `/routes/<pk>/` | `RouteDetailView` | все |
| `/routes/new/` | `RouteCreateView` | login |
| `/routes/<pk>/edit/` | `RouteUpdateView` (только автор или staff) | login |
| `/routes/<pk>/delete/` | `RouteDeleteView` | автор или staff |
| `/routes/<pk>/refresh/` | `refresh_weather` (POST) | staff |
| `/routes/<pk>/chart/elevation.svg` | `elevation_chart` | все |
| `/routes/<pk>/chart/comfort.svg` | `comfort_chart` | все |
| `/plans/` | `RidePlanListView` | login |
| `/plans/new/?route=<pk>` | `RidePlanCreateView` | login |
| `/plans/<pk>/edit/` | `RidePlanUpdateView` | владелец |
| `/plans/<pk>/delete/` | `RidePlanDeleteView` | владелец |
| `/analytics/` | `analytics_dashboard` | все |
| `/accounts/register/`, `/accounts/login/`, `/accounts/logout/` | стандартные + `RegisterView` | все |
| `/profile/` | `RiderProfileUpdateView` | login |
| `/admin/` | Django Admin | staff |

## 8. Формы и валидация

Все данные из `request.POST` — **только** через формы. Обязательный набор:
- `RouteForm(ModelForm)` — все поля маршрута, кроме `difficulty`, `created_by`, `created_at`, `updated_at`; `bike_types` — `CheckboxSelectMultiple`; в `clean()`: `distance_km >= 0.5`, `elevation_gain_m <= 5000`.
- `RoutePointFormSet(inlineformset_factory)` — минимум 2 точки на маршрут, `order` уникален в пределах маршрута, широта/долгота в пределах региона маршрута (±5° от первой точки).
- `RidePlanForm(ModelForm)` — `planned_at` (виджет `datetime-local`), `target_pace_kmh`, `status`, `note`; `clean_planned_at()`: дата не в прошлом (допуск 5 минут); поле `route` предзаполняется из GET, скрытое.
- `RiderProfileForm(ModelForm)` — вес, уровень, допустимый ветер с валидацией диапазонов.
- `RegisterForm(UserCreationForm)` — username, пароль ×2; при сохранении создаётся `RiderProfile` с дефолтами.

Ошибки форм выводятся рядом с полями (`{{ field.errors }}`, `{{ form.non_field_errors }}`), при успехе — `messages.success` и редирект (PRG-паттерн).

## 9. Шаблоны и интерфейс

- `templates/base.html` с `{% block %}`-ами: `title`, `content`, `extra_js`; подключение **Bootstrap 5.3** через CDN, `viewport`-meta, адаптивная сетка (`container`, `row`, `col-12 col-md-6 col-lg-4`).
- Наследование обязательно: `{% extends 'base.html' %}` во всех страницах.
- Навигация: «Маршруты», «Аналитика», «Мои планы» (для авторизованных), «Войти/Регистрация», «Админка» (для staff).
- Карточки маршрутов: название, город, бейдж сложности (цвет: зелёный/жёлтый/красный), дистанция, набор высоты, расчётное время при 15 км/ч.
- Пустые состояния («Маршрутов пока нет», «У вас нет планов») и сообщения об ошибках — человеческим языком, без трейсбеков.
- Никакой бизнес-логики в шаблонах: только вывод значений и циклы. Расчёты — в моделях/сервисах/контексте.

## 10. Админка

Зарегистрировать **все** модели. Обязательно:
- `list_display`, `search_fields`, `list_filter` для `Route`, `WeatherSnapshot`, `RidePlan`, `RoutePoint`, `BikeType`, `RiderProfile`;
- `RoutePoint` — inline внутри `Route`;
- `RouteAdmin` — `readonly_fields = ('difficulty', 'created_at', 'updated_at')`, action «Пересчитать сложность»;
- `RidePlanAdmin` — `readonly_fields = ('estimated_duration_min', 'estimated_calories', 'comfort_score')`.

## 11. Тесты (минимум 12, `python manage.py test` должен проходить)

`routes/tests/` — разбить на `test_services.py`, `test_models.py`, `test_forms.py`, `test_views.py`, `test_commands.py`:
1. `comfort_score` при идеальной погоде (20 °C, 5 км/ч, 0 мм, 50 %, 0 %) → 100.0.
2. `comfort_score` при ливне и ветре 40 км/ч → 0.0 (зажим снизу).
3. `comfort_score` не выходит за границы 0..100 на крайних значениях.
4. `estimate_duration` учитывает набор высоты (100 м → +6 мин).
5. `estimate_calories` учитывает вес и MET по темпу.
6. `difficulty` вычисляется в `Route.save()` на трёх граничных значениях.
7. `RoutePoint` не допускает дубликат `order` в одном маршруте.
8. `WeatherSnapshot` не допускает дубликат `(route, forecast_time)`.
9. `RouteForm` отклоняет дистанцию < 0.5 км.
10. `RidePlanForm` отклоняет дату в прошлом и темп вне 8–35.
11. Аноним на `/plans/` получает редирект на логин.
12. `RouteDetailView` возвращает 200 и содержит имя маршрута.
13. `refresh_weather` с `unittest.mock.patch('requests.get')` создаёт снимки и не дублирует их при повторе.
14. `seed_demo` создаёт 12 маршрутов, ≥ 2 точек на маршрут и 48 снимков на маршрут.

## 12. Наполнение базы (обязательно 10–15 записей)

Management-команда `python manage.py seed_demo` создаёт детерминированные данные **без обращения к сети** (из bundled JSON `routes/data/demo_seed.json`, генерация допускается кодом с фиксированным `random.seed(42)`):

- 4 типа велосипедов: городской, гравийный, шоссейный, горный;
- 12 маршрутов (таблица ниже), у каждого 8–20 точек трека с правдоподобным профилем высот;
- по 48 почасовых снимков погоды на маршрут (правдоподобные значения, комфорт считается формулой);
- 2 демо-пользователя (`demo_rider`, `demo_admin` — staff) с профилями и 4–5 планами.

| # | Город | Маршрут | Дистанция, км | Набор, м |
|---|---|---|---|---|
| 1 | Москва | Парк Горького — Воробьёвы горы | 12.4 | 95 |
| 2 | Москва | Сокольники — Лосиный Остров | 18.7 | 60 |
| 3 | Москва | Набережная Москвы-реки | 24.5 | 140 |
| 4 | Москва | Измайловский лес | 9.8 | 45 |
| 5 | Санкт-Петербург | Петроградка — Крестовский остров | 8.6 | 25 |
| 6 | Санкт-Петербург | Дамба — Кронштадт | 32.4 | 30 |
| 7 | Санкт-Петербург | Парголово — Сосновка | 16.2 | 210 |
| 8 | Санкт-Петербург | Центр — Пулковские высоты | 34.0 | 320 |
| 9 | Казань | Набережная Казанки | 11.3 | 70 |
| 10 | Казань | Лебяжье — Боровое Матюшино | 27.8 | 260 |
| 11 | Казань | Горкинско-Ометьевский лес | 7.5 | 35 |
| 12 | Казань | Кремль — Кировский район | 14.6 | 85 |

Команда идемпотентна: повторный запуск не создаёт дубликатов (`get_or_create`/`update_or_create`).

Вторая команда — `python manage.py refresh_weather [--route ID | --all]` — тянет реальный прогноз из Open-Meteo. На free-хостинге PythonAnywhere исходящие запросы ограничены whitelist, поэтому команда обязана корректно сообщать об ошибке, а сайт — работать на данных из `seed_demo`.

## 13. Конфигурация, безопасность, зависимости

**Структура репозитория** (в корне — рядом с `manage.py`):
```
manage.py
requirements.txt
.gitignore
README.md
TZ.md
.env.example
config/            # settings.py, urls.py, wsgi.py, asgi.py
routes/            # models, views, forms, admin, urls, services/, tests/, management/commands/, templates/, data/
templates/         # base.html, partials/
static/            # css/, img/
docs/screenshots/  # скриншоты для README
```
Проект Django — `config`, приложение — `routes`.

**Настройки** (`config/settings.py`):
- `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` — из окружения через `python-dotenv`;
- `ALLOWED_HOSTS` по умолчанию: `['127.0.0.1', 'localhost']`;
- `DEBUG` по умолчанию `False`, для локальной разработки — `DEBUG=True` в `.env`;
- `STATIC_ROOT = BASE_DIR / 'staticfiles'`, `STATICFILES_DIRS = [BASE_DIR / 'static']`;
- `LANGUAGE_CODE = 'ru-ru'`, `TIME_ZONE = 'Europe/Moscow'`, `USE_TZ = True`;
- `LOGIN_REDIRECT_URL = '/plans/'`, `LOGOUT_REDIRECT_URL = '/'`, `LOGIN_URL = '/accounts/login/'`;
- `DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'`.

**Зависимости** (`requirements.txt`, точные версии):
```
Django==4.2.*
requests==2.32.*
pandas==2.2.*
matplotlib==3.8.*
python-dotenv==1.0.*
```
(Допустимы патч-версии, минорные — фиксировать; Python 3.10+.)

**Запрещено:** хранить `SECRET_KEY`, пароли и токены в коде; коммитить `venv/`, `.venv/`, `db.sqlite3`, `__pycache__/`, `.idea/`, `.vscode/`, `.env`, `staticfiles/`, `*.log`. `.gitignore` — по шаблону из материалов курса плюс `staticfiles/`.

**Качество кода:** PEP8, имена осмысленные, без `print()`, без закомментированного кода, без дублирования; `views.py` — тонкие (≤ 40 строк на функцию/класс), логика в `services/`.

## 14. Критерии приёмки (Definition of Done)

- [ ] `pip install -r requirements.txt` на чистом venv → `python manage.py migrate` → `python manage.py seed_demo` → `python manage.py runserver` работает без правок.
- [ ] `python manage.py test` — все тесты зелёные (≥ 12).
- [ ] Все 6 моделей связаны, миграции в репозитории, `makemigrations --check` не находит изменений.
- [ ] 12 маршрутов, 12 профилей точек (8–20 на маршрут), 576 снимков погоды в БД после `seed_demo`.
- [ ] Работают: фильтры каталога, карточка с двумя SVG-графиками, создание/редактирование маршрута с точками, создание плана с расчётом, «Мои планы» с агрегатами, дашборд аналитики с 4 графиками/таблицами.
- [ ] Формы: невалидные данные дают сообщения у полей, валидные — редирект + `messages`.
- [ ] Админка: все модели зарегистрированы, `list_display`/`search_fields` заполнены.
- [ ] `DEBUG=False` + `ALLOWED_HOSTS` из env; статика отдаётся после `collectstatic`.
- [ ] `README.md`: описание, стек с версиями, 3 скриншота, установка, ссылка на деплой.
- [ ] `TZ.md` в корне, раздел «Изменения в ходе реализации» заполнен (даже если изменений нет — явно указать).
- [ ] История Git: ≥ 10 коммитов на английском с осмысленными сообщениями, без «fix», «update», «123».

## 15. План коммитов (рекомендуемый порядок)

1. `chore: bootstrap Django project with config and routes app`
2. `docs: add technical specification`
3. `feat: add domain models and migrations`
4. `feat: register models in admin`
5. `feat: add demo data seeding command`
6. `feat: integrate Open-Meteo forecast and elevation services`
7. `feat: add analytics services with pandas`
8. `feat: add svg charts with matplotlib`
9. `feat: add route catalog and detail pages`
10. `feat: add route create and edit forms with points formset`
11. `feat: add ride planning flow and my plans page`
12. `feat: add analytics dashboard`
13. `feat: add authentication and rider profile`
14. `test: cover services, models, forms and views`
15. `docs: add readme with setup guide and screenshots`
16. `chore: prepare production settings and static files`

## 16. Изменения в ходе реализации

- Публикация выполняется отдельно. В README указан локальный адрес и описана
  настройка WSGI и статики для хостинга. Подтверждённого публичного URL пока нет.
- Для получения высот добавлен флаг `--elevation` команды `refresh_weather`.
- Регистрация создаёт профиль с настройками по умолчанию. При попытке создать
  план из аккаунта без профиля сервис открывает форму профиля и затем возвращает
  пользователя к планированию. Модель при прямом создании плана сохраняет
  предусмотренную ТЗ подстановку профиля с весом 75 кг.
- У снимков появился признак `is_demo`, чтобы повторный `seed_demo`
  продлевал демопрогноз без дублей и сохранял реальные снимки. Старые
  снимки без признака источника при миграции сохраняются.
- `refresh_weather --elevation` обновляет набор высоты как сумму подъёмов
  между соседними точками. Сложность пересчитывается при сохранении маршрута.
- Если будущих снимков нет, карточка маршрута показывает сохранённый
  демопрогноз, перенесённый на текущие сутки, с плашкой «демо-прогноз».
  Реальные снимки всегда имеют приоритет; фолбэк работает только на чтение
  и не записывает данные в БД.
- Таблица лучших окон дополнена влажностью и облачностью: это все величины,
  из которых складывается индекс комфортности.
