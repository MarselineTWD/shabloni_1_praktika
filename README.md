# Задание 3. Составной обработчик сообщений

Сервис принимает заявку на комплексный ремонт скважины, отправляет три независимых расчёта исполнителям и собирает результаты в единую смету.

## Паттерны

1. `Composed Message Processor` — полный процесс от заявки до итоговой сметы.
2. `Splitter` — диспетчер формирует отдельные сообщения для каждого вида работ.
3. `Content-Based Router` (`Message Router`) — сообщения направляются в очереди по `work_type`.
4. `Aggregator` — собирает три результата по `request_id` и формирует общую стоимость и срок.
5. `Correlation Identifier` — связывает запросы, расчёты и итоговую смету через `correlation_id`.
6. `Canonical Data Model` и `Format Indicator` — сервисы обмениваются JSON-сообщениями с `schema_version`.
7. `Message Expiration` и `Dead Letter Channel` — для рабочих сообщений настроен TTL 5 минут, непринятые сообщения направляются в `dead.letters`.
8. `Idempotent Receiver` — агрегатор хранит части сметы с уникальным ключом `(request_id, work_type)`.

## Запуск

Из этого каталога выполните:

```powershell
docker compose up -d --build
```

Если Docker BuildKit выдаёт ошибку из-за кириллических символов в пути проекта, выполните:

```powershell
$env:COMPOSE_BAKE = "false"
$env:DOCKER_BUILDKIT = "0"
docker compose up -d --build
```

- API: <http://localhost:8080>
- Проверка API: <http://localhost:8080/health>
- RabbitMQ Management: <http://localhost:15672> (`guest` / `guest`)

## Проверка

Создайте заявку из PowerShell:

```powershell
$body = @{
  well_id = "WELL-42"
  depth_m = 1200
  electrical_points = 8
  distance_km = 350
  cargo_tons = 12
} | ConvertTo-Json

$request = Invoke-RestMethod -Method Post `
  -Uri http://localhost:8080/requests `
  -ContentType "application/json" `
  -Body $body

Invoke-RestMethod "http://localhost:8080/estimates/$($request.request_id)"
```

Для этих входных данных ожидаются общая стоимость `1947500` рублей и общий срок `8` дней. Запрос статуса можно повторить через секунду, если заявка ещё обрабатывается.

## Автор

ФИО: **укажите перед отправкой PR**.
