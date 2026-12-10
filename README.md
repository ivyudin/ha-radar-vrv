# Радар ВРВ для Home Assistant

Репозиторий: https://github.com/ivyudin/ha-radar-vrv

Кастомная интеграция, которая показывает воздушные угрозы и ленту событий с
[radar-vrv.ru](https://radar-vrv.ru/) в Home Assistant.

У сайта нет документированного API; интеграция использует те же запросы, что и
сама карта:

| Запрос | Что даёт |
| --- | --- |
| `GET /api/threats` | снимок: активные угрозы по регионам, ПВО, фиксации, отбои |
| `GET /api/region-events?region_key=<ключ>` | до 5 последних событий по региону |

Оба эндпоинта только читаются. Админские ручки (`/api/admin/*`) не используются.

## Установка

### Через HACS

1. HACS → ⋮ → *Custom repositories*.
2. Вставьте `https://github.com/ivyudin/ha-radar-vrv`, тип — **Integration**, нажмите *Add*.
3. Найдите «Radar VRV» в HACS и установите, затем перезапустите Home Assistant.

### Вручную

1. Скопируйте папку `custom_components/radar_vrv` целиком в `/config/custom_components/`
   на Home Assistant OS (через Samba, Studio Code Server, File editor или scp).
2. Перезапустите Home Assistant (Настройки → Система → Перезапуск).
3. Настройки → Устройства и службы → Добавить интеграцию → **Радар ВРВ**.
4. Введите ключи регионов через запятую и интервал опроса.

### Ключи регионов

Ключ — это транслит латиницей, как в адресах сайта:

```
omskaya_oblast
voronezhskaya_oblast
krasnodarskiy_kray
adygeya_respublika
```

Дефисы и подчёркивания равнозначны (`omskaya-oblast` → `omskaya_oblast`),
регистр не важен. Ключ проверяется при сохранении: неверный вызовет ошибку
«Неизвестный ключ региона». Названия регионов интеграция берёт из ответа API,
поэтому отдельный справочник не нужен.

## Сущности

На каждый регион создаётся отдельное устройство с именем региона (пример для
`omskaya_oblast`):

- `binary_sensor.omskaia_oblast_threat` — включён, пока регион есть в `/api/threats`.
  Атрибуты: `level`, `threat_type` (`uav`/`missile`), `since`, `latitude`,
  `longitude`, `color`, а также `last_event`, `last_event_time`, `feed_available`.
- `sensor.omskaia_oblast_last_event` — текст самого свежего события из ленты.
  Атрибуты: `text`, `event_time`, `source`.

Общее устройство «Радар ВРВ»:

- `sensor.radar_vrv_active_threats` — сколько регионов сейчас в статусе угрозы;
  атрибуты `updated`, `regions`, `by_type`, `by_level`, `pvo_events`.
- `sensor.radar_vrv_updated` — время последнего обновления данных на сайте
  (timestamp в UTC; `+00:00` — норма, HA хранит timestamp-сенсоры в UTC).

Идентификаторы строятся из английских ключей перевода и транслита региона:
`omskaya_oblast` → `omskaia_oblast`. Точные ID смотрите в
«Инструменты разработчика → Состояния» или через шаблон
`{{ integration_entities('radar_vrv') | list }}`.

Интервал опроса меняется в «Настроить» у записи интеграции (по умолчанию 60 с,
минимум 30 с). Изменение перезагружает интеграцию.

## Пример автоматизации

```yaml
automation:
  - alias: "Угроза БПЛА в Омской области"
    triggers:
      - trigger: state
        entity_id: binary_sensor.omskaia_oblast_threat
        to: "on"
    actions:
      - action: notify.notify
        data:
          message: >-
            Угроза ({{ state_attr('binary_sensor.omskaia_oblast_threat', 'threat_type') }})
            с {{ state_attr('binary_sensor.omskaia_oblast_threat', 'since') }}
```

ID сущностей зависят от названия устройства и локали; проверьте их в
«Инструменты разработчика → Состояния».

## Ограничения

- API неофициальный и может измениться без предупреждения. Парсер устроен
  терпимо: незнакомые поля игнорируются, сбой одного региона не ломает опрос
  остальных (остаётся последняя удачная лента).
- Координаты приходят не для всех угроз (`geometry: null`) — тогда атрибуты
  `latitude`/`longitude` пустые.
- Время на сайте московское и в не-ISO формате; интеграция приводит его к
  часовому поясу `Europe/Moscow`.
- Сайт отдаёт данные без CORS, поэтому опрос идёт с сервера Home Assistant.

## Разработка

```
custom_components/radar_vrv/
  __init__.py        загрузка платформ, перезагрузка по изменению настроек
  const.py           домен, URL, таймауты, лимиты
  parser.py          чистый разбор ответов (без зависимостей от HA)
  coordinator.py     опрос /api/threats и /api/region-events
  config_flow.py     мастер настройки и опции
  binary_sensor.py   датчик угрозы по региону
  sensor.py          лента по региону + сводные сенсоры
  manifest.json      манифест интеграции
  strings.json       тексты интерфейса (ru)
  translations/      ru.json, en.json
tests/
  test_parser.py     разбор ответов API
  test_entities.py   логика сущностей на заглушке координатора
```

Тесты: `python -m pytest tests -q`.
