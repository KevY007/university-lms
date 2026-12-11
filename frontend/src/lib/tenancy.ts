// Client for the multi-institution API: public pages, platform console, institution settings, members.
import { API_BASE_URL, ApiError, apiErrorFromResponse, getAuthToken, removeAuthToken, setAuthToken } from "./api";
import type { InstitutionBrief, User } from "./api";

type Query = Record<string, string | number | boolean | null | undefined>;

interface RequestOptions {
  method?: string;
  json?: unknown;
  form?: FormData;
  query?: Query;
  /** Send no Authorization header (public endpoints). */
  anonymous?: boolean;
  /** Use this token instead of the stored one. */
  token?: string;
  /** Return the raw Response (for downloads). */
  raw?: boolean;
}

function qs(query?: Query): string {
  if (!query) return "";
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v === undefined || v === null || v === "") continue;
    p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const url = `${API_BASE_URL}${path}${qs(opts.query)}`;
  const headers: Record<string, string> = { accept: "application/json" };
  if (!opts.anonymous) {
    const token = opts.token ?? getAuthToken();
    if (!token) throw new ApiError("You are signed out. Please sign in again.", 401, "Unauthorized", undefined, url);
    headers.Authorization = `Bearer ${token}`;
  }
  let body: BodyInit | undefined;
  if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  } else if (opts.form) {
    body = opts.form;
  }
  const method = opts.method ?? "GET";
  let response: Response;
  try {
    response = await fetch(url, { method, headers, body });
    // A read can safely be repeated once if the server hiccups (e.g. a first-use race).
    if (method === "GET" && response.status >= 500 && response.status !== 501) {
      await new Promise((r) => setTimeout(r, 400));
      response = await fetch(url, { method, headers, body });
    }
  } catch {
    throw new ApiError("Could not reach the server. Check your connection and try again.", undefined, undefined, undefined, url);
  }
  if (!response.ok) {
    if (response.status === 401 && !opts.anonymous && !opts.token) removeAuthToken();
    throw await apiErrorFromResponse(response, url);
  }
  if (opts.raw) return response as unknown as T;
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Make a logo URL from the API usable in <img>. Relative paths are served by the API host. */
export function logoSrc(logoUrl: string | null | undefined): string | null {
  if (!logoUrl) return null;
  return logoUrl.startsWith("http") ? logoUrl : `${API_BASE_URL}${logoUrl}`;
}

// ───────────────────────────── public ─────────────────────────────

export interface PublicConfig {
  signup_enabled: boolean;
}

export const getPublicConfig = () => request<PublicConfig>("/public/config", { anonymous: true });

export const getPublicInstitution = (slug: string) =>
  request<InstitutionBrief>(`/public/institutions/${encodeURIComponent(slug)}`, { anonymous: true });

export interface TokenResponse {
  access_token: string;
  refresh_token?: string;
  token_type: string;
  must_change_password?: boolean;
  is_platform_admin?: boolean;
  institution?: InstitutionBrief;
}

export interface RegisterInstitutionInput {
  institution_name: string;
  admin_email: string;
  admin_password: string;
  admin_first_name?: string;
  admin_last_name?: string;
  contact_email?: string;
  timezone?: string;
}

export async function registerInstitution(input: RegisterInstitutionInput): Promise<TokenResponse> {
  const t = await request<TokenResponse>("/auth/register-institution", { method: "POST", json: input, anonymous: true });
  setAuthToken(t.access_token);
  return t;
}

export interface AcceptInviteInput {
  token: string;
  password: string;
  first_name?: string;
  last_name?: string;
}

export async function acceptInvite(input: AcceptInviteInput): Promise<TokenResponse> {
  const t = await request<TokenResponse>("/auth/accept-invite", { method: "POST", json: input, anonymous: true });
  setAuthToken(t.access_token);
  return t;
}

// ───────────────────────────── me ─────────────────────────────

export const updateMe = (input: { first_name?: string; last_name?: string }) =>
  request<User>("/users/me/", { method: "PATCH", json: input });

export const changePassword = (current_password: string, new_password: string) =>
  request<{ detail?: string }>("/auth/change-password", { method: "POST", json: { current_password, new_password } });

// ───────────────────────────── platform ─────────────────────────────

export interface InstitutionOut {
  id: number;
  name: string;
  slug: string;
  logo_url: string | null;
  timezone: string;
  contact_email: string | null;
  plan: string;
  is_active: boolean;
  suspended_reason: string | null;
  max_users: number | null;
  ai_enabled: boolean;
  ai_daily_quota: number | null;
  /** Add-ons the platform administrator has switched on for this institution. */
  addons?: string[];
  created_at: string;
}

