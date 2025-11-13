"use client";

import { mdiAccountGroup } from "@mdi/js";
import SectionMain from "../../_components/Section/Main";
import SectionTitleLineWithButton from "../../_components/Section/TitleLineWithButton";
import CardBox from "../../_components/CardBox";

export default function UsersPage() {
  return (
    <SectionMain>
      <SectionTitleLineWithButton icon={mdiAccountGroup} title="Users Management" main />

      <CardBox>
        <div className="space-y-4">
          <h2 className="text-xl font-semibold mb-4">Users</h2>
          <p className="text-gray-600 dark:text-slate-400">
            User management functionality will be implemented here.
          </p>
          <div className="mt-4 p-4 bg-gray-50 dark:bg-slate-700 rounded-lg">
            <p className="text-sm text-gray-600 dark:text-slate-300">
              This page will allow administrators to view, create, edit, and delete users.
            </p>
          </div>
        </div>
      </CardBox>
    </SectionMain>
  );
}

