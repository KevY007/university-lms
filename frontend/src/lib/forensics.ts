// Client for handwriting verification (an add-on). Same endpoints and shapes as the original project.
import { API_BASE_URL, ApiError, getAuthToken } from "./api";
import { request } from "./tenancy";

export const HANDWRITING_MIN_APPROVED = 3;
export const HANDWRITING_MAX_SAMPLES = 5;

export interface HandwritingBaselineSample {
  id: number;
  student_id: number;
  sample_number: number;
  upload_id: number | null;
  quality_score: number | null;
  preprocessing_status: string;
  image_dimensions: string | null;
  dpi: number | null;
  is_approved: boolean;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string;
  quality_details?: { dpi: number; dimensions?: number[]; blur_score?: number };
}

export interface BaselineEnrollmentStatus {
  student_id: number;
  total_samples: number;
  approved_samples: number;
  pending_samples: number;
  rejected_samples: number;
  is_enrollment_complete: boolean;
  samples: HandwritingBaselineSample[];
}

export interface BaselineSampleQualityResponse {
  status: string; // 'accepted' | 'rejected'
  sample_number: number;
  quality_score: number;
  quality_details: {
    dpi: number;
    dimensions: number[];
    file_size_mb: number;
    brightness_mean: number;
    contrast_std: number;
    blur_score: number;
    text_density: number;
    skew_angle: number;
    quality_score: number;
    is_acceptable: boolean;
    rejection_reasons: string[];
  };
  rejection_reasons: string[];
  message: string;
}

export interface PlagiarismMatch {
  submission_id: number;
  student_id: number;
  similarity: number;
  similarity_percent: number;
  matched_text_sample: string;
  matched_snippets?: string[];
  assignment_name?: string | null;
}

export interface OCRAnalysis {
  text_extracted: string;
  confidence: number;
  word_count: number;
  char_count: number;
  status: string;
}

export interface PlagiarismAnalysis {
  score: number;
  flagged: boolean;
  match_count: number;
  top_matches: PlagiarismMatch[];
  method: string;
}

export interface AuthenticityAnalysis {
  verified: boolean;
  confidence: string | number;
  similarity_score: number;
  flagged: boolean;
  baseline_samples_compared?: number;
  decision?: "VERIFIED" | "UNCERTAIN" | "FLAGGED" | "ERROR";
  method?: string;
  classical_score?: number;
  mobilenet_score?: number;
  thresholds?: { verified: number; flagged: number };
  feature_details?: { edge_hinge?: number; angular?: number; connected?: number; run_length?: number };
  weights?: { classical: number; mobilenet: number };
}

export interface QualityMetrics {
  dpi: number;
  dimensions: number[];
  file_size_mb: number;
  brightness_mean: number;
  contrast_std: number;
  blur_score: number;
  text_density: number;
  skew_angle: number;
  quality_score: number;
  is_acceptable: boolean;
  rejection_reasons: string[];
}

export interface ForensicReport {
  overall_status: string;
  flagged_categories: string[];
  ocr_analysis: OCRAnalysis;
  plagiarism_analysis: PlagiarismAnalysis;
  authenticity_analysis: AuthenticityAnalysis;
  quality_metrics: QualityMetrics;
  recommendation: string;
  assignment_title: string | null;
  submission_time: string | null;
  requires_handwriting: boolean | null;
  requires_typed_plagiarism: boolean | null;
}

export interface ComparisonData {
  submission_id: number;
  student_id: number;
  submission_image: string;
  baseline_images: Array<{ id: number; sample_number: number; path: string; quality_score: number }>;
}

export interface AnalyzeSubmissionResponse {
  submission_id: number;
  status: string;
  message: string;
  analysis_started_at: string | null;
}

export interface AnalyzeAssignmentResult {
  assignment_id: number;
  total_submissions: number;
  analyzed: number;
  failed: number;
  errors: unknown[];
}

export interface CourseForensicsStatistics {
  course_id: number;
  total_assignments: number;
  total_submissions: number;
  analyzed_submissions: number;
  pending_analysis: number;
  plagiarism_flagged: number;
  authenticity_flagged: number;
  overall_integrity_score: number;
}

export interface FlaggedSubmission {
  submission_id: number;
  assignment_id: number;
  assignment_title: string | null;
  student_id: number;
  student_name: string | null;
  flagged_for: { plagiarism: boolean; authenticity: boolean };
  submission_time: string;
  submitted_at: string;
}

export interface FlaggedSubmissionsResponse {
  course_id: number;
  total_flagged: number;
  submissions: FlaggedSubmission[];
}

export interface ForensicsSettings {
  id: number;
  plagiarism_threshold: number;
  writer_verification_threshold: number;
  writer_flag_threshold: number;
  auto_analyze_on_submission: boolean;
  require_baseline_samples: boolean;
  min_baseline_samples: number;
  updated_by?: number | null;
}

