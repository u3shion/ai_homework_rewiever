export type UserRole = "student" | "teacher" | "admin";

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  avatar_url: string | null;
  created_at: string;
}

export interface Session {
  user: User;
}

export type CourseStatus = "draft" | "active" | "completed" | "archived";
export type LessonStatus = "scheduled" | "in_progress" | "completed" | "cancelled";
export type RecipientStatus =
  | "assigned"
  | "in_progress"
  | "submitted"
  | "in_review"
  | "changes_requested"
  | "graded";

export interface Course {
  id: string;
  subject_id: string;
  teacher_id: string;
  created_by_id: string;
  title: string;
  description: string | null;
  status: CourseStatus;
  starts_on: string | null;
  ends_on: string | null;
  created_at: string;
  updated_at: string;
}

export interface Subject {
  id: string;
  owner_id: string;
  name: string;
  description: string | null;
  color: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface CourseStudent {
  student: User;
  status: "active" | "paused" | "completed" | "removed";
  enrolled_at: string;
  ended_at: string | null;
}

export interface DashboardLesson {
  id: string;
  course_id: string;
  course_title: string;
  title: string;
  scheduled_start_at: string;
  scheduled_end_at: string;
  status: LessonStatus;
}

export interface StudentDashboardCourse {
  id: string;
  title: string;
  status: CourseStatus;
  subject_id: string;
  subject_name: string;
  subject_color: string | null;
  teacher_id: string;
  teacher_name: string;
  enrollment_status: "active" | "paused" | "completed" | "removed";
  next_lesson_at: string | null;
  pending_assignment_count: number;
  board_count: number;
}

export interface StudentDashboardAssignment {
  id: string;
  course_id: string;
  course_title: string;
  title: string;
  due_at: string | null;
  recipient_status: RecipientStatus;
  is_overdue: boolean;
}

export interface StudentDashboardPlanItem {
  id: string;
  plan_id: string;
  course_id: string;
  course_title: string;
  title: string;
  kind: "review" | "practice" | "assessment";
  priority: "low" | "medium" | "high";
  status: "todo" | "in_progress" | "completed" | "skipped";
  estimated_minutes: number;
  due_at: string | null;
}

export interface StudentDashboard {
  student_id: string;
  summary: {
    course_count: number;
    upcoming_lesson_count: number;
    pending_assignment_count: number;
    overdue_assignment_count: number;
    learning_plan_item_count: number;
  };
  courses: StudentDashboardCourse[];
  upcoming_lessons: DashboardLesson[];
  assignments: StudentDashboardAssignment[];
  learning_plan_items: StudentDashboardPlanItem[];
}

export interface TeacherDashboardCourse {
  id: string;
  title: string;
  status: CourseStatus;
  subject_id: string;
  subject_name: string;
  subject_color: string | null;
  student_count: number;
  upcoming_lesson_count: number;
  review_queue_count: number;
  board_count: number;
}

export interface TeacherDashboardReviewItem {
  submission_id: string;
  assignment_id: string;
  assignment_title: string;
  course_id: string;
  course_title: string;
  student_id: string;
  student_name: string;
  submitted_at: string;
  recipient_status: RecipientStatus;
}

export interface TeacherDashboard {
  teacher_id: string;
  summary: {
    course_count: number;
    student_count: number;
    upcoming_lesson_count: number;
    review_queue_count: number;
  };
  courses: TeacherDashboardCourse[];
  upcoming_lessons: DashboardLesson[];
  review_queue: TeacherDashboardReviewItem[];
}

export interface Lesson {
  id: string;
  course_id: string;
  created_by_id: string;
  title: string;
  description: string | null;
  scheduled_start_at: string;
  scheduled_end_at: string;
  actual_started_at: string | null;
  actual_ended_at: string | null;
  status: LessonStatus;
  created_at: string;
  updated_at: string;
}

export interface LessonPlanItem {
  id: string;
  lesson_id: string;
  title: string;
  position: number;
  is_completed: boolean;
  completed_at: string | null;
  created_at: string;
}

export interface Topic {
  id: string;
  subject_id: string;
  parent_id: string | null;
  title: string;
  description: string | null;
  position: number;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface LessonParticipant {
  user: User;
  role: "teacher" | "student";
  attendance_status: "planned" | "present" | "absent" | "late";
}

export interface LessonVideoCall {
  provider: "livekit";
  external_id: string;
  join_url: string;
  created_at: string;
}

export interface LessonVideoCallToken {
  provider: "livekit";
  server_url: string;
  room_name: string;
  token: string;
}

export interface LessonDetails extends Lesson {
  plan_items: LessonPlanItem[];
  topics: Array<{ topic: Topic; goal: "introduce" | "practice" | "review" | "assess" }>;
  participants: LessonParticipant[];
  video_call: LessonVideoCall | null;
}

export interface LessonRecording {
  id: string;
  lesson_id: string;
  uploaded_by_id: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  duration_seconds: number | null;
  status: "uploaded" | "queued" | "processing" | "transcribing" | "ready" | "failed";
  processing_error: string | null;
  consent_confirmed_at: string;
  created_at: string;
  updated_at: string;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
  avg_logprob: number | null;
  no_speech_probability: number | null;
  speaker_label: string | null;
}

export interface TranscriptSpeaker {
  speaker_label: string;
  user_id: string | null;
  display_name: string | null;
  role: UserRole | null;
}

export interface LessonTranscript {
  id: string;
  recording_id: string;
  provider: string;
  model_name: string;
  language: string | null;
  language_probability: number | null;
  duration_seconds: number | null;
  text: string;
  segments: TranscriptSegment[];
  diarization_provider: string | null;
  diarization_model_name: string | null;
  diarized_at: string | null;
  speaker_revision: number;
  speakers: TranscriptSpeaker[];
  created_at: string;
  updated_at: string;
}

export interface LessonDifficulty {
  title: string;
  description: string;
  evidence: string;
  start_seconds: number | null;
  end_seconds: number | null;
  severity: number;
}

export interface LessonTimeAllocation {
  activity: string;
  minutes: number;
  evidence: string;
}

export interface LessonTopicAssessment {
  id: string;
  topic_id: string | null;
  topic_title: string;
  mastery_score: number | null;
  confidence: number;
  evidence: string[];
  needs_review: boolean;
}

export interface LessonAnalysisPlanItem {
  title: string;
  description: string;
  priority: "high" | "medium" | "low";
  estimated_minutes: number;
  topic_id: string | null;
}

export interface LessonAnalysis {
  id: string;
  lesson_id: string;
  transcript_id: string;
  student_id: string;
  provider: string;
  model_name: string;
  prompt_version: string;
  transcript_speaker_revision: number;
  summary: string;
  key_points: string[];
  strengths: string[];
  difficulties: LessonDifficulty[];
  time_allocation: LessonTimeAllocation[];
  topic_assessments: LessonTopicAssessment[];
  recommendations: string[];
  learning_plan: LessonAnalysisPlanItem[];
  limitations: string[];
  created_at: string;
  updated_at: string;
}

export interface Assignment {
  id: string;
  course_id: string;
  created_by_id: string;
  target_student_id: string | null;
  source_learning_plan_item_id: string | null;
  title: string;
  description: string | null;
  instructions: string | null;
  status: "draft" | "published" | "closed" | "archived";
  due_at: string | null;
  max_score: string;
  max_attempts: number;
  published_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface AssignmentListItem extends Assignment {
  course_title: string;
}

export type AssignmentItemType = "text" | "file" | "test" | "code";

export interface AssignmentItem {
  id: string;
  assignment_id: string;
  item_type: AssignmentItemType;
  title: string;
  prompt: string;
  position: number;
  max_score: string;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AssignmentItemAuthor extends AssignmentItem {
  reference_answer: Record<string, unknown> | null;
}

export interface AssignmentCriterion {
  id: string;
  assignment_id: string;
  item_id: string | null;
  library_criterion_id: string | null;
  title: string;
  description: string | null;
  position: number;
  max_score: string;
  created_at: string;
  updated_at: string;
}

export interface AssignmentCriterionAuthor extends AssignmentCriterion {
  guidance: string | null;
}

export interface CourseCriterion {
  id: string;
  course_id: string;
  created_by_id: string;
  title: string;
  description: string | null;
  guidance: string | null;
  max_score: string;
  usage_count: number;
  created_at: string;
  updated_at: string;
}

export interface AssignmentDetails extends Assignment {
  items: AssignmentItem[];
  criteria: AssignmentCriterion[];
  topics: Topic[];
  recipient_status: RecipientStatus | null;
  is_overdue: boolean;
}

export interface AssignmentRecipient {
  student: User;
  status: RecipientStatus;
  assigned_at: string;
  last_activity_at: string | null;
  completed_at: string | null;
  is_overdue: boolean;
}

export interface AssignmentAuthoringDetails extends Assignment {
  items: AssignmentItemAuthor[];
  criteria: AssignmentCriterionAuthor[];
  topics: Topic[];
  recipients: AssignmentRecipient[];
}

export interface Submission {
  id: string;
  assignment_id: string;
  student_id: string;
  attempt_number: number;
  status: "draft" | "submitted" | "superseded";
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SubmissionAnswer {
  id: string;
  submission_id: string;
  item_id: string;
  content: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface SubmissionAttachment {
  id: string;
  submission_id: string;
  answer_id: string | null;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  created_at: string;
}

export interface SubmissionDetails extends Submission {
  answers: SubmissionAnswer[];
  attachments: SubmissionAttachment[];
}

export interface CriterionScore {
  review_id: string;
  criterion_id: string;
  score: string;
  comment: string | null;
}

export interface ReviewComment {
  id: string;
  review_id: string;
  item_id: string | null;
  answer_id: string | null;
  author_user_id: string | null;
  source: "teacher" | "ai";
  kind: "error" | "inaccuracy" | "strength" | "suggestion";
  status: "draft" | "accepted" | "rejected";
  body: string;
  anchor: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface ReviewDetails {
  id: string;
  submission_id: string;
  reviewer_id: string;
  status: "draft" | "changes_requested" | "published";
  total_score: string;
  summary: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
  scores: CriterionScore[];
  comments: ReviewComment[];
}

export interface AIReviewCriterionAssessment {
  criterion_id: string;
  suggested_score: string | null;
  confidence: number;
  rationale: string;
  evidence: string[];
  needs_review: boolean;
}

export interface AIReviewFinding {
  id: string;
  item_id: string | null;
  answer_id: string | null;
  kind: ReviewComment["kind"];
  body: string;
  evidence: string | null;
  confidence: number;
}

export interface AIReviewDraft {
  id: string;
  submission_id: string;
  provider: string;
  model_name: string;
  prompt_version: string;
  status: "draft" | "applied";
  suggested_total_score: string | null;
  summary: string;
  strengths: string[];
  criterion_assessments: AIReviewCriterionAssessment[];
  findings: AIReviewFinding[];
  recommendations: string[];
  limitations: string[];
  applied_at: string | null;
  applied_review_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface BackgroundJob {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed" | "cancelled";
  result: Record<string, unknown> | null;
  attempts: number;
  max_attempts: number;
  last_error: string | null;
  available_at: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Board {
  id: string;
  course_id: string | null;
  course_title: string | null;
  student_id: string;
  student_ids: string[];
  created_by_id: string;
  updated_by_id: string;
  title: string;
  scope: "shared" | "personal";
  status: "active" | "archived";
  state_version: number;
  created_at: string;
  updated_at: string;
}

export interface BoardDetails extends Board {
  state: Record<string, unknown>;
}

export interface BoardRevision {
  id: string;
  board_id: string;
  version: number;
  saved_by_id: string;
  saved_by_name: string;
  created_at: string;
}

export interface MasteryTopic {
  topic_id: string;
  title: string;
  mastery_score: number | null;
  confidence: number;
  trend: "improving" | "stable" | "declining" | "insufficient_data";
  evidence_count: number;
  lesson_evidence_count: number;
  homework_evidence_count: number;
  needs_attention: boolean;
  last_activity_at: string | null;
}

export interface MasteryProfile {
  course_id: string;
  student_id: string;
  overall_score: number | null;
  overall_confidence: number;
  topics: MasteryTopic[];
  priority_topic_ids: string[];
  recommendations: string[];
  generated_at: string;
}

export interface LearningPlan {
  id: string;
  course_id: string;
  student_id: string;
  version: number;
  status: "draft" | "published" | "archived";
  title: string;
  summary: string;
  objective: string;
  provider: string;
  model_name: string;
  prompt_version: string;
  limitations: string[];
  published_at: string | null;
  published_by_id: string | null;
  items: LearningPlanItem[];
  created_at: string;
  updated_at: string;
}

export interface LearningPlanItem {
  id: string;
  plan_id: string;
  topic_id: string | null;
  kind: "review" | "practice" | "assessment";
  source: "ai" | "teacher";
  title: string;
  description: string;
  expected_outcome: string;
  priority: "low" | "medium" | "high";
  estimated_minutes: number;
  due_at: string | null;
  position: number;
  status: "todo" | "in_progress" | "completed" | "skipped";
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}
