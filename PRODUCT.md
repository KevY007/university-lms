# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Three roles, each with a distinct job:
- **Admin** (school or academy office staff): creates courses and rooms, sets timings, assigns teachers, registers students, watches usage.
- **Teacher** (including independent tutors): uploads material, creates quizzes and assignments by hand or with AI, grades, announces, moderates the course chat.
- **Student**: enrols or is registered, reads course content, checks the timetable, submits work, joins the course chat, asks the AI tutor.

Primary customers: private schools, tuition academies, colleges, training centres and independent tutors, initially serving O/A Levels, Matric and Intermediate students. Mostly desktop at an office or a teacher's desk; students often on phones.

## Product Purpose
One web platform with role-based access and an AI layer built in, replacing the mix of WhatsApp groups, file links, spreadsheets and separate websites that small institutions use today. Admins get visibility, teachers stop spending hours on repetitive work, students get help outside class. Success: an institution runs its day-to-day teaching through it, and teachers trust what the AI produces.

## Positioning
All-in-one, and the AI answers only from the teacher's own uploaded material. Teachers stay in control of what students see (AI drafts need teacher approval before publishing). Simple and affordable compared to enterprise LMS products (Moodle needs heavy setup, Canvas is scoped for large institutions) and unlike standalone AI tutors, which are not connected to the teacher's content or admin tools.

## Operating Context
Course content is documents, audio, video and images. Timetables depend on rooms and per-day timings with clash detection. Each course has its own chatroom. Institutions have little IT staff; setup must be simple. The product runs on free-tier infrastructure during development.

## Capabilities and Constraints
- Roles and login; course, room and timing management; content upload; enrolment (admin registration and optional student self-registration); per-course chatrooms and announcements; AI tutor; AI quiz and assignment generator with teacher approval before publishing; basic assignments with grading; dashboards.
- AI tutor retrieves only from courses the student is enrolled in, cites the source material, and says so when the answer is not in the material.
- Typed-document plagiarism check between submissions to the same assignment.
- Provider-agnostic LLM layer (free-tier providers); stack is a rough choice, not a requirement.
- Not in scope for now: subscriptions and billing, a marketing site, and branding beyond each institution's name and logo.
- Handwriting verification (baseline enrolment, writer verification, OCR, review pages) exists as a per-institution add-on, off by default and switched on only by the platform admin. Typed-document plagiarism checking is not part of the add-on.
- Multi-institution: one deployment hosts many institutions, fully isolated from each other; a platform admin sits above them.

## Brand Commitments
Name: UniLMS, short form ULMS. Needs its own logo. Must carry no reference to any previous product name, to the people who built it, or to the circumstances under which it was made.

## Evidence on Hand
No customers, testimonials, benchmarks or pricing exist; do not invent any. The UniLMS logo lives in `frontend/public/` (`logo.svg`, `logo.png`, `og-image.png`) and the app icons in `frontend/src/app/`; each institution can upload its own logo.

## Product Principles
- The teacher is in control: AI proposes, the teacher approves.
- Answers are grounded: say where an answer came from, or say it is not in the material.
- One place for the whole institution: no feature requires leaving for a spreadsheet or a chat group.
- Simple enough for a small academy to adopt without an IT department.
- Free-tier friendly: degrade gracefully when an AI provider is rate-limited.

## Accessibility & Inclusion
Students may be on low-end phones and slow connections; readable contrast and large touch targets matter. English UI; names and content may include other scripts.
