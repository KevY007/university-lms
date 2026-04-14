"use client";

import { mdiCalendarClock, mdiCog } from "@mdi/js";
import SectionMain from "../../../_components/Section/Main";
import SectionTitleLineWithButton from "../../../_components/Section/TitleLineWithButton";
import CardBox from "../../../_components/CardBox";
import Button from "../../../_components/Button";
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

  if (loading) return <SectionMain><p>Loading...</p></SectionMain>;
  if (!config) return <SectionMain><p>Failed to load configuration.</p></SectionMain>;

  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiCog} title="Semester Configuration" main />

      {error && (
        <div className="mb-4 bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded relative">
          <span className="block sm:inline">{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <CardBox className="flex flex-col gap-4">
          <h2 className="text-xl font-bold border-b pb-2">Current Semester Overview</h2>
          <div className="flex flex-col gap-2">
            <span className="text-sm text-gray-500 uppercase tracking-wide">Active Term</span>
            <span className="text-3xl font-black">{config.current_semester} {config.current_year}</span>
          </div>

          <div className="mt-8 border-t pt-4">
            <h3 className="text-lg font-semibold mb-2">Advance Semester Engine</h3>
            <p className="text-sm text-gray-600 dark:text-gray-400 mb-4">
              Advancing the semester will immediately deactivate all currently active courses and shift the global term state forward (e.g., Spring to Summer). 
              This is a permanent operation.
            </p>
            <Button
              color="danger"
              icon={mdiCalendarClock}
              label={`Advance from ${config.current_semester} ${config.current_year}`}
              onClick={() => setIsAdvanceModalActive(true)}
            />
          </div>
        </CardBox>

        <CardBox className="flex flex-col gap-4">
          <h2 className="text-xl font-bold border-b pb-2">Student Self-Registration</h2>
          <div className="flex flex-col gap-2">
            <span className="text-sm text-gray-500 uppercase tracking-wide">Status</span>
            <span className={`text-2xl font-black ${config.is_self_registration_open ? 'text-green-600' : 'text-red-500'}`}>
              {config.is_self_registration_open ? "OPEN" : "CLOSED"}
            </span>
          </div>

          <div className="mt-8 border-t pt-4">
            <h3 className="text-lg font-semibold mb-2">Registration Control</h3>
            <p className="text-sm text-gray-600 dark:text-gray-400 mb-4">
              Toggle whether students can freely enroll themselves in available courses. 
              Close this after the add/drop period ends.
            </p>
            <Button
              color={config.is_self_registration_open ? "warning" : "success"}
              label={config.is_self_registration_open ? "Close Registrations" : "Open Registrations"}
              onClick={handleToggleRegistration}
            />
          </div>
        </CardBox>
      </div>

      <CardBoxModal
        title="Confirm Semester Advance"
        buttonColor="danger"
        buttonLabel="Yes, Advance Semester"
        isActive={isAdvanceModalActive}
        onConfirm={handleAdvanceSemester}
        onCancel={() => setIsAdvanceModalActive(false)}
      >
        <p>Are you absolutely sure you want to advance the semester?</p>
        <p className="text-red-600 font-bold mt-2">
          This will deactivate all existing '{config.current_semester} {config.current_year}' courses immediately.
        </p>
      </CardBoxModal>
    </SectionMain>
  );
}
