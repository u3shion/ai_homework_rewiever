# Edulens backend

Backend платформы: регистрация, пользователи и роли, безопасные cookie-сессии, личный кабинет,
аватары пользователей, предметы и темы,
учебные курсы, зачисления учеников, расписание, план и жизненный цикл занятий,
домашние задания с возвратом той же работы на доработку, файловые вложения
в S3-совместимом хранилище
и ручная проверка по критериям, запись занятий и локальная транскрибация.
После транскрибации локальная diarization-модель разделяет говорящих, преподаватель связывает
технические метки с участниками, а локальная LLM формирует структурированный анализ занятия
и план обучения. Та же LLM подготавливает отдельный черновик проверки отправленной домашней
работы; преподаватель подтверждает и редактирует его перед публикацией ученику. Карта
знаний объединяет подтверждённые результаты домашних работ и оценки тем из разборов
занятий, чтобы показать текущий уровень, уверенность и динамику ученика.
По этой карте локальная LLM создаёт версионируемый черновик учебного плана: преподаватель
может изменить его перед публикацией, а ученик — отмечать прогресс по опубликованным пунктам.
Из опубликованного пункта плана преподаватель может сгенерировать персональное дополнительное
задание с вопросами, эталонными ответами и критериями проверки.

## Структура

- `app/api` — HTTP-маршруты и зависимости FastAPI;
- `app/services` — сценарии приложения и бизнес-правила;
- `app/repositories` — запросы к базе;
- `app/models` — SQLAlchemy-модели;
- `app/schemas` — входные и выходные API-контракты;
- `app/core` — конфигурация и криптографические функции;
- `app/transcription` — общий интерфейс STT и локальная реализация Faster Whisper;
- `app/diarization` — контракт разделения говорящих и адаптер pyannote.audio;
- `app/analysis` — контракт анализа занятия и локальный клиент Ollama;
- `app/ai_review` — схема, нормализация и Ollama-клиент AI-проверки домашних работ;
- `app/mastery` — типы и чистый расчёт карты знаний по свидетельствам;
- `app/learning_plan` — контракт, нормализация и Ollama-клиент генерации учебного плана;
- `app/practice_assignment` — генерация персональных заданий из учебного плана;
- `app/video_calls` — выдача короткоживущих токенов для self-hosted LiveKit;
- `app/models/boards.py`, `app/services/boards.py` — личные и общие доски, версии,
  realtime-синхронизация и права доступа;
- `app/workers` — фоновая обработка записей;
- `alembic` — версионируемые миграции;
- `tests` — интеграционные тесты API.

## Локальный запуск

Нужен Python 3.12–3.14: используемый Faster Whisper runtime пока не поддерживает Python 3.15.

```bash
cd backend
cp .env.example .env
uv sync --extra dev --extra transcription
docker compose up -d db minio redis worker
uv run alembic upgrade head
uv run python -m app.scripts.create_admin --email admin@example.com --full-name "Administrator"
uv run uvicorn app.main:app --reload
```

Готовый демонстрационный сценарий создаётся отдельной идемпотентной командой:

```bash
uv run python -m app.scripts.seed_demo
```

Она доступна только вне production и создаёт аккаунты
`demo.teacher@example.com` и `demo.student@example.com` с паролем
`Demo12345!`, а также несколько курсов, занятие, активные и проверенные домашние
работы по разным предметам, карту знаний, учебный план и доску. Повторный запуск
не дублирует данные.
Пароль можно переопределить через `EDULENS_DEMO_PASSWORD` или `--password`;
повторный запуск восстановит его только для изолированных demo-аккаунтов.

Документация API будет доступна по адресу `http://127.0.0.1:8000/docs`.

