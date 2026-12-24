# EXPIM — управленческая аналитика для Ozon и Wildberries

**[Открыть демоверсию](https://expim-production.up.railway.app/)**

Прототип показывает, сколько компания заработала за период и сколько денег осталось в товарных запасах. В «Обзоре» можно сравнить прибыль по товарам и площадкам, а затем открыть конкретную продажу и проверить себестоимость по закупочным партиям.

[Задание](request.pdf) · [Руководство](docs/guide.md) · [SQL, ответы на задание № 3 и результаты проверок](docs/delivery.md)

## Запуск в Docker

Один тег `122323/expim:latest` объединяет образы для x86-64 и ARM64. Docker выбирает подходящий вариант автоматически. На macOS и Windows используйте Docker Desktop в режиме Linux-контейнеров. На Linux для сборки под другую архитектуру потребуется эмуляция или отдельный узел сборки.

Для локальной сборки обеих версий включите хранилище образов containerd и выполните из корня репозитория:

```sh
docker buildx bake --load
docker image ls --tree 122323/expim:latest
docker run --rm --name expim -p 127.0.0.1:8000:8000 -v expim-data:/data 122323/expim:latest
```

В списке образов должны быть `linux/amd64` и `linux/arm64`. Для проверки каждой версии добавьте к `docker run` параметр `--platform linux/amd64` или `--platform linux/arm64` перед именем образа.

Откройте [приложение](http://127.0.0.1:8000) или [Swagger UI](http://127.0.0.1:8000/docs). При первом запуске сервер создаст таблицы и загрузит пример за декабрь 2026 года. Доступ к кабинетам маркетплейсов не нужен.

Для остановки нажмите Ctrl+C. Повторный запуск через `docker run` сохранит изменения в томе `expim-data` и пропустит уже загруженный пример. Для проверки с пустой базой замените в команде `-v expim-data:/data` на `-v expim-empty:/data -e EXPIM_DEMO=0`.

### Публикация в Docker Hub

Чтобы собрать и опубликовать обе версии под одним тегом, выполните из корня репозитория:

```sh
docker login -u 122323
docker buildx bake --push
docker buildx imagetools inspect 122323/expim:latest
```

Для запуска опубликованного образа на другом компьютере достаточно команды `docker run` выше. Docker загрузит подходящую версию, если её ещё нет локально.

## Как проверить расчёт прибыли

1. В «Обзоре» выберите **01.12.2026–31.12.2026** и нажмите «Применить период». На исходных данных прибыль составит **1 610 ₽**. Из них 850 ₽ приходится на товар А и 760 ₽ на товар Б.
2. Нажмите «Себестоимость» и откройте продажу от 5 декабря. Две единицы товара А списаны по FIFO из разных партий. Первая стоила 800 ₽, вторая 1 000 ₽. Итого 1 800 ₽.
3. В разделе «Операции» добавьте продажу на Ozon со склада «Основной склад (демо)». Укажите обе даты 08.12.2026, выберите «Товар Б», количество 1 и цену 1 200 ₽. Проведите продажу без дополнительных расходов и снова откройте декабрьский обзор.

| Показатель за декабрь | До продажи | После продажи |
| --- | ---: | ---: |
| Выручка | 6 900 ₽ | 8 100 ₽ |
| Себестоимость продаж | 4 000 ₽ | 4 600 ₽ |
| Прочие расходы | 1 290 ₽ | 1 290 ₽ |
| **Прибыль** | **1 610 ₽** | **2 210 ₽** |
| Запасы на 31 декабря | 2 800 ₽ | 2 200 ₽ |

У проданной единицы закупочная цена 600 ₽. На эту сумму уменьшается стоимость запасов. Прибыль растёт на 1 200 − 600 = 600 ₽.

## Архитектура

![React в браузере обращается по HTTP к FastAPI по контракту OpenAPI. Сервер работает с SQLite внутри контейнера.](docs/architecture.png)

В Docker один сервер отдаёт собранный интерфейс React и обслуживает запросы `/api`. [Контракт OpenAPI](openapi.json) описывает входные данные и ответы. Pydantic проверяет формат запроса, а [сервисы на Python](backend/app/) проверяют остатки и границу закрытого периода внутри транзакции. При ошибке документ и его проводки откатываются вместе.

SQLite упрощает локальную проверку. Весь учёт хранится в файле `/data/expim.sqlite`. Денежные суммы записываются целыми копейками. Новые модули могут читать общие справочники и регистры через API. Например, для подключения ещё одной площадки нужен адаптер её формата и сопоставление внешних кодов с товарами. Расчёт FIFO остаётся общим.

## Модель данных

### Основные таблицы

Стрелки показывают, как из документов получаются остатки и прибыль. Связующая таблица `sale_allocations` хранит, сколько единиц каждой партии ушло в конкретную строку продажи.

```mermaid
flowchart TD
    P["products · Товары"] --> R["receipt_lines · Партии"]
    P --> S["sale_lines · Строки продаж"]
    R --> A["sale_allocations · Распределение FIFO"]
    S --> A
    R --> M["stock_movements · Движения запасов"]
    A --> M
    S --> F["financial_operations · Проводки"]
    M --> B["Остатки на дату"]
    F --> T["Прибыль за период"]
```

Один товар может иметь разные коды на Ozon и Wildberries. Таблица `product_marketplace_mappings` связывает их с одной карточкой товара. Поэтому обе площадки используют общую историю закупок.

<details>
<summary><strong>Подробная ER-диаграмма · 16 таблиц и внешние ключи</strong></summary>

Названия соответствуют [миграциям SQLite](backend/migrations/). Служебные таблицы Yoyo опущены. У трёх таблиц без внешних ключей показаны основные поля. В `corrections` тип операции определяет, в какой таблице искать исходную и заменяющую записи.

```mermaid
erDiagram
    products ||--o{ product_marketplace_mappings : maps
    marketplaces ||--o{ product_marketplace_mappings : maps
    warehouses ||--o{ receipts : receives
    receipts ||--|{ receipt_lines : contains
    products ||--o{ receipt_lines : batch_of
    warehouses ||--o{ sales : sells
    marketplaces ||--o{ sales : channel
    sales ||--|{ sale_lines : contains
    products ||--o{ sale_lines : product
    sale_lines ||--|{ sale_allocations : consumes
    receipt_lines ||--o{ sale_allocations : batch
    receipt_lines ||--o{ stock_movements : batch
    warehouses ||--o{ stock_movements : location
    receipt_lines o|--o{ stock_movements : source_receipt
    sale_allocations o|--o{ stock_movements : sale_basis
    sale_lines ||--o{ financial_operations : posts
    sale_lines ||--o{ returns : returns
    warehouses ||--o{ returns : receives
    returns o|--o{ stock_movements : return_basis
    returns o|--o{ financial_operations : return_basis
    stock_movements o|--o| stock_movements : reversal_of
    financial_operations o|--o| financial_operations : reversal_of
    financial_operations o|--o{ financial_operations : carried_from
    marketplaces ||--o{ imported_operations : source
    imported_operations o|--o{ receipts : version
    imported_operations o|--o{ sales : version
    imported_operations o|--o{ returns : version
    imported_operations o|--o{ financial_operations : version
    corrections {
        int id PK
        string kind
        int original_id
        int replacement_id
        date posting_date
    }
    accounting_settings {
        int id PK
        date last_closed_date
    }
    demo_datasets {
        string name PK
    }
```

</details>

При перемещении две записи в `stock_movements` сохраняют исходную партию и её стоимость. При возврате восстанавливаются партии продажи. Исправление создаёт обратные проводки и замену. Раздельные даты операции и проводки позволяют внести корректировку в открытый период, сохранив отчёт за закрытый месяц.

## Проверки и исходный код

- [SQL финансового отчёта](docs/delivery.md#реальный-sql-отчётности) и [реализация расчёта](backend/app/finance.py).
- Автотесты проверяют [списание по FIFO](backend/tests/test_sales.py), [финансовый результат](backend/tests/test_finance.py) и [закрытие периода](backend/tests/test_accounting.py).
- [Запуск без Docker](docs/guide.md#запуск-без-docker) и [команды для тестов и сверки OpenAPI](docs/guide.md#проверки).
- [Спецификация](spec.md), [правила учёта](entities.md) и [матрица приёмки](docs/delivery.md#матрица-приёмки).

## Ограничения и дальнейшая разработка

Прототип принимает тестовый JSON Ozon и Wildberries. Повтор того же содержимого не дублирует продажу. Изменённые данные создают новую версию. Возврат доступен только для всей строки продажи.

Для перехода к рабочей системе в первую очередь стоит подключить регулярную загрузку и сверку с отчётами площадок. Затем добавить роли и журнал действий для контроля исправлений, после этого поддержать частичные возвраты и расхождения при приёмке.

[Ответы на задание № 3](docs/delivery.md#ответы-по-заданию-3) охватывают интеграции, ускорение отчёта, безопасное обновление, использование ИИ и бизнес-ценность улучшений.
