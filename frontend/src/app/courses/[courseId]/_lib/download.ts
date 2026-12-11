import { API_BASE_URL } from "@/lib/api";

/** Download an uploaded file with the user's token. Throws an Error with a readable message. */
export async function downloadUpload(uploadId: number, fileName: string): Promise<void> {
  const token = typeof window !== "undefined" ? localStorage.getItem("auth_token") : null;
  if (!token) throw new Error("Please sign in again to download files.");
  const res = await fetch(`${API_BASE_URL}/course-uploads/${uploadId}/download/`, {
    headers: { accept: "application/octet-stream", Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(res.status === 404 ? "That file is no longer available." : "The file couldn't be downloaded. Try again.");
  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
}