## Основные маршруты

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/register`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/change-password`
- `POST /api/v1/auth/password-reset/request`
- `POST /api/v1/auth/password-reset/confirm`
- `PATCH /api/v1/users/me`
- `POST /api/v1/users/me/avatar`
- `DELETE /api/v1/users/me/avatar`
- `GET /api/v1/users/{user_id}/avatar`
- `POST /api/v1/admin/users`
- `GET /api/v1/admin/users`
- `PATCH /api/v1/admin/users/{user_id}`
- `POST /api/v1/admin/teacher-student-links`
- `DELETE /api/v1/admin/teacher-student-links/{teacher_id}/{student_id}`
- `GET /api/v1/teachers/me/students`
- `POST /api/v1/subjects`
- `GET /api/v1/subjects`
- `PATCH /api/v1/subjects/{subject_id}`
- `POST /api/v1/subjects/{subject_id}/topics`
- `GET /api/v1/subjects/{subject_id}/topics`
- `PATCH /api/v1/subjects/topics/{topic_id}`
- `POST /api/v1/courses`
- `GET /api/v1/courses`
- `PATCH /api/v1/courses/{course_id}`
- `POST /api/v1/courses/{course_id}/students/{student_id}`
- `DELETE /api/v1/courses/{course_id}/students/{student_id}`
- `GET /api/v1/courses/{course_id}/students/{student_id}/mastery`
- `POST /api/v1/courses/{course_id}/students/{student_id}/learning-plan/generate`
- `GET /api/v1/courses/{course_id}/students/{student_id}/learning-plan`
- `GET /api/v1/learning-plans/{plan_id}`
- `PATCH /api/v1/learning-plans/{plan_id}`
- `POST /api/v1/learning-plans/{plan_id}/items`
- `PATCH /api/v1/learning-plans/{plan_id}/items/{item_id}`
- `DELETE /api/v1/learning-plans/{plan_id}/items/{item_id}`
- `POST /api/v1/learning-plans/{plan_id}/publish`
- `PUT /api/v1/learning-plans/{plan_id}/items/{item_id}/status`
- `POST /api/v1/learning-plans/{plan_id}/items/{item_id}/generate-assignment`
- `POST /api/v1/courses/{course_id}/students/{student_id}/boards`
- `GET /api/v1/courses/{course_id}/students/{student_id}/boards`
- `POST /api/v1/boards`
- `POST /api/v1/boards/personal`
- `GET /api/v1/boards`
- `GET /api/v1/boards/{board_id}`
- `PATCH /api/v1/boards/{board_id}`
- `PUT /api/v1/boards/{board_id}/state`
- `GET /api/v1/boards/{board_id}/revisions`
- `POST /api/v1/boards/{board_id}/revisions/{revision_id}/restore`
- `DELETE /api/v1/boards/{board_id}`
- `WS /api/v1/boards/{board_id}/live`
- `GET /api/v1/dashboard/student`
- `GET /api/v1/dashboard/teacher`
- `POST /api/v1/courses/{course_id}/lessons`
- `GET /api/v1/lessons`
- `GET /api/v1/lessons/{lesson_id}`
- `POST /api/v1/lessons/{lesson_id}/start`
- `POST /api/v1/lessons/{lesson_id}/complete`
- `POST /api/v1/lessons/{lesson_id}/cancel`
- `POST /api/v1/lessons/{lesson_id}/video-call`
- `POST /api/v1/lessons/{lesson_id}/recordings`
- `GET /api/v1/lessons/{lesson_id}/recordings`
- `GET /api/v1/lessons/{lesson_id}/recordings/{recording_id}/download`
- `DELETE /api/v1/lessons/{lesson_id}/recordings/{recording_id}`
- `POST /api/v1/lessons/{lesson_id}/recordings/{recording_id}/process`
- `GET /api/v1/lessons/{lesson_id}/recordings/{recording_id}/transcript`
- `POST /api/v1/lessons/{lesson_id}/recordings/{recording_id}/diarize`
- `PUT /api/v1/lessons/{lesson_id}/recordings/{recording_id}/transcript/speakers/{speaker_label}`
- `DELETE /api/v1/lessons/{lesson_id}/recordings/{recording_id}/transcript/speakers/{speaker_label}`
- `POST /api/v1/lessons/{lesson_id}/students/{student_id}/analysis`
- `GET /api/v1/lessons/{lesson_id}/students/{student_id}/analysis`
- `GET /api/v1/jobs/{job_id}`
- `POST /api/v1/lessons/{lesson_id}/plan-items`
- `PUT /api/v1/lessons/{lesson_id}/topics/{topic_id}`
- `PATCH /api/v1/lessons/{lesson_id}/participants/{user_id}/attendance`
- `POST /api/v1/assignments`
- `GET /api/v1/assignments`
- `GET /api/v1/assignments/{assignment_id}`
- `GET /api/v1/assignments/{assignment_id}/authoring`
- `POST /api/v1/assignments/{assignment_id}/items`
- `POST /api/v1/assignments/{assignment_id}/criteria`
- `PUT /api/v1/assignments/{assignment_id}/topics/{topic_id}`
- `POST /api/v1/assignments/{assignment_id}/publish`
- `POST /api/v1/assignments/{assignment_id}/submissions`
- `GET /api/v1/assignments/{assignment_id}/submissions`
- `PUT /api/v1/submissions/{submission_id}/answers/{item_id}`
- `POST /api/v1/submissions/{submission_id}/attachments`
- `GET /api/v1/submissions/{submission_id}/attachments/{attachment_id}/download`
- `DELETE /api/v1/submissions/{submission_id}/attachments/{attachment_id}`
- `POST /api/v1/submissions/{submission_id}/submit`
- `POST /api/v1/submissions/{submission_id}/review`
- `POST /api/v1/submissions/{submission_id}/ai-review`
- `GET /api/v1/submissions/{submission_id}/ai-review`
- `POST /api/v1/submissions/{submission_id}/ai-review/apply`
- `PUT /api/v1/reviews/{review_id}/criteria/{criterion_id}`
- `POST /api/v1/reviews/{review_id}/comments`
- `POST /api/v1/reviews/{review_id}/request-changes`
- `POST /api/v1/reviews/{review_id}/publish`

