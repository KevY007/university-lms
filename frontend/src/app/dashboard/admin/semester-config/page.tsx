"use client";

import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import Button from "../../../_components/Button";
import EmptyState from "../../../_components/EmptyState";
import { SkeletonRows } from "../../../_components/Skeleton";
import { useEffect, useState } from "react";
import { 
  fetchCurrentSemester, 
  advanceSemester, 
  toggleSelfRegistration,
  SemesterConfig,
  ApiError 
} from "@/lib/api";
import CardBoxModal from "../../../_components/CardBox/Modal";

export default function AdminSemesterConfigPage() {
  const [config, setConfig] = useState<SemesterConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isAdvanceModalActive, setIsAdvanceModalActive] = useState(false);

  const loadData = async () => {
    try {
      setLoading(true);
      const data = await fetchCurrentSemester();
      setConfig(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load config");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleToggleRegistration = async () => {
    try {
      if (!config) return;
      const targetState = !config.is_self_registration_open;
      const updated = await toggleSelfRegistration(targetState);
      setConfig(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to toggle registration");
    }
  };

  const handleAdvanceSemester = async () => {
    try {
      await advanceSemester();
      await loadData();
      setIsAdvanceModalActive(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to advance semester");
    }
  };

  if (loading) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Terms and registration" main />
        <CardBox><SkeletonRows rows={3} /></CardBox>
      </SectionMain>
    );
  }
  if (!config) {
    return (
      <SectionMain>
        <SectionTitleLineWithButton title="Terms and registration" main />
        <EmptyState title="The semester settings could not be loaded">{error ?? "Refresh the page to try again."}</EmptyState>
      </SectionMain>
    );
  }

  const open = config.is_self_registration_open;

  return (
    <SectionMain>
      <SectionTitleLineWithButton title="Terms and registration" description="The current term, who can register, and rolling over to the next term." main />

      {error && (
        <div role="alert" className="mb-4 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      <CardBox>
        <div className="divide-y divide-gray-200">
          <section className="pb-6">
            <h2 className="text-xl font-semibold">Current term</h2>
            <p className="mt-2 font-serif text-3xl font-semibold">
              {config.current_semester} {config.current_year}
            </p>
          </section>

          <section className="py-6">
            <h2 className="text-xl font-semibold">Student self-registration</h2>
            <p className="mt-2 flex items-center gap-2 text-lg font-semibold">
              <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${open ? "bg-green-600" : "bg-red-600"}`} />
              <span className={open ? "text-green-700" : "text-red-700"}>{open ? "Open" : "Closed"}</span>
            </p>
            <p className="mt-2 max-w-prose text-sm text-gray-700">
              While open, students can enrol themselves in available courses. Close it once the add and drop period ends;
              administrators can still enrol students by hand.
            </p>
            <div className="mt-4">
              <Button
                color="white"
                label={open ? "Close registration" : "Open registration"}
                onClick={handleToggleRegistration}
              />
            </div>
          </section>

          <section className="pt-6">
            <h2 className="text-xl font-semibold">Advance to the next term</h2>
            <p className="mt-2 max-w-prose text-sm text-gray-700">
              Advancing deactivates every course that is currently active and moves the current term forward
              (for example, Spring to Summer). This cannot be undone.
            </p>
            <div className="mt-4">
              <Button
                color="danger"
                outline
                label={`Advance from ${config.current_semester} ${config.current_year}`}
                onClick={() => setIsAdvanceModalActive(true)}
              />
            </div>
          </section>
        </div>
      </CardBox>

      <CardBoxModal
        title="Advance to the next term?"
        buttonColor="danger"
        buttonLabel="Advance term"
        isActive={isAdvanceModalActive}
        onConfirm={handleAdvanceSemester}
        onCancel={() => setIsAdvanceModalActive(false)}
      >
        <p>
          Every active <strong>{config.current_semester} {config.current_year}</strong> course will be deactivated
          immediately, and the current term moves forward. This cannot be undone.
        </p>
      </CardBoxModal>
    </SectionMain>
  );
}
