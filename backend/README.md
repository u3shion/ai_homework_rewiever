# Edulens backend

Backend платформы: пользователи и роли, безопасные cookie-сессии, предметы и темы,
учебные курсы, зачисления учеников, расписание, план и жизненный цикл занятий,
домашние задания, версионируемые попытки и ручная проверка по критериям.

## Структура

- `app/api` — HTTP-маршруты и зависимости FastAPI;
- `app/services` — сценарии приложения и бизнес-правила;
- `app/repositories` — запросы к базе;
- `app/models` — SQLAlchemy-модели;
- `app/schemas` — входные и выходные API-контракты;
- `app/core` — конфигурация и криптографические функции;
- `alembic` — версионируемые миграции;
- `tests` — интеграционные тесты API.

## Локальный запуск

```bash
cd backend
cp .env.example .env
uv sync --extra dev
docker compose up -d db
uv run alembic upgrade head
uv run python -m app.scripts.create_admin --email admin@example.com --full-name "Administrator"
uv run uvicorn app.main:app --reload
```

Документация API будет доступна по адресу `http://127.0.0.1:8000/docs`.

## Основные маршруты

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/change-password`
- `POST /api/v1/auth/password-reset/request`
- `POST /api/v1/auth/password-reset/confirm`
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
- `POST /api/v1/courses/{course_id}/lessons`
- `GET /api/v1/lessons`
- `GET /api/v1/lessons/{lesson_id}`
- `POST /api/v1/lessons/{lesson_id}/start`
- `POST /api/v1/lessons/{lesson_id}/complete`
- `POST /api/v1/lessons/{lesson_id}/cancel`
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
- `POST /api/v1/submissions/{submission_id}/submit`
- `POST /api/v1/submissions/{submission_id}/review`
- `PUT /api/v1/reviews/{review_id}/criteria/{criterion_id}`
- `POST /api/v1/reviews/{review_id}/comments`
- `POST /api/v1/reviews/{review_id}/request-changes`
- `POST /api/v1/reviews/{review_id}/publish`

Публичной регистрации нет: пользователей создаёт администратор. Первый администратор
создаётся CLI-командой. В production токены восстановления пароля должны отправляться
почтовым сервисом; возврат токена в API разрешён только отдельной development-настройкой.

До начала занятия список участников синхронизируется с курсом: зачисление добавляет ученика
в запланированные уроки, а удаление из курса убирает. После начала урока состав фиксируется,
поэтому история проведённых занятий не уничтожается. Темы занятий ссылаются на единый
иерархический каталог предмета — эти идентификаторы будут использовать модули домашних
работ, записей, досок и AI-аналитики.

Задание создаётся преподавателем как черновик. В черновике задаются вопросы разных типов,
эталонные ответы, критерии оценивания и связи с темами. После публикации структура задания
фиксируется, а получателями становится снимок текущего состава курса. Ученик сохраняет
ответы в черновой попытке и отправляет её на проверку; отправленная попытка неизменяема.
Преподаватель выставляет баллы по критериям, добавляет замечания и либо публикует результат,
либо открывает следующую попытку на доработку. Эталонные ответы и внутренние подсказки
критериев не попадают в ученический API.

Маршрут регистрации вложения пока сохраняет только метаданные и `storage_key`. Передача
байтов и выдача временных ссылок будут подключены отдельным модулем объектного хранилища.

## Проверки

```bash
uv run ruff check .
uv run pytest -q
```