Самостоятельная регистрация доступна преподавателям и ученикам через
`POST /api/v1/auth/register`; роль администратора через публичный API получить нельзя.
После регистрации сразу создаётся cookie-сессия. Администратор по-прежнему может создавать
и управлять пользователями, а первый администратор создаётся CLI-командой.

Авторизованный пользователь открывает личный кабинет из профиля в боковой панели. Там можно
изменить имя, фамилию и электронную почту, загрузить или удалить аватар, сменить пароль и
выйти из аккаунта. Аватары принимаются в форматах JPEG, PNG и WebP размером до 5 МБ и
хранятся в MinIO. Смена пароля отзывает все активные сессии и требует повторного входа.
В production токены восстановления пароля должны отправляться почтовым сервисом; возврат
токена в API разрешён только отдельной development-настройкой.

До начала занятия список участников синхронизируется с курсом: зачисление добавляет ученика
в запланированные уроки, а удаление из курса убирает. После начала урока состав фиксируется,
поэтому история проведённых занятий не уничтожается. Темы занятий ссылаются на единый
иерархический каталог предмета — эти идентификаторы будут использовать модули домашних
работ, записей, досок и AI-аналитики.

Задание создаётся преподавателем как черновик. В черновике задаются вопросы разных типов,
эталонные ответы, критерии оценивания и связи с темами. После публикации структура задания
фиксируется, а получателями становится снимок текущего состава курса. Ученик сохраняет
ответы в единственной редактируемой работе и отправляет её на проверку; во время проверки
работа неизменяема. Преподаватель выставляет баллы по критериям, добавляет замечания и либо
публикует результат, либо возвращает ту же работу на доработку. После возврата ответы снова
становятся редактируемыми и ученик может повторно отправить работу. Эталонные ответы и
внутренние подсказки критериев не попадают в ученический API.

