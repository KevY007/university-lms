# Handwriting verification (add-on)

Handwriting verification checks that a handwritten submission looks like it was written by the student who submitted it.
It is carried over from the original project and adapted to the multi-institution platform. It is an **add-on**: off for
every institution until the platform administrator enables it. It **flags work for a teacher to review; it is not proof**
of anything.

Typed-document plagiarism checks are separate and are *not* part of the add-on ([ai.md](ai.md#plagiarism-checks)).

## Enabling it

| Who | Can |
|---|---|
| Platform admin | switch the add-on on or off per institution (`PATCH /platform/institutions/{id}` with `addons: ["handwriting_verification"]`, or the **Add-ons** section on the institution's page in the platform console). Each change is written to the platform audit log with before and after. |
| Institution admin and members | see the add-on in their institution's profile/settings; any attempt to change it returns `403` |

With the add-on **off**: every `/forensics/*` and `/forensics-settings` route answers `403 "Handwriting verification isn't enabled
for your institution. Ask the platform administrator."`; teachers cannot turn on *requires handwriting* when creating or
editing an assignment or generating one with AI (turning it off is always allowed); no background analysis runs; the
menus, forms and pages disappear from the UI. Switching it off keeps the institution's baselines and results but makes them
unreachable; switching it back on restores them. A development database enables it once for the dev "Default Institution", and
the demo data enables it for Riverside Academy.

## How it works

1. **Enrolment.** A student uploads 3 to 5 photos of their handwriting (`POST /forensics/enroll/baseline-sample/`, sample
   numbers 1 to 5). Each photo goes through a quality gate (blur, resolution, lighting, contrast, and at least **5 % ink density**, so
   a nearly empty page is refused) and is enhanced to 300 dpi (shadow removal, contrast, denoising, deskewing, adaptive binarisation, ruled-line removal).
   - A photo that **fails the gate is rejected** on upload, with the reasons shown to the student.
   - A photo that **passes is approved automatically** on upload. An admin can disapprove (with a reason) or delete it afterwards.
   - Verification needs at least **3 approved samples**; that number is fixed in the code (see *Known limitations* below).
2. **Assignment.** A teacher creates an assignment with *requires handwriting*. A student without 3 approved samples is told to enrol first.
3. **Submission.** A background job runs: enhance the submitted image, OCR it, run the image-based similarity check against
   other submissions, and verify the writer against the student's baselines. Progress is stored on the submission
   (`forensic_progress`, `ocr_status`, `forensic_analysis_completed`). Teachers can also re-run it for one submission or the whole assignment.
4. **Review.** The teacher sees a status chip and score on the submission and a report page: OCR text and confidence, plagiarism
   matches, writer-authenticity breakdown, image quality, and a plain-language recommendation. Flagged items are listed per course.

### The verifier

`EnsembleWriterVerifier` (in `backend/app/utils/ensemble_verifier.py`) compares the submission with every approved baseline.

- **Features** (classical, computed on the enhanced image): edge-hinge distribution (weight 0.35), angular histogram (0.35),
  connected-component statistics (0.20) and run-length statistics (0.10); weights are adapted per student by feature stability.
- **Adaptive thresholds per student.** From the baselines' own pairwise similarities it takes a mean `μ` and spread `σ`, with a
  floor `σ_eff = max(σ, 0.025)`. Then:
  - same-writer threshold `= max(0.30, μ)`; different-writer threshold `= max(0.10, μ − 1.5·σ_eff)`.
  - **Verified** when the average score reaches the same-writer threshold *and* no single baseline is more than `σ_eff` below it.
  - **Flagged** when the score is at or below the different-writer threshold.
  - **Review needed** (decision `UNCERTAIN`) otherwise, including when baselines disagree. Uncertain is a normal, intended outcome: it routes the item to a person.
- **MobileNet branch:** present in the code (a 60 % classical / 40 % deep-feature ensemble) but disabled at every call site and not
  installed (`torchvision` is deliberately not a dependency). The live path is classical only.
- **Stages must match.** The verifier compares the baseline's *enrolment-enhanced original* with the *submission passed through the same
  enhancement* (`app/utils/writer_inputs.py`). Comparing a binarised baseline copy with a raw submission removes all separation
  (same-writer and different-writer scores were both about 51 in testing).
- **Statuses shown to people:** `verified`, `review_needed`, `flagged`, and `pending` while the analysis runs or no result exists. The score is 0 to 100.

### OCR and AI usage

OCR uses a Gemini vision model through the shared LLM layer (`LLM_VISION_MODELS`, default `gemini-3.5-flash-lite` first, with fallback) and
counts against the institution's AI switch and daily quota (`ai_usage` task `vision`). With AI off, over quota or no key, the OCR step is skipped and reported as failed;
**writer verification still runs**, because it needs no AI. A TrOCR fallback exists in the code and downloads a large model on first use; the tests stub OCR, and it
is not exercised in normal operation.

## Settings page and a known limitation

`GET/PUT /forensics-settings/` (read: teachers and admins, change and reset: admins) stores one row per institution, edited on the
*Handwriting settings* admin page: `plagiarism_threshold`, `writer_verification_threshold`, `writer_flag_threshold`,
`auto_analyze_on_submission`, `require_baseline_samples` and `min_baseline_samples`.

**Known limitation: the backend does not read these values yet.** They are saved and shown, but changing them has no effect on results. This is the same as in the original project. What actually decides things today:

- the verifier's **per-student adaptive thresholds** (see above), not `writer_verification_threshold` / `writer_flag_threshold`;
- analysis runs automatically whenever an assignment *requires handwriting*, regardless of `auto_analyze_on_submission`;
- the **3 approved samples** requirement is a constant in the code (the enrolment status and the analysis step both check `>= 3`), not `min_baseline_samples` or `require_baseline_samples`;
- the image-comparison plagiarism flag does not use `plagiarism_threshold`.

Treat the settings page as a placeholder until the pipeline is wired to it.

## Limits and honesty

- **Evidence:** the model was checked only on **synthetic** handwriting (different fonts and stroke styles standing in for writers) and with a real Gemini OCR call
  on a synthetic text image. On the synthetic set, with the matching-stage fix, impostor comparisons were all flagged, and genuine same-writer comparisons were verified or sent to review
  (roughly 5 of 12 verified, 7 uncertain). **Nothing here is validated on real students' handwriting.** Treat the numbers as a regression guard, not an accuracy claim.
- Phone photos vary (light, angle, paper). Poor photos are rejected at enrolment, but a borderline submission can still land in "review needed".
- A "flagged" result means the system could not match the writing; legitimate causes include a different pen, writing surface, injury, or a rushed page.
- Cost: a full analysis re-enhances every baseline each time (about 40 seconds for 3 baselines in testing); storing baseline features at enrolment would remove most of that.
- Access follows course membership: a teacher opens reports, comparison data and baselines only for courses they teach and students enrolled in them; admins reach everything in their institution; a student sees only their own report and baselines ([roles-and-permissions.md](roles-and-permissions.md)).
- The original project's behaviour was preserved on purpose, including the unused settings and the disabled MobileNet branch; the matching-stage bug and a skew-detection bug were fixed.

## Where things are

| Piece | Location |
|---|---|
| Add-on registry and gate | `backend/app/core/addons.py` |
| Routes | `backend/app/api/routers/handwriting_forensics.py`, `forensics_settings.py` |
| Enrolment, report, analysis | `backend/app/api/functions/handwriting_forensics.py`, `forensic_orchestrator.py` |
| Image enhancement and verifier | `backend/app/utils/{image_preprocessor,enhanced_preprocessor,classical_features,ensemble_verifier,writer_inputs}.py` |
| OCR | `backend/app/utils/gemini_ocr.py` (and `trocr_extractor.py`) |
| Tables | `handwriting_baseline_samples`, `writer_verification_results`, `forensics_settings`; submission columns `ocr_*`, `forensic_*`, `preprocessing_metadata`; assignment column `requires_handwriting` |
| UI | `/dashboard/handwriting/enroll` (students), `/dashboard/forensics` and `/dashboard/forensics/review/[id]` (teachers, admins), `/dashboard/admin/baseline-management`, `/dashboard/admin/forensics-settings`, and the *requires handwriting* option in the assignment form. All of it is gated by `institution.addons` and hidden when the add-on is off |
| Tests | `backend/tests/test_handwriting_verification.py`, fixtures in `backend/tests/handwriting_fixtures.py` |
