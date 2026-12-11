# Roles and permissions

Four kinds of people use the API. Three of them live inside one institution; the fourth sits above all institutions.

| Role | Stored as | Belongs to | Reaches |
|---|---|---|---|
| **Platform admin** | `users.is_platform_admin = true`, no institution | the deployment | only `/platform/*`, `/users/me/`, `/auth/*`; inside an institution only through an audited support session |
| **Admin** | role `Admin` | one institution | everything inside that institution |
| **Teacher** | role `Faculty` | one institution | their own courses, plus read access described below |
| **Student** | role `Student` | one institution | courses they are enrolled in |

The API and database keep the value `Faculty`; the interface shows it as **Teacher**. Another institution's objects never
exist for any role: ids from another institution answer `404` ([multi-tenancy.md](multi-tenancy.md)).

How to read the tables: **yes** = allowed; **own** = only for courses the person teaches (Teacher) or their own records (Student);
**enrolled** = a student who is registered in the course; **—** = refused (`403`). Route-level guards come from
`RoleChecker`/`get_platform_admin` and are listed per route in [api.md](api.md); the per-resource rules below live inside the handlers.
Everything here was read from the routers; where a rule is a known gap rather than a design choice it is marked **Note**.

## Platform (`/platform/*`)

| Action | Platform admin | Admin / Teacher / Student |
|---|---|---|
| List, create, edit, suspend, reactivate, delete institutions; set limits, plan, AI switch, add-ons | yes | — |
| Enter an institution (60-minute support token) | yes | — |
| Platform overview, settings (signup switch), platform audit log | yes | — |

Public (no login): `GET /public/config`, `GET /public/institutions/{slug}`, `POST /auth/login`, `/auth/refresh`,
`/auth/accept-invite`, and `POST /auth/register-institution` (only while the platform allows signup).

## Institution administration

| Action | Admin | Teacher | Student |
|---|---|---|---|
| Read the institution profile (`GET /institution`) | yes | yes | yes |
| Edit profile, logo, settings (AI switch, semester, registration window), usage, CSV exports | yes | — | — |
| Change add-ons | — (read-only; `403`) | — | — |
| Members: list, create, edit, change role, deactivate, reactivate, reset password, delete, invites, CSV import | yes | — | — |
| View a user profile (`GET /users/{id}/`) | yes | yes | own only |
| Change own name and password | yes | yes | yes |
| Rooms: list, availability, occupancy, read | yes (also sees inactive rooms) | yes | yes |
| Rooms: create, edit, delete | yes | — | — |
| Semester: read current | yes | yes | yes |
| Semester: advance, toggle registration | yes | — | — |
| Activity log: whole institution | yes | — | — |
| Activity log, course view and stats | yes | own courses | — |
| Teacher reviews: moderate, resolve disputes, matrix, AI scan | yes | — | — |
| Teacher reviews: see own profile and course summaries, file a dispute | yes | own | — |
| Teacher reviews: submit a review (only for a course they were enrolled in) | — | — | yes |

Guards that always apply to members: the last active Admin cannot be demoted, deactivated or deleted; an admin cannot
demote or deactivate themselves; creating members respects the institution's `max_users`; a user with data is deactivated,
not deleted.

## Courses and enrolment

| Action | Admin | Teacher | Student |
|---|---|---|---|
| Course catalogue and course detail (`GET /courses`, `/courses/{id}`) | yes | yes | yes (names, teacher, schedule; content stays gated) |
| Create, edit, delete a course; clash check | yes | — | — |
| Enrol or unenrol someone (`/courses/{id}/enroll/{user}`), register, delete a registration | yes | — | — |
| Self-register while the registration window is open | — | — | yes |
| Unregister themselves | yes | yes | yes (own registration) |
| See a course's student list | yes | own | — |
| Gradebook | yes | own | — |
| Set the class meeting link | yes | own | — (they can see it when enrolled) |
| Learning objectives: create, edit, delete, link to quizzes and assignments | yes | own | — |
| Learning objectives, objective attainment and roadmap: read | yes | own | enrolled |
| Course roadmap: parse an outline (AI), edit weeks | yes (clearing the whole roadmap is Admin only) | own | — |

The meeting link is returned as `null` unless the viewer is the course's teacher, an admin, or an enrolled student.
A student who is enrolled in one section of a course name can also read the assignments, quizzes, materials and file list of the other
current-term sections of the same name (timeline access); this is the only case where non-enrolled students see course work.
Beyond the catalogue, a course's data is reached only by its own teacher, an admin, or students enrolled in it; a teacher of another
course gets `403` (or `404` for resource ids such as files, submissions and comments). One shared helper, `app/core/course_access.py`, decides this.