AI-проверку может запустить только преподаватель курса или администратор и только для
отправленной работы с рубрикой. Worker передаёт локальной LLM условия, ответы, эталоны,
критерии и содержимое небольших текстовых вложений. Результат сохраняется отдельно от
официальной проверки: предложенные баллы ограничиваются максимумом критериев, ссылки на
несуществующие задания отбрасываются, а комментарии после применения имеют статус `draft`.
Ученик не видит AI-черновик. Преподаватель применяет его к обычному review, редактирует
баллы, принимает или отклоняет комментарии и только затем публикует результат. Ответы с
кодом в MVP анализируются как текст без запуска и без автоматических тестов.

Карта знаний рассчитывается по запросу и не дублирует исходные оценки в отдельной таблице.
Источниками служат только разборы занятий с известным `mastery_score` и опубликованные
проверки домашних работ. Балл за домашнюю работу нормализуется относительно максимального
балла задания. В расчёте учитываются уверенность источника и давность результата; отсутствие
данных возвращается как `mastery_score: null`. Для каждой темы API также возвращает динамику,
число источников и их объяснимый список. Опубликованная преподавателем проверка считается
надёжнее автоматического анализа записи.

Генерация общего учебного плана выполняется worker-процессом через ту же локальную Ollama.
В модель передаётся структурированная карта знаний, а не полные записи занятий. Результат
сохраняется как новая версия со статусом `draft`; ученик её не видит. Преподаватель может
изменять, добавлять и удалять пункты, после чего публикует план. Предыдущий опубликованный
вариант архивируется, но сохраняется в истории. Пункты опубликованного плана имеют статусы
`todo`, `in_progress`, `completed` и `skipped`; выполненные пункты учитываются при следующей
генерации и не предлагаются повторно.

Дополнительное задание генерируется только из опубликованного и ещё не завершённого пункта
плана. Worker создаёт обычный `Assignment` со статусом `draft`, поэтому преподаватель может
редактировать его существующими API. Задание хранит ссылку на исходный пункт плана и целевого
ученика. При публикации пустое тело `{}` автоматически выбирает этого ученика; расширить
персональное задание на весь курс нельзя. В MVP генератор создаёт только текстовые и тестовые
вопросы, не запускает программный код и всегда сохраняет эталоны отдельно от ученического API.

Вложения передаются как `multipart/form-data`, сохраняются в MinIO, проверяются по размеру
и типу, а в PostgreSQL записываются размер, SHA-256, MIME-тип и ключ объекта. Скачивание
проходит через API после проверки прав доступа. Удалять вложение ученик может только до
отправки работы.

Доски делятся на общие и личные. Преподаватель создаёт общую доску курса и выдаёт доступ
одному или нескольким ученикам; ученик может создавать личные доски без курса и участников.
Список ученика разделён на общие доски по курсам, личные доски и архив. Состояние Excalidraw,
курсоры и присутствие участников синхронизируются через WebSocket, а сохранённые версии
можно просматривать и восстанавливать.

К занятию можно прикрепить одну тестовую аудиозапись. Загрузить или удалить её может
преподаватель курса либо администратор, а просматривать и скачивать — участники занятия.
При загрузке требуется явное подтверждение согласия участников на запись. Статусы записи
отражают весь путь обработки: `uploaded`, `queued`, `processing`, `transcribing`, `ready`,
`failed`.

Видеозвонки работают через self-hosted LiveKit из Docker Compose. Преподаватель создаёт
комнату запросом `POST /api/v1/lessons/{lesson_id}/video-call`, после чего любой участник
занятия получает персональный короткоживущий токен через
`POST /api/v1/lessons/{lesson_id}/video-call/token`. Секрет LiveKit остаётся только на backend.
Для локальной разработки используются `ws://localhost:7880`, ключ `devkey` и локальный секрет
из `.env.example`; backend и контейнер LiveKit получают одну и ту же пару ключей. Если frontend
открывается с другого устройства в локальной сети, укажите в `EDULENS_LIVEKIT_URL` адрес вида
`ws://192.168.1.47:7880`, а в `EDULENS_LIVEKIT_NODE_IP` — `192.168.1.47`. При локальном запуске
через Docker Desktop `EDULENS_LIVEKIT_NODE_IP=127.0.0.1` не позволяет серверу рекламировать
недоступный браузеру внутренний адрес контейнера. Для доступа через интернет нужен домен, TLS
и URL вида `wss://...`.

