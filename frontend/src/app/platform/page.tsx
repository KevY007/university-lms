"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import SectionMain from "../_components/Section/Main";
import SectionTitleLineWithButton from "../_components/Section/TitleLineWithButton";
import StatStrip from "../_components/StatStrip";
import EmptyState from "../_components/EmptyState";
import Button from "../_components/Button";
import { SkeletonRows } from "../_components/Skeleton";
import { Notice } from "../_components/Fields";
import { platform } from "@/lib/tenancy";
import type { InstitutionWithStats, PlatformOverview } from "@/lib/tenancy";
import { formatDate, relativeTime } from "../_lib/dates";
import { plural } from "../_lib/schedule";
import { ApiError } from "@/lib/api";

export default function PlatformOverviewPage() {
  const [overview, setOverview] = useState<PlatformOverview | null>(null);
  const [recent, setRecent] = useState<InstitutionWithStats[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([platform.overview(), platform.listInstitutions({ page: 1, size: 5 })])
      .then(([o, l]) => {
        setOverview(o);
        setRecent(l.items);
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "The overview could not be loaded."))
      .finally(() => setLoading(false));
  }, []);

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Overview" description="Everything running on this deployment." main>
        <Button href="/platform/institutions" label="Manage institutions" color="info" />
      </SectionTitleLineWithButton>

      {error && <Notice kind="error">{error}</Notice>}
      {loading && <SkeletonRows rows={3} />}

      {overview && (
        <>
          <StatStrip
            stats={[
              { label: "Institutions", value: overview.institutions_total, hint: `${overview.institutions_active} active · ${overview.institutions_suspended} suspended` },
              { label: "People", value: overview.users.total, hint: `${plural(overview.users.admins, "admin")} · ${plural(overview.users.teachers, "teacher")} · ${plural(overview.users.students, "student")}` },
              { label: "Courses", value: overview.courses },
              { label: "AI calls today", value: overview.ai_calls_today, hint: `${overview.ai_calls_30d} in 30 days` },
              { label: "New in 30 days", value: overview.new_institutions_30d, hint: "institutions" },
            ]}
          />

          <section aria-labelledby="recent-h">
            <div className="mb-2 flex items-end justify-between">
              <h2 id="recent-h" className="text-xl font-semibold">Most recent institutions</h2>
              <Link href="/platform/institutions" className="text-sm font-medium text-accent underline">
                See all
              </Link>
            </div>
            {recent.length === 0 ? (
              <EmptyState title="No institutions yet" action={<Button href="/platform/institutions" label="Add the first one" color="info" />}>
                Institutions register themselves when signup is on, or you can add one for them.
              </EmptyState>
            ) : (
              <ul className="divide-y divide-gray-200 rounded-xl border border-gray-200 bg-white">
                {recent.map((i) => (
                  <li key={i.id}>
                    <Link href={`/platform/institutions/${i.id}`} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 hover:bg-gray-100">
                      <span>
                        <span className="font-medium text-ink">{i.name}</span>
                        <span className="ml-2 text-sm text-gray-700">/{i.slug}</span>
                        {!i.is_active && <span className="ml-2 text-sm font-medium text-red-700">Suspended</span>}
                      </span>
                      <span className="text-sm text-gray-700">
                        {i.stats.users.total} people · {i.stats.courses} courses · joined {formatDate(i.created_at)} · active {relativeTime(i.stats.last_activity)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </SectionMain>
  );
}
