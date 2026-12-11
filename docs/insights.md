# Insights (analytics)

Insights are read-only summaries computed on demand from the institution's own data. There are three endpoints, one per
audience. They are what powers the Home pages and the course **Insights** (teachers) and **Progress** (students) tabs.

| Endpoint | Who | Query |
|---|---|---|
| `GET /insights/institution` | Admin | `range` = `30d` (default), `90d`, `term` |
| `GET /insights/course/{course_id}` | the course's teacher, or an Admin | `range` |
| `GET /insights/me` | Student | none |

`term` runs from the earliest course of the current semester to today. An unknown `range` gives `422`. Responses include
`generated_at`; nothing is cached. Request and response shapes are in the OpenAPI document at `/docs`
(schemas `InstitutionInsights`, `CourseInsights`, `StudentInsights`).

## What each view shows

**Institution (Admin Home)**
- Headline counts: students, teachers, admins, inactive members, active courses, enrolments, published assignments and quizzes, submissions and AI calls in the range.
- Seats per course (enrolled vs seats), enrolment trend (new and cumulative per day).
- People using the app: distinct users per day and week from login and session-ping events (the heartbeat the app sends about every 5 minutes while a tab is open).
- Room use: booked hours per week against an assumed teaching window of **08:00 to 18:00, Monday to Saturday**, per room and per weekday.
- Marking backlog: ungraded submissions, graded in the range, average turnaround hours, and the oldest ungraded items by assignment.
- AI use: calls today against the daily quota, by task and by day.
- Quiet courses: active courses with no logins, submissions, announcements or uploads in the range (ten at most).

**Course (teacher or admin)**
- Grade spread: per-student average over graded work in seven bands (0–39, 40–49, 50–59, 60–69, 70–79, 80–89, 90–100), class average and median.
- Assignments: expected vs handed in, late, graded, average, and plagiarism flags where the check is on. Quizzes: attempts, average, and the questions answered correctly least often.
- **Students to check in on** (up to 15), each with the reasons that triggered it:
  - `LOW_AVERAGE`: average under 50 % across at least 2 graded items;
  - `MISSING_WORK`: at least 2 items past their deadline with no submission;
  - `INACTIVE`: nothing recorded for 14 days (or ever).
  It is a prompt for a conversation, not a verdict, and the interface says so.
- Engagement over time (students active, work handed in, tutor questions per day).
- Tutor panel: questions asked, share answered from course material, and the most frequent questions the material could not answer, shown as text with counts ("topics to add material for").

**Student (Progress)**
- Overall average, items handed in, overdue count, per-course progress with a standing against the course (`above`, `near`, `below`, within ±5 points), a trend of recent scores, upcoming work (next ten with days left) and a needs-attention list (overdue or low-score items).

## Privacy and visibility rules

These are enforced in the queries, not just hidden in the UI:

- **Institution scope.** All numbers are scoped to the caller's institution automatically; a teacher or admin asking for another institution's course gets `404`; a student asking for institution insights gets `403` ([multi-tenancy.md](multi-tenancy.md)).
- **Drafts never count.** Draft quizzes and assignments are excluded from every number for every role.
- **Students never see other students.** A student's progress compares them to an anonymous class average, shown only when at least **3** students have graded work in that course. No names, no ranks.
- **Teachers see named students** only in the "students to check in on" table for their own courses, with the reasons.
- **Tutor questions are anonymised.** Teachers see question text and how many times it was asked, never who asked it. Question text is capped and may still contain a name a student typed into the question; treat it as course data.
- **Admins** see institution-wide aggregates and any course's insights; they do not see a student's personal progress view.
- **Search and notifications** follow similar rules (a student cannot find classmates; see [roles-and-permissions.md](roles-and-permissions.md)).

## Limits

- "Answered from material" is inferred from whether a tutor reply carried sources; the exact reply status is not stored per message. Off-topic questions therefore count as "not in the material".
- The tutor analysis reads at most 5,000 messages in the range; the students-to-check-in list is capped at 15.
- Active-user counts rely on the app being open (session pings) and on logins, so a person using only the API is counted by logins alone.
- Room utilisation assumes the fixed teaching window above; a school that teaches outside it will read as under-utilised.
- Timestamps use UTC days.
- Measured cost on the largest demo institution (67 members, ten weeks of activity) was about 80–160 ms per institution insights call and about 120 ms per course call in testing; numbers will change with data size.