Фоновая обработка использует Redis как очередь пробуждения и PostgreSQL как источник
состояния. Поэтому ожидающие задания восстанавливаются worker-процессом после перезапуска.
Обработчик скачивает запись из MinIO во временный файл, повторно проверяет размер и SHA-256,
а затем передаёт её локальному Faster Whisper. В PostgreSQL сохраняются полный текст,
язык, длительность и сегменты с таймкодами и показателями уверенности. Временный файл
удаляется после обработки. Таблица задач хранит статус, результат, число попыток и последнюю
ошибку. Worker запускается сервисом `worker` из Docker Compose.

По умолчанию используется модель `small`, CPU и квантование `int8`, что подходит для
MacBook Air M1 и MVP на одной записи. На первом запуске worker скачает модель и сохранит её
в Docker-томе `edulens_models`; последующие запуски используют кэш. Выбор модели, языка,
устройства и типа вычислений задаётся переменными `EDULENS_TRANSCRIPTION_*` в `.env`.

Разделение говорящих выполняет локальная модель
`pyannote/speaker-diarization-community-1`. Перед первым запуском нужно принять условия
модели на Hugging Face и добавить read-token в `.env`:

```dotenv
EDULENS_HUGGINGFACE_TOKEN=hf_...
```

После фоновой задачи сегменты получают метки `SPEAKER_00`, `SPEAKER_01` и т. п. Эти метки
не являются именами: преподаватель назначает каждой метке участника через API. Любое новое
назначение увеличивает `speaker_revision`, поэтому следующий анализ получает новый ключ
идемпотентности и не возвращает устаревший результат. По умолчанию модель ищет от одного до
двух говорящих; пределы задаются `EDULENS_DIARIZATION_MIN_SPEAKERS` и
`EDULENS_DIARIZATION_MAX_SPEAKERS`.

Анализ транскрипта выполняется локально через Ollama и модель `qwen3:4b`. Модель получает
название занятия, имя ученика, связанные темы и транскрипт с таймкодами, а возвращает JSON
по строгой схеме: содержание, сильные стороны, трудности с доказательствами, распределение
времени, оценки усвоения тем, рекомендации и план обучения. Установить модель можно так:

Если в записи недостаточно персональных доказательств, оценка темы сохраняется как
`mastery_score: null`, а не как искусственный ноль. Поле `confidence` показывает надёжность
вывода; для неизвестной оценки оно автоматически ограничивается значением `0.25`, а тема
помечается `needs_review: true`. Это позволяет интерфейсу честно отделять «не усвоил» от
«пока нельзя оценить».

```bash
brew install ollama
brew services start ollama
ollama pull qwen3:4b
```

Worker в Docker обращается к нативному Ollama через `host.docker.internal:11434`, чтобы на
Mac использовалось аппаратное ускорение. Контекст по умолчанию увеличен до 16K токенов через
`EDULENS_OLLAMA_CONTEXT_LENGTH`, чтобы JSON-схема и транскрипт урока не обрезались. Поскольку
текущий транскрипт ещё не содержит меток
говорящих или их назначения участникам, персональные выводы получают пониженную уверенность
и явное ограничение. После назначения всех найденных спикеров анализ может формировать
персональные сильные стороны, трудности и оценки усвоения.

Локальная консоль MinIO доступна по адресу `http://localhost:9101`. S3 API использует порт
`9100`. Логин и пароль задаются
переменными `EDULENS_STORAGE_ACCESS_KEY` и `EDULENS_STORAGE_SECRET_KEY`.
Redis доступен локально на порту `6380`.

## Проверки

```bash
uv run ruff check .
uv run pytest -q
```