export interface InstitutionStats {
  users: { admins: number; teachers: number; students: number; total: number };
  courses: number;
  ai_calls_today: number;
  ai_calls_30d: number;
  storage_bytes: number | null;
  last_activity: string | null;
}

export type InstitutionWithStats = InstitutionOut & { stats: InstitutionStats };

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}

export interface PlatformOverview {
  institutions_total: number;
  institutions_active: number;
  institutions_suspended: number;
  users: { admins: number; teachers: number; students: number; total: number };
  courses: number;
  ai_calls_today: number;
  ai_calls_30d: number;
  new_institutions_30d: number;
}

export interface CreateInstitutionInput {
  name: string;
  slug?: string;
  contact_email?: string;
  timezone?: string;
  plan?: string;
  max_users?: number;
  ai_enabled?: boolean;
  ai_daily_quota?: number;
  addons?: string[];
  admin: { email: string; first_name?: string; last_name?: string; password?: string };
}

export interface CreateInstitutionResult {
  institution: InstitutionOut;
  admin: { id: number; email: string; first_name: string | null; last_name: string | null; temp_password: string | null };
}

export interface UpdateInstitutionInput {
  name?: string;
  slug?: string;
  contact_email?: string;
  timezone?: string;
  plan?: string;
  max_users?: number;
  clear_max_users?: boolean;
  ai_enabled?: boolean;
  ai_daily_quota?: number;
  clear_ai_daily_quota?: boolean;
  /** Replaces the whole list of enabled add-ons. */
  addons?: string[];
}

export interface PlatformAuditEntry {
  id: number;
  created_at: string;
  user_email: string | null;
  action: string;
  resource_type: string | null;
  resource_id: string | number | null;
  resource_name: string | null;
  details: unknown;
}

export const platform = {
  overview: () => request<PlatformOverview>("/platform/overview"),
  listInstitutions: (q: { search?: string; status?: "active" | "suspended" | ""; page?: number; size?: number }) =>
    request<Page<InstitutionWithStats>>("/platform/institutions", { query: q }),
  getInstitution: (id: number) => request<InstitutionWithStats>(`/platform/institutions/${id}`),
  createInstitution: (input: CreateInstitutionInput) =>
    request<CreateInstitutionResult>("/platform/institutions", { method: "POST", json: input }),
  updateInstitution: (id: number, input: UpdateInstitutionInput) =>
    request<InstitutionOut>(`/platform/institutions/${id}`, { method: "PATCH", json: input }),
  suspend: (id: number, reason?: string) =>
    request<InstitutionOut>(`/platform/institutions/${id}/suspend`, { method: "POST", json: { reason: reason || null } }),
  reactivate: (id: number) => request<InstitutionOut>(`/platform/institutions/${id}/reactivate`, { method: "POST" }),
  deleteInstitution: (id: number, confirm_slug: string) =>
    request<{ detail: string; deleted_rows: number }>(`/platform/institutions/${id}`, { method: "DELETE", json: { confirm_slug } }),
  enter: (id: number) =>
    request<{
      access_token: string;
      token_type: string;
      expires_in: number;
      institution: InstitutionBrief;
      acting_as: { user_id: number; email: string; role: string };
    }>(`/platform/institutions/${id}/enter`, { method: "POST" }),
  getSettings: () => request<{ signup_enabled: boolean }>("/platform/settings"),
  updateSettings: (input: { signup_enabled?: boolean }) =>
    request<{ signup_enabled: boolean }>("/platform/settings", { method: "PATCH", json: input }),
  auditLogs: (q: { page?: number; size?: number; action?: string; institution_id?: number | "" }) =>
    request<Page<PlatformAuditEntry>>("/platform/audit-logs", { query: q }),
};

// ───────────────────────────── institution (admin) ─────────────────────────────

export interface InstitutionSettings {
  profile: InstitutionOut;
  ai: {
    allowed_by_platform: boolean;
    enabled: boolean;
    daily_quota: number | null;
    used_today: number;
    remaining_today: number | null;
  };
  semester: { current_semester: string; current_year: number; is_self_registration_open: boolean };
  limits: { max_users: number | null; plan: string };
}

export interface InstitutionUsage {
  users: { admins: number; teachers: number; students: number; total: number };
  inactive_users: number;
  courses: number;
  storage_bytes: number | null;
  max_users: number | null;
  ai: InstitutionSettings["ai"];
  ai_calls_this_month: number;
}

export type ExportKind = "users" | "enrolments" | "grades" | "audit-log";

