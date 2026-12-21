# Перенос существующего проекта в MongoDB

Работайте в прежней папке проекта, сохранив её имя и имя проекта Docker Compose. Для переноса нужен доступ к прежней базе. Файлы исходного кода сами по себе не содержат лекции и попытки. Инструкция рассчитана на старую конфигурацию ExamAssistant с контейнером exam_postgres.

## 1. До копирования файлов

Сохраните копию прежней папки, включая .env, вне репозитория. Если у вас есть правки после ExamHelper.zip, сравните файлы. Включите Docker Desktop и выполните в PowerShell из старой папки

```powershell
docker compose ps -a
docker compose up -d postgres
docker compose stop bot
docker compose exec rabbitmq rabbitmqctl list_queues name messages
```

Дождитесь нуля в exam_results, пока работает старый worker. Если брокер и worker остановлены, запустите их старой командой docker compose up -d rabbitmq worker и проверьте очередь снова. Затем сделайте резервную копию с параметрами исходного проекта

```powershell
docker compose stop worker
docker exec exam_postgres pg_dump -U exam_user -d exam_assistant -Fc -f /tmp/exam_before.dump
docker cp exam_postgres:/tmp/exam_before.dump ../exam_before.dump
docker exec exam_postgres pg_restore -l /tmp/exam_before.dump
```

Если уже работала промежуточная версия с MongoDB, дополнительно выполните

```powershell
docker compose exec -T mongodb mongodump --db exam_assistant --out /tmp/exambackup
docker compose cp mongodb:/tmp/exambackup ../exambackup
```

При ошибке резервирования остановитесь. Не удаляйте контейнеры или тома. Не используйте down -v и --remove-orphans.

## 2. Обновление

Скопируйте содержимое FullMongo поверх старого проекта. Оставьте .env, .git, .idea и .venv. При наличии старых database/db.py и database/models.py перенесите их за пределы проекта после резервирования. В .env до конца переноса сохраните старую строку DATABASE_URL. При отсутствии MONGODB_URL используется mongodb://mongodb:27017/exam_assistant. Сервис postgres остаётся запущен в прежней сети как отдельный контейнер. Предупреждение Compose об orphan exam_postgres в этой ситуации ожидаемо.

До первого запуска нового бота выполните

```powershell
docker compose config --quiet
docker compose build bot worker
docker compose up -d --wait mongodb rabbitmq
docker compose run --rm --no-deps bot sh -c "pip install --quiet asyncpg==0.30.0 && python migrate_once.py"
```

Последняя команда устанавливает драйвер только во временный контейнер. Для этого нужен интернет. Скрипт открывает старую базу только для чтения, собирает вопросы в тесты, проверяет наличие идентификаторов и выводит количество записей. Уже существующие ключи не перезаписываются. Сравните количество предметов и попыток с ожидаемым. При ошибке или несовпадении не запускайте новый бот до проверки источника. Если перенос прервался, его можно повторить с теми же данными. Запускайте перенос только из одной и той же базы.

## 3. Запуск после переноса

```powershell
docker compose up -d
docker compose ps
docker compose logs --tail=40 bot worker
```

Откройте старую лекцию, проверьте карточки, тест и статистику. Запросы для просмотра документов приведены в README.md. После проверки остановите старый контейнер командой docker stop exam_postgres. Сохраните резервные копии. DATABASE_URL можно убрать из .env. Для работы бота и worker старый сервер больше не нужен. Новые данные назад не синхронизируются.
