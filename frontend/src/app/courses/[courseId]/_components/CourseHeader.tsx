"use client";

import Link from "next/link";
import { Course, User } from "@/lib/api";
import Button from "../../../_components/Button";
import { scheduleSummary } from "../../../_lib/schedule";
import { personName } from "../_lib/format";
import MeetingLink from "./MeetingLink";

type Props = {
  course: Course;
  user: User;
  onOtherClasses: () => void;
  onMeetingChange: (url: string | null) => void;
};

/** Course name, who teaches it, when and where. One quiet block above the tabs. */
export default function CourseHeader({ course, user, onOtherClasses, onMeetingChange }: Props) {
  const canEditLink = user.role === "Admin" || (user.role === "Faculty" && course.instructor_id === user.id);
  const term = [course.semester, course.year].filter(Boolean).join(" ");
  return (
    <header className="mb-4">
      <Link href="/courses" className="text-sm font-semibold text-blue-700 underline">← All courses</Link>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-3xl font-semibold leading-tight">{course.name}</h1>
          <p className="mt-1 text-sm text-gray-800">
            {course.instructor ? personName(course.instructor) : "No teacher assigned"}
            {term && <> · {term}</>}
          </p>
          <p className="text-sm text-gray-800">{scheduleSummary(course)}</p>
          {course.prerequisite_names && <p className="mt-1 text-sm text-gray-700">Prerequisites: {course.prerequisite_names}</p>}
          <MeetingLink courseId={course.id} url={course.meeting_url} canEdit={canEditLink} onChange={onMeetingChange} />
        </div>
        {user.role !== "Faculty" && <Button label="Other classes of this course" color="white" small onClick={onOtherClasses} />}
      </div>
    </header>
  );
}