export const institution = {
  get: () => request<InstitutionOut>("/institution"),
  update: (input: { name?: string; timezone?: string; contact_email?: string }) =>
    request<InstitutionOut>("/institution", { method: "PATCH", json: input }),
  uploadLogo: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<InstitutionOut>("/institution/logo", { method: "POST", form });
  },
  removeLogo: () => request<unknown>("/institution/logo", { method: "DELETE" }),
  settings: () => request<InstitutionSettings>("/institution/settings"),
  updateSettings: (input: {
    ai_enabled?: boolean;
    semester?: { current_semester?: string; current_year?: number; is_self_registration_open?: boolean };
  }) => request<InstitutionSettings>("/institution/settings", { method: "PATCH", json: input }),
  advanceSemester: () => request<unknown>("/institution/settings/semester/advance", { method: "POST" }),
  usage: () => request<InstitutionUsage>("/institution/usage"),
  /** Download a CSV export through an authenticated fetch and hand it to the browser. */
  async downloadExport(kind: ExportKind): Promise<void> {
    const res = await request<Response>(`/institution/exports/${kind}.csv`, { raw: true });
    await saveBlob(await res.blob(), `${kind}.csv`);
  },
};

export async function saveBlob(blob: Blob, filename: string): Promise<void> {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ───────────────────────────── members ─────────────────────────────

export type MemberRole = "Student" | "Faculty" | "Admin";

export interface Member extends User {
  last_login_at?: string | null;
}

export interface MembersPage {
  items: Member[];
  total: number;
  active_count: number;
  inactive_count: number;
}

export interface MemberQuery {
  page?: number;
  size?: number;
  search?: string;
  role?: "" | "student" | "teacher" | "admin";
  status?: "active" | "inactive" | "all";
  sort?: "name" | "email" | "role" | "created" | "last_login";
  order?: "asc" | "desc";
}

export interface InviteOut {
  id: number;
  email: string;
  role: MemberRole;
  first_name: string | null;
  last_name: string | null;
  status: "pending" | "accepted" | "revoked" | "expired";
  expires_at: string;
  created_at?: string;
}

export interface ImportRow {
  row: number;
  email: string;
  status: "created" | "skipped" | "error";
  errors: string[];
  enrolled: string[];
  temporary_password?: string | null;
}

export interface ImportResult {
  dry_run: boolean;
  total_rows: number;
  created: number;
  skipped: number;
  errors: number;
  rows: ImportRow[];
}

export const members = {
  list: (q: MemberQuery) => request<MembersPage>("/users/", { query: q as Query }),
  create: (input: { email: string; first_name?: string; last_name?: string; role?: MemberRole; password?: string }) =>
    request<Member & { temporary_password?: string | null }>("/users/", { method: "POST", json: input }),
  update: (id: number, input: { first_name?: string; last_name?: string; role?: MemberRole; is_active?: boolean }) =>
    request<Member>(`/users/${id}/`, { method: "PATCH", json: input }),
  deactivate: (id: number) => request<Member>(`/users/${id}/deactivate/`, { method: "POST" }),
  reactivate: (id: number) => request<Member>(`/users/${id}/reactivate/`, { method: "POST" }),
  resetPassword: (id: number) =>
    request<{ temporary_password: string; must_change_password: boolean }>(`/users/${id}/reset-password/`, { method: "POST" }),
  remove: (id: number) => request<unknown>(`/users/${id}/`, { method: "DELETE" }),
  invites: {
    list: (status?: string) => request<InviteOut[] | { items: InviteOut[] }>("/users/invites/", { query: { status } }),
    create: (input: { email: string; role?: MemberRole; first_name?: string; last_name?: string }) =>
      request<{ invite: InviteOut; token: string; accept_path: string }>("/users/invites/", { method: "POST", json: input }),
    revoke: (id: number) => request<unknown>(`/users/invites/${id}/`, { method: "DELETE" }),
  },
  import: (file: File, dryRun: boolean) => {
    const form = new FormData();
    form.append("file", file);
    form.append("dry_run", dryRun ? "true" : "false");
    return request<ImportResult>("/users/import/", { method: "POST", form });
  },
};

export function inviteItems(res: InviteOut[] | { items: InviteOut[] }): InviteOut[] {
  return Array.isArray(res) ? res : res.items;
}

/** Full link a person can open to accept an invite. */
export function inviteLink(acceptPath: string): string {
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  return `${origin}${acceptPath}`;
}

export function memberName(m: Pick<User, "first_name" | "last_name" | "email">): string {
  const n = `${m.first_name ?? ""} ${m.last_name ?? ""}`.trim();
  return n || m.email;
}
