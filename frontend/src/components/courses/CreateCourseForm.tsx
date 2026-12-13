import {
  type ChangeEvent,
  type TextareaHTMLAttributes,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";

import { apiRequest } from "../../api/client";
import type { Course, Subject, Topic, User } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Avatar } from "../ui/Avatar";
import { Card, CardBody, CardHeader } from "../ui/Card";
import { Icon } from "../ui/Icon";
import { Toast, type ToastNotice } from "../ui/Toast";

interface TopicDraft {
  title: string;
  description: string;
}

interface UserListResponse {
  items: User[];
  total: number;
}

interface AutoGrowTextareaProps extends Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "onChange"> {
  maxRows?: number;
  onChange: (event: ChangeEvent<HTMLTextAreaElement>) => void;
}

const EMPTY_TOPIC: TopicDraft = { title: "", description: "" };

function AutoGrowTextarea({ maxRows = 2, onChange, ...props }: AutoGrowTextareaProps) {
  const ref = useRef<HTMLTextAreaElement>(null);

  const resize = useCallback(() => {
    const element = ref.current;
    if (!element) return;
    const styles = window.getComputedStyle(element);
    const lineHeight = Number.parseFloat(styles.lineHeight) || 20;
    const verticalPadding = Number.parseFloat(styles.paddingTop) + Number.parseFloat(styles.paddingBottom);
    const verticalBorder = Number.parseFloat(styles.borderTopWidth) + Number.parseFloat(styles.borderBottomWidth);
    const oneLineHeight = lineHeight + verticalPadding + verticalBorder;
    const maxHeight = lineHeight * maxRows + verticalPadding + verticalBorder;
    element.style.height = `${oneLineHeight}px`;
    const contentHeight = element.scrollHeight + verticalBorder;
    element.style.height = `${Math.min(Math.max(contentHeight, oneLineHeight), maxHeight)}px`;
    element.style.overflowY = element.scrollHeight > maxHeight ? "auto" : "hidden";
  }, [maxRows]);

  useLayoutEffect(resize, [props.value, resize]);

  return <textarea ref={ref} rows={1} {...props} onChange={(event) => { onChange(event); resize(); }} />;
}

function RequiredMark() {
  return <sup className="required-mark" title="Обязательное поле">*</sup>;
}