export type ForensicsSettingsInput = Partial<Omit<ForensicsSettings, "id" | "updated_by">>;

// Decimals can arrive as strings; the UI works with numbers.
function normalizeSettings(s: ForensicsSettings): ForensicsSettings {
  return {
    ...s,
    plagiarism_threshold: Number(s.plagiarism_threshold),
    writer_verification_threshold: Number(s.writer_verification_threshold),
    writer_flag_threshold: Number(s.writer_flag_threshold),
    min_baseline_samples: Number(s.min_baseline_samples),
  };
}

/** `<img src>` for a stored file. The images endpoint needs a token because an image tag cannot send headers. */
export function forensicFileSrc(storedPath: string): string {
  const token = getAuthToken();
  const clean = storedPath.replace(/\\/g, "/").replace(/^\/+/, "");
  return `${API_BASE_URL}/api/files/${clean}${token ? `?token=${encodeURIComponent(token)}` : ""}`;
}

// ── students ──
export function uploadBaselineSample(sampleNumber: number, file: File): Promise<BaselineSampleQualityResponse> {
  const form = new FormData();
  form.append("sample_number", String(sampleNumber));
  form.append("file", file);
  return request("/forensics/enroll/baseline-sample/", { method: "POST", form });
}

export const getEnrollmentStatus = () => request<BaselineEnrollmentStatus>("/forensics/enrollment-status/");

export const deleteBaselineSample = (sampleId: number) =>
  request<unknown>(`/forensics/baseline-sample/${sampleId}/`, { method: "DELETE" });

// ── teachers and admins ──
export const getStudentEnrollmentStatus = (studentId: number) =>
  request<BaselineEnrollmentStatus>(`/forensics/enrollment-status/${studentId}/`);

export const approveBaselineSample = (sampleId: number) =>
  request<unknown>(`/forensics/baseline-sample/${sampleId}/approve/`, { method: "POST" });

export function disapproveBaselineSample(sampleId: number, reason: string) {
  const form = new FormData();
  form.append("rejection_reason", reason);
  return request<unknown>(`/forensics/baseline-sample/${sampleId}/disapprove/`, { method: "POST", form });
}

export function analyzeSubmission(
  submissionId: number,
  options: { runOcr?: boolean; checkPlagiarism?: boolean; verifyWriter?: boolean } = {},
): Promise<AnalyzeSubmissionResponse> {
  const form = new FormData();
  form.append("run_ocr", String(options.runOcr ?? true));
  form.append("check_plagiarism", String(options.checkPlagiarism ?? true));
  form.append("verify_writer", String(options.verifyWriter ?? true));
  return request(`/forensics/analyze-submission/${submissionId}/`, { method: "POST", form });
}

/** Null when the submission has not been analysed yet (404). */
export async function getForensicReport(submissionId: number): Promise<ForensicReport | null> {
  try {
    return await request<ForensicReport>(`/forensics/report/${submissionId}/`);
  } catch (e) {
    // 404 also means "not yours / doesn't exist"; only the "not analysed yet" message is an empty state.
    if (e instanceof ApiError && e.status === 404 && /not yet performed/i.test(e.message)) return null;
    throw e;
  }
}

export const getComparisonData = (submissionId: number) =>
  request<ComparisonData>(`/forensics/comparison-data/${submissionId}/`);

export const analyzeAllSubmissionsForAssignment = (assignmentId: number) =>
  request<AnalyzeAssignmentResult>(`/forensics/analyze-assignment/${assignmentId}/`, { method: "POST" });

export const getCourseForensicsStatistics = (courseId: number) =>
  request<CourseForensicsStatistics>(`/forensics/statistics/course/${courseId}/`);

export const getFlaggedSubmissions = (courseId: number) =>
  request<FlaggedSubmissionsResponse>(`/forensics/flagged-submissions/course/${courseId}/`);

// ── settings (per institution) ──
export const getForensicsSettings = async () => normalizeSettings(await request<ForensicsSettings>("/forensics-settings/"));

export const updateForensicsSettings = async (input: ForensicsSettingsInput) =>
  normalizeSettings(await request<ForensicsSettings>("/forensics-settings/", { method: "PUT", json: input }));

export const resetForensicsSettings = async () =>
  normalizeSettings(await request<ForensicsSettings>("/forensics-settings/reset/", { method: "POST" }));

export interface BaselineSampleImage {
  sample_id: number;
  image_path: string;
  quality_score: number | null;
  is_approved: boolean;
  rejection_reason: string | null;
}

export const getBaselineSampleImage = (sampleId: number) =>
  request<BaselineSampleImage>(`/forensics/baseline-sample/${sampleId}/image/`);