## Content, assessment and plagiarism

| Action | Admin | Teacher | Student |
|---|---|---|---|
| Upload course material | yes | own course | — |
| Upload a non-material attachment (chat file, submission file) | yes | own course | enrolled |
| List and open course files (including `/api/files/...`) | all | own course | enrolled; staff-only files and other students' submission files hidden |
| Edit an upload | any | own uploads only | — |
| Delete an upload | any | uploads in own course, or their own | — |
| Comment on a file, reply, like, report | yes | own course | enrolled, on files they may open (never on another student's submission) |
| Pin or highlight a comment | yes | own course | — |
| Create assignments or quizzes | yes | own course | — |
| Publish or unpublish an assignment or quiz | yes | own course | — (`400` to unpublish after submissions) |
| See **draft** assignments and quizzes | yes | own course | never (`404`) |
| Edit or delete assignments and quizzes | yes | own course | — |
| Submit to an assignment or quiz | — | — | yes |
| See submissions to an assignment or quiz | yes | own course | own only |
| Grade a submission | yes | own course | — |
| Delete a submission | yes | own course | own only |
| Quiz correct answers | yes | yes | hidden |
| Quiz plagiarism report | yes | own course | — |
| Typed-document plagiarism score on submissions | yes | own course | own submission |

## Announcements, chat and AI

| Action | Admin | Teacher | Student |
|---|---|---|---|
| Post or delete an announcement | yes | own course | — |
| Read announcements | yes | own course | enrolled |
| Course chatroom: read, post, upload files | yes | own course | enrolled |
| Chatroom: delete any message, pin, create or close polls, post announcements | yes | own course | — (they may delete their own messages) |
| Vote in a poll | yes | own course | enrolled |
| AI tutor sessions and messages | any course | own course (as "Coach") | enrolled |
| Voice transcription for the tutor | yes | yes | yes |
| Generate AI quizzes, assignments, exams (drafts) | — (`403`) | own course | — |
| Check which PDFs a course has for generation | yes | own | — |
| Practice quiz (ungraded, not stored) | yes | own course | enrolled |

AI endpoints additionally require the institution's AI switches and quota to allow the call and the user's per-minute limit
([ai.md](ai.md)). Only teachers, not admins, can *generate* course content with AI; admins can publish, edit and delete it.

## Insights, search, notifications

| Action | Admin | Teacher | Student |
|---|---|---|---|
| Institution insights (`/insights/institution`) | yes | — | — |
| Course insights (`/insights/course/{id}`) | yes | own course | — |
| Personal progress (`/insights/me`) | — | — | yes |
| Search | whole institution (people with email) | own courses, their students, staff | enrolled and registerable courses, materials and announcements, teachers of their courses, never other students |
| Notifications | institution events | grading and course events | course events |

See [insights.md](insights.md) for the privacy rules behind these numbers.

## Add-on: handwriting verification

Every route below requires the add-on to be enabled for the institution (otherwise `403`).

| Action | Admin | Teacher | Student |
|---|---|---|---|
| Enrol baseline samples, delete own pending or rejected sample | — | — | yes |
| Own enrolment status | yes | yes | yes |
| Another student's enrolment status | yes | students of their courses | — |
| Approve or disapprove a baseline sample | yes | — | — |
| Delete any baseline sample | yes | — | — |
| View a baseline image (also through `/api/files`) | yes | students of their courses | — |
| Run analysis for a submission or a whole assignment | yes | own course | — |
| Forensic report for a submission | yes | own course | own submission |
| Comparison data, course statistics, flagged submissions | yes | own course | — |
| Read handwriting settings | yes | yes | — |
| Change or reset handwriting settings | yes | — | — |

Handwriting routes check course ownership, not just the role: a teacher reaches reports, comparison data, analysis,
statistics and flagged lists only for courses they teach, and a student's enrolment status or baseline image only for a
student enrolled in one of their courses (otherwise `404`/`403`). The original project checked the role only.

## Known quirks worth remembering

- The course catalogue is readable by every member; enrolment gates the content, not the listing.
- `GET /users/{id}/` lets any teacher read any member's profile of the same institution (names and role, no course data).
- A submission can only point at the student's own upload in that course (anything else answers `404`); only the uploader, the course's teacher and admins can ever open it.
- Students enrolled in one section can read assessments and materials of other current-term sections with the same course name (timeline access, above).