export function CreateCourseForm({ onCancel, onCreated }: { onCancel: () => void; onCreated: (course: Course) => void }) {
  const { user } = useAuth();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [startsOn, setStartsOn] = useState("");
  const [endsOn, setEndsOn] = useState("");
  const [courseStatus, setCourseStatus] = useState<"draft" | "active">("active");
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [subjectsLoading, setSubjectsLoading] = useState(true);
  const [subjectId, setSubjectId] = useState("");
  const [showNewSubject, setShowNewSubject] = useState(false);
  const [subjectName, setSubjectName] = useState("");
  const [subjectDescription, setSubjectDescription] = useState("");
  const [topics, setTopics] = useState<Topic[]>([]);
  const [topicsLoading, setTopicsLoading] = useState(false);
  const [newTopic, setNewTopic] = useState<TopicDraft>(EMPTY_TOPIC);
  const [editingTopicId, setEditingTopicId] = useState<string | null>(null);
  const [topicDraft, setTopicDraft] = useState<TopicDraft>(EMPTY_TOPIC);
  const [students, setStudents] = useState<User[]>([]);
  const [studentsLoading, setStudentsLoading] = useState(true);
  const [selectedStudentIds, setSelectedStudentIds] = useState<string[]>([]);
  const [savingCourse, setSavingCourse] = useState(false);
  const [savingCatalog, setSavingCatalog] = useState(false);
  const [createdCourse, setCreatedCourse] = useState<Course | null>(null);
  const [toast, setToast] = useState<ToastNotice | null>(null);
  const topicRequestId = useRef(0);

  const notify = useCallback((tone: ToastNotice["tone"], message: string) => {
    setToast({ id: Date.now(), tone, message });
  }, []);

  useEffect(() => {
    setSubjectsLoading(true);
    apiRequest<Subject[]>("/subjects")
      .then((loaded) => {
        setSubjects(loaded);
        setSubjectId((current) => current && loaded.some((subject) => subject.id === current) ? current : loaded[0]?.id ?? "");
      })
      .catch((reason) => notify("error", reason instanceof Error ? reason.message : "Не удалось загрузить предметы"))
      .finally(() => setSubjectsLoading(false));
  }, [notify]);

  useEffect(() => {
    setStudentsLoading(true);
    const request = user?.role === "admin"
      ? apiRequest<UserListResponse>("/admin/users?role=student&limit=100").then((response) => response.items)
      : apiRequest<User[]>("/teachers/me/students");
    request
      .then((loaded) => setStudents(loaded.filter((student) => student.is_active)))
      .catch((reason) => notify("error", reason instanceof Error ? reason.message : "Не удалось загрузить учеников"))
      .finally(() => setStudentsLoading(false));
  }, [notify, user?.role]);

  useEffect(() => {
    const requestId = ++topicRequestId.current;
    setEditingTopicId(null);
    setTopics([]);
    if (!subjectId) {
      setTopicsLoading(false);
      return;
    }
    setTopicsLoading(true);
    apiRequest<Topic[]>(`/subjects/${subjectId}/topics`)
      .then((loaded) => {
        if (requestId === topicRequestId.current) setTopics(loaded);
      })
      .catch((reason) => {
        if (requestId === topicRequestId.current) notify("error", reason instanceof Error ? reason.message : "Не удалось загрузить темы");
      })
      .finally(() => {
        if (requestId === topicRequestId.current) setTopicsLoading(false);
      });
  }, [notify, subjectId]);

  const createSubject = async () => {
    const name = subjectName.trim();
    if (name.length < 2) {
      notify("error", "Введите название предмета — минимум 2 символа");
      return;
    }
    setSavingCatalog(true);
    try {
      const created = await apiRequest<Subject>("/subjects", {
        method: "POST",
        body: JSON.stringify({ name, description: subjectDescription.trim() || null, color: "#5B6FF0" }),
      });
      setSubjects((current) => [...current, created]);
      setSubjectId(created.id);
      setSubjectName("");
      setSubjectDescription("");
      setShowNewSubject(false);
      notify("success", "Предмет создан");
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось создать предмет");
    } finally {
      setSavingCatalog(false);
    }
  };

  const createTopic = async () => {
    const topicTitle = newTopic.title.trim();
    if (!subjectId || !topicTitle) {
      notify("error", subjectId ? "Введите название темы" : "Сначала выберите или создайте предмет");
      return;
    }
    setSavingCatalog(true);
    try {
      const created = await apiRequest<Topic>(`/subjects/${subjectId}/topics`, {
        method: "POST",
        body: JSON.stringify({ title: topicTitle, description: newTopic.description.trim() || null, position: topics.length }),
      });
      setTopics((current) => [...current, created]);
      setNewTopic(EMPTY_TOPIC);
      notify("success", "Тема добавлена");
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось добавить тему");
    } finally {
      setSavingCatalog(false);
    }
  };

  const startEditingTopic = (topic: Topic) => {
    setEditingTopicId(topic.id);
    setTopicDraft({ title: topic.title, description: topic.description ?? "" });
  };

  const saveTopic = async (topic: Topic) => {
    const topicTitle = topicDraft.title.trim();
    if (!topicTitle) {
      notify("error", "Название темы не может быть пустым");
      return;
    }
    setSavingCatalog(true);
    try {
      const updated = await apiRequest<Topic>(`/subjects/topics/${topic.id}`, {
        method: "PATCH",
        body: JSON.stringify({ title: topicTitle, description: topicDraft.description.trim() || null }),
      });
      setTopics((current) => current.map((item) => item.id === topic.id ? updated : item));
      setEditingTopicId(null);
      notify("success", "Изменения темы сохранены");
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось сохранить тему");
    } finally {
      setSavingCatalog(false);
    }
  };

  const archiveTopic = async (topic: Topic) => {
    setSavingCatalog(true);
    try {
      await apiRequest<Topic>(`/subjects/topics/${topic.id}`, {
        method: "PATCH",
        body: JSON.stringify({ is_archived: true }),
      });
      setTopics((current) => current.filter((item) => item.id !== topic.id));
      notify("success", "Тема удалена");
    } catch (reason) {
      notify("error", reason instanceof Error ? reason.message : "Не удалось удалить тему");
    } finally {
      setSavingCatalog(false);
    }
  };

  const toggleStudent = (studentId: string) => {
    setSelectedStudentIds((current) => current.includes(studentId) ? current.filter((id) => id !== studentId) : [...current, studentId]);
  };

  const createCourse = async () => {
    if (createdCourse) {
      onCreated(createdCourse);
      return;
    }
    if (title.trim().length < 2) {
      notify("error", "Введите название курса — минимум 2 символа");
      return;
    }
    if (!subjectId) {
      notify("error", "Выберите или создайте предмет для курса");
      return;
    }
    if (startsOn && endsOn && endsOn < startsOn) {
      notify("error", "Дата окончания не может быть раньше даты начала");
      return;
    }

    setSavingCourse(true);
    let course: Course | null = null;
    try {
      course = await apiRequest<Course>("/courses", {
        method: "POST",
        body: JSON.stringify({ subject_id: subjectId, title: title.trim(), description: description.trim() || null, starts_on: startsOn || null, ends_on: endsOn || null }),
      });
      if (courseStatus === "active") {
        course = await apiRequest<Course>(`/courses/${course.id}`, { method: "PATCH", body: JSON.stringify({ status: "active" }) });
      }
      const enrollments = await Promise.allSettled(selectedStudentIds.map((studentId) => apiRequest(`/courses/${course!.id}/students/${studentId}`, { method: "POST" })));
      const failedCount = enrollments.filter((result) => result.status === "rejected").length;
      if (failedCount) {
        setCreatedCourse(course);
        notify("error", `Курс создан, но не удалось добавить учеников: ${failedCount}`);
        return;
      }
      onCreated(course);
    } catch (reason) {
      if (course) {
        setCreatedCourse(course);
        notify("error", "Курс создан, но завершить настройку не удалось. Его можно открыть и проверить.");
      } else {
        notify("error", reason instanceof Error ? reason.message : "Не удалось создать курс");
      }
    } finally {
      setSavingCourse(false);
    }
  };

  const selectedSubject = subjects.find((subject) => subject.id === subjectId);
  const allStudentsSelected = Boolean(students.length) && selectedStudentIds.length === students.length;

  return <>
    <Toast notice={toast} onClose={() => setToast(null)} />
    <Card className="create-course-card course-builder">
      <CardHeader
        title="Новый курс"
        subtitle={<><span>Курс, предмет и темы — в одном месте</span><span className="course-builder__required-note"><RequiredMark /> — обязательное поле</span></>}
        action={<button type="button" className="button button--ghost" onClick={onCancel}>Закрыть</button>}
      />
      <CardBody>
        <div className="course-builder__section">
          <div className="course-builder__heading"><span>1</span><div><h3>Название курса</h3><p>Например, «Алгебра 8 класса» или «Подготовка к ОГЭ».</p></div></div>
          <label className="course-builder__field"><span>Название курса <RequiredMark /></span><input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Алгебра · 8 класс" minLength={2} required autoFocus /></label>
        </div>

        <div className="course-builder__section">
          <div className="course-builder__heading"><span>2</span><div><h3>Предмет</h3><p>Выберите существующий предмет или создайте новый.</p></div></div>
          <div className="subject-picker">
            <label className="course-builder__field"><span>Предмет курса <RequiredMark /></span><select value={subjectId} required disabled={subjectsLoading || !subjects.length} onChange={(event) => setSubjectId(event.target.value)}><option value="">{subjectsLoading ? "Загружаем предметы…" : "Выберите предмет"}</option>{subjects.map((subject) => <option value={subject.id} key={subject.id}>{subject.name}</option>)}</select></label>
            <button type="button" className={showNewSubject ? "button button--soft-danger" : "button button--secondary"} onClick={() => setShowNewSubject((current) => !current)}>{showNewSubject ? null : <Icon name="plus" size={17} />}{showNewSubject ? "Отменить" : "Новый предмет"}</button>
          </div>
          {showNewSubject ? <div className="subject-create-panel">
            <label className="course-builder__field"><span>Название предмета <RequiredMark /></span><AutoGrowTextarea className="catalog-autogrow-field catalog-autogrow-field--title" value={subjectName} onChange={(event) => setSubjectName(event.target.value)} maxRows={2} placeholder="Например, Геометрия" minLength={2} required /></label>
            <label className="course-builder__field"><span>Описание</span><AutoGrowTextarea className="catalog-autogrow-field catalog-autogrow-field--description" value={subjectDescription} onChange={(event) => setSubjectDescription(event.target.value)} maxRows={2} placeholder="Коротко о предмете" /></label>
            <button type="button" className="icon-button catalog-confirm-button" title="Создать предмет" aria-label="Создать предмет" aria-busy={savingCatalog} disabled={savingCatalog} onClick={() => void createSubject()}><Icon name="check" size={20} /></button>
          </div> : null}
        </div>

        <div className="course-builder__section">
          <div className="course-builder__heading"><span>3</span><div><h3>Темы предмета</h3><p>{selectedSubject ? `Настройте темы предмета «${selectedSubject.name}».` : "После выбора предмета здесь появятся его темы."}</p></div></div>
          {subjectId ? <div className="topic-manager">
            <div className="topic-create-panel">
              <label className="course-builder__field"><span>Новая тема <RequiredMark /></span><AutoGrowTextarea className="catalog-autogrow-field catalog-autogrow-field--title" value={newTopic.title} onChange={(event) => setNewTopic((current) => ({ ...current, title: event.target.value }))} maxRows={2} placeholder="Название темы" required /></label>
              <label className="course-builder__field"><span>Описание</span><AutoGrowTextarea className="catalog-autogrow-field catalog-autogrow-field--description" value={newTopic.description} onChange={(event) => setNewTopic((current) => ({ ...current, description: event.target.value }))} maxRows={2} placeholder="Что входит в эту тему" /></label>
              <button type="button" className="icon-button catalog-confirm-button" title="Сохранить тему" aria-label="Сохранить тему" aria-busy={savingCatalog} disabled={savingCatalog} onClick={() => void createTopic()}><Icon name="check" size={20} /></button>
            </div>
            <div className="topic-list" aria-busy={topicsLoading}>
              {topicsLoading ? <div className="topic-list__state"><span className="spinner" />Загружаем темы…</div> : topics.length ? topics.map((topic, index) => <article className={`topic-row${editingTopicId === topic.id ? " is-editing" : ""}`} key={topic.id}>
                <span className="topic-row__number">{index + 1}</span>
                {editingTopicId === topic.id ? <div className="topic-editor">
                  <AutoGrowTextarea className="topic-editor__title" value={topicDraft.title} onChange={(event) => setTopicDraft((current) => ({ ...current, title: event.target.value }))} maxRows={2} aria-label="Название темы" />
                  <AutoGrowTextarea className="topic-editor__description" value={topicDraft.description} onChange={(event) => setTopicDraft((current) => ({ ...current, description: event.target.value }))} maxRows={2} placeholder="Описание темы" aria-label="Описание темы" />
                  <div className="topic-editor__actions"><button type="button" className="icon-button topic-editor-action topic-editor-action--save" title="Сохранить изменения" aria-label="Сохранить изменения темы" aria-busy={savingCatalog} disabled={savingCatalog} onClick={() => void saveTopic(topic)}><Icon name="check" size={20} /></button><button type="button" className="icon-button topic-editor-action topic-editor-action--cancel" title="Отменить изменения" aria-label="Отменить изменения темы" disabled={savingCatalog} onClick={() => setEditingTopicId(null)}><Icon name="close" size={19} /></button></div>
                </div> : <><div className="topic-row__title"><strong>{topic.title}</strong></div><div className="topic-row__description"><small>{topic.description ?? "Без описания"}</small></div><div className="topic-row__actions"><button type="button" className="icon-button" title="Редактировать тему" aria-label={`Редактировать тему «${topic.title}»`} disabled={savingCatalog} onClick={() => startEditingTopic(topic)}><Icon name="edit" size={18} /></button><button type="button" className="icon-button icon-button--danger" title="Удалить тему" aria-label={`Удалить тему «${topic.title}»`} disabled={savingCatalog} onClick={() => void archiveTopic(topic)}><Icon name="trash" size={18} /></button></div></>}
              </article>) : <div className="topic-list__state">Тем пока нет — добавьте первую выше.</div>}
            </div>
          </div> : <div className="course-builder__empty">Выберите или создайте предмет, чтобы управлять темами.</div>}
        </div>

        <div className="course-builder__section">
          <div className="course-builder__heading"><span>4</span><div><h3>Ученики курса</h3><p>Можно сразу зачислить одного или нескольких учеников.</p></div></div>
          {studentsLoading ? <div className="course-builder__empty">Загружаем учеников…</div> : students.length ? <div className="course-student-picker"><div className="course-student-picker__header"><span>Выбрано: {selectedStudentIds.length}</span><button type="button" className="button button--ghost" onClick={() => setSelectedStudentIds(allStudentsSelected ? [] : students.map((student) => student.id))}>{allStudentsSelected ? "Снять выбор" : "Выбрать всех"}</button></div><div className="course-student-picker__grid">{students.map((student) => <label className={selectedStudentIds.includes(student.id) ? "is-selected" : ""} key={student.id}><input type="checkbox" checked={selectedStudentIds.includes(student.id)} onChange={() => toggleStudent(student.id)} /><Avatar name={student.full_name} size="small" /><span><strong>{student.full_name}</strong><small>{student.email}</small></span></label>)}</div></div> : <div className="course-builder__empty">Доступных учеников пока нет. Их можно добавить в курс позже.</div>}
        </div>

        <div className="course-builder__section">
          <div className="course-builder__heading"><span>5</span><div><h3>Дополнительные сведения</h3><p>Эти поля можно оставить пустыми.</p></div></div>
          <div className="course-builder__details">
            <label className="course-builder__field course-builder__field--wide"><span>Описание курса</span><textarea value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Цели курса и формат занятий" /></label>
            <label className="course-builder__field"><span>Дата начала</span><input type="date" value={startsOn} onChange={(event) => setStartsOn(event.target.value)} /></label>
            <label className="course-builder__field"><span>Дата окончания</span><input type="date" min={startsOn || undefined} value={endsOn} onChange={(event) => setEndsOn(event.target.value)} /></label>
            <label className="course-builder__field"><span>Статус после создания</span><select value={courseStatus} onChange={(event) => setCourseStatus(event.target.value as "draft" | "active")}><option value="active">Активен</option><option value="draft">Черновик</option></select></label>
          </div>
        </div>

        <div className="course-builder__footer"><button type="button" className="button button--primary" disabled={savingCourse} onClick={() => void createCourse()}>{savingCourse ? "Создаём курс…" : createdCourse ? "Открыть созданный курс" : "Создать курс"}</button><button type="button" className="button button--soft-danger" onClick={onCancel}>Отмена</button></div>
      </CardBody>
    </Card>
  </>;
}
