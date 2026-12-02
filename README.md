# BikeCast · Вело-Прогноз

Сервис помогает выбрать время выезда на веломаршрут. На карточке видны
профиль высот, почасовой комфорт и лучшие окна на 48 часов. В личном кабинете
можно создавать маршруты и планы с оценкой времени в пути и расхода калорий.

**Ссылка на рабочий проект:** https://aloesc.pythonanywhere.com

## Стек

| Компонент | Версия |
| --- | --- |
| Python | 3.10+ (проверено на 3.11) |
| Django | 4.2 |
| Requests | 2.32 |
| Pandas | 2.2 |
| Matplotlib | 3.8 |
| python-dotenv | 1.0 |
| Bootstrap | 5.3 |
| База данных | SQLite |

## Локальный запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -c 'from django.core.management.utils import get_random_secret_key; from pathlib import Path; p = Path(".env"); p.write_text(p.read_text().replace("SECRET_KEY=", "SECRET_KEY=" + get_random_secret_key(), 1).replace("DEBUG=False", "DEBUG=True", 1))'
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

[Открыть локальный BikeCast](http://127.0.0.1:8000/). Гость увидит 12 публичных
маршрутов, профили высот и 576 почасовых снимков. Для входа в демо-аккаунты
задайте свои пароли в `BIKECAST_DEMO_RIDER_PASSWORD` и
`BIKECAST_DEMO_ADMIN_PASSWORD` в `.env` перед запуском `seed_demo`.
Для отдельного администратора используйте `python manage.py createsuperuser`.

```bash
python manage.py refresh_weather --route 1
python manage.py refresh_weather --all
python manage.py refresh_weather --route 1 --elevation
python manage.py test
python manage.py makemigrations --check
```

Прогноз рассчитывается по почасовым данным всех точек трека. Если Open-Meteo
временно недоступен, команда сообщает об ошибке, а ранее сохранённые снимки
остаются доступны. Перед показом выполните `python manage.py seed_demo`,
чтобы заполнить ближайшие 48 часов. Команда убирает истёкшие демоснимки и
сохраняет реальный прогноз, если он уже получен на тот же час. Для показа
полностью синтетических данных используйте отдельную чистую демо-БД.
Флаг `--elevation` пересчитывает суммарный подъём и сложность по высотам точек.

Если после `seed_demo` прошло больше двух суток и реальный прогноз не
загружался, карточка маршрута не остаётся пустой: сохранённые демочасы
переносятся на текущие сутки и помечаются плашкой «демо-прогноз» (на графике —
пунктиром). Это только отображение: база не меняется, реальные снимки всегда
имеют приоритет.

После обновления проекта выполните `migrate` перед `seed_demo`.
Снимки, записанные до добавления признака демопрогноза, сохраняются.

## Развёртывание

Проект размещён на PythonAnywhere: **https://aloesc.pythonanywhere.com**.
Для собственного развёртывания укажите
`config.wsgi.application` в WSGI-конфигурации и путь к виртуальному окружению.
Задайте собственный `SECRET_KEY`, `DEBUG=False`, внешний домен в
`ALLOWED_HOSTS` и `HTTPS_ONLY=True` для HTTPS. Выполните `migrate`,
`seed_demo` и `python manage.py collectstatic --noinput`. В настройках
хостинга сопоставьте URL `/static/` с абсолютным путём к каталогу
`staticfiles/`. Если хостинг ограничивает исходящие запросы, приложение
покажет сохранённые прогнозы.

## Скриншоты

![Каталог маршрутов](docs/screenshots/catalog.png)

![Карточка маршрута с прогнозом](docs/screenshots/route.png)

![Дашборд аналитики](docs/screenshots/analytics.png)
