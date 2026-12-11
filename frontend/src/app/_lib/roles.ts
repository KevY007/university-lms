/** Role names as stored by the API vs. as shown to people. The API keeps "Faculty"; the product says "Teacher". */
export type RoleValue = "Student" | "Faculty" | "Admin";

const LABELS: Record<RoleValue, string> = {
  Student: "Student",
  Faculty: "Teacher",
  Admin: "Admin",
};

export function roleLabel(role: string | null | undefined): string {
  if (!role) return "";
  const clean = role.includes(".") ? role.split(".").pop()! : role;
  const key = (clean.charAt(0).toUpperCase() + clean.slice(1).toLowerCase()) as RoleValue;
  return LABELS[key] ?? clean;
}
