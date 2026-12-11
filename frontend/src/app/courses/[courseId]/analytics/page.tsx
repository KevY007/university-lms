"use client";

import { useEffect } from "react";
import { useParams, useRouter } from "next/navigation";

/** Analytics now lives in the course's Insights tab; keep old links working. */
export default function AnalyticsRedirect() {
  const { courseId } = useParams();
  const router = useRouter();
  useEffect(() => {
    router.replace(`/courses/${courseId}?tab=insights`);
  }, [courseId, router]);
  return null;
}
