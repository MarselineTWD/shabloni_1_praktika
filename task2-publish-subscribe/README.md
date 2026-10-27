# Задание 2. Публикация-подписка

Отдел трейдинга публикует изменение цены в `fanout`-обменник `oil.price.changed`.
RabbitMQ создаёт отдельную копию события для Бухгалтерии, Нефтебазы и Аналитического отдела.

## Паттерны

1. `Publish-Subscribe Channel` — основной паттерн задания.
2. `Event Message` — сообщение содержит факт `oil_price_changed`.
3. `Guaranteed Delivery` — обменник и очереди долговечные, сообщения постоянные, используются подтверждение публикации и ручной `ack`.

## Запуск

```powershell
docker compose down -v
docker compose up -d --build
docker compose logs -f publisher accounting oil-depot analytics
```

Первая команда очищает сообщения от предыдущего запуска. Издатель отправляет по одной цене каждые 5 секунд и после третьей цены начинает список заново. Работа продолжается, пока проект не будет остановлен. Команда `logs` показывает только издателя и отделы, без служебных логов RabbitMQ.

Интервал можно изменить в `docker-compose.yml` через переменную `SEND_INTERVAL_SECONDS`.

Остановка:

```powershell
docker compose down -v
```

