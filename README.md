# ExamAssistant — Telegram-бот для подготовки к экзаменам

Python 3.12, aiogram 3, MongoDB 7, PyMongo и RabbitMQ. Для работы нужны четыре сервиса Compose — bot, worker, mongodb и rabbitmq. Единственная постоянная база приложения — MongoDB. Брокер передаёт результаты между процессами.

## Первый запуск с пустой базой

Если есть старые предметы, лекции или результаты, сначала откройте UPDATE.md. Запускайте только один экземпляр бота с одним токеном.

1. Включите Docker Desktop, откройте терминал в папке с docker-compose.yml. Скопируйте .env.example в .env, только если файла .env ещё нет.
2. Укажите BOT_TOKEN и числовой ADMIN_IDS. Для нескольких администраторов разделяйте номера запятыми. Для локального Compose адреса сервисов уже заданы.
3. Выполните команды

```powershell
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs --tail=40 bot worker
```

4. В Telegram отправьте /start. Для наполнения каталога используйте /add_subject Название и /add_topic. Для РСиОТ отправьте /import_quiz, выберите предмет и прикрепите examples/cloud_technologies.json. Аналогично через /import_cards отправьте examples/rsot_flashcards.json.

## Проверка на защите

Пройдите тест, откройте статистику и карточки. В PowerShell выполните

```powershell
docker compose exec mongodb mongosh exam_assistant
```

Внутри mongosh выполните по строке

```javascript
show collections
db.subjects.find({}, {title:1})
db.quizzes.findOne({}, {title:1,questions:{$slice:1}})
db.attempts.find({}, {subject:1,score:1,total:1,percentage:1}).sort({created_at:-1}).limit(3)
exit
```

В database/documents.py реализовано хранение семи коллекций. users — студенты, subjects — каталог, topics — лекции, quizzes — тесты со вложенными вопросами, flashcards — карточки, flashcard_progress — отметки, attempts — результаты. Временные диалоги и незавершённые экзамены хранятся в памяти процесса. Встроенные демонстрационные примеры в исходниках не входят в пользовательский каталог.

Бот публикует JSON в exam_results. Worker записывает результат в attempts с ключом message_id. Повторная доставка с тем же идентификатором не увеличивает счётчик. Команда «Моя статистика» выполняет агрегацию по telegram_id.

## Тестирование

В виртуальной среде Python 3.12 выполните

```powershell
python -m pip install -r requirements.txt mongomock
python test_documents.py
```

Используются mongomock, фиктивные данные для переноса и имитации Telegram и AMQP. Рабочие данные тест не меняет. Для проверки контейнеров используйте команды выше.

Конфигурация рассчитана на локальную демонстрацию. MongoDB доступна внутри сети Compose без авторизации, порт на компьютер не опубликован. Не открывайте её в Интернет. Не отправляйте в Git файл .env, дампы и рабочие токены.
