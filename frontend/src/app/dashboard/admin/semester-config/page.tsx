import { redirect } from "next/navigation";

/** The semester screen is now the Terms section of Settings. */
export default function SemesterConfigRedirect() {
  redirect("/dashboard/admin/settings");
}
