"use client";

import { Field, Formik, FieldArray } from "formik";
import { useState } from "react";
import CardBoxModal from "../../../_components/CardBox/Modal";
import FormField from "../../../_components/FormField";
import Button from "../../../_components/Button";
import { mdiPlus, mdiDelete, mdiMinus } from "@mdi/js";
import { CreateQuizRequest, createQuiz, updateQuiz, Quiz } from "@/lib/api";
import { ApiError } from "@/lib/api";

interface CreateQuizModalProps {
  isActive: boolean;
  courseId: number;
  quiz?: Quiz | null;
  onClose: () => void;
  onSuccess: () => void;
}

export default function CreateQuizModal({
  isActive,
  courseId,
  quiz,
  onClose,
  onSuccess,
}: CreateQuizModalProps) {
  const isEdit = !!quiz;
  const [saveError, setSaveError] = useState<string | null>(null);

  const handleSubmit = async (values: any) => {
    setSaveError(null);
    try {
      const quizData: CreateQuizRequest = {
        course_id: courseId,
        title: values.title,
        description: values.description || undefined,
        deadline: values.deadline,
        lock_after_deadline: values.lock_after_deadline,
        total_marks: values.total_marks || "2.00",
        time_limit_minutes: values.time_limit_minutes ? parseInt(values.time_limit_minutes) : undefined,
        difficulty: values.difficulty || "Medium",
        questions: values.questions.map((q: any, index: number) => ({
          question_text: q.question_text,
          marks: q.marks || "1.00",
          order: index + 1,
          options: q.options.map((opt: any, optIndex: number) => ({
            option_text: opt.option_text,
            is_correct: opt.is_correct,
            order: optIndex + 1,
          })),
        })),
      };

      if (isEdit && quiz) {
        // For editing, we can only update metadata, not questions
        await updateQuiz(quiz.id, {
          title: quizData.title,
          description: quizData.description,
          deadline: quizData.deadline,
          lock_after_deadline: quizData.lock_after_deadline,
          total_marks: quizData.total_marks,
          time_limit_minutes: quizData.time_limit_minutes,
          difficulty: quizData.difficulty,
        });
      } else {
        await createQuiz(quizData);
      }

      onSuccess();
      onClose();
    } catch (err) {
      console.error("Failed to save quiz:", err);
      setSaveError(err instanceof ApiError ? err.message : "Couldn't save the quiz. Try again.");
    }
  };

  const initialValues = {
    title: quiz?.title || "",
    description: quiz?.description || "",
    deadline: quiz
      ? new Date(quiz.deadline).toISOString().slice(0, 16)
      : new Date().toISOString().slice(0, 16), // Default: today
    lock_after_deadline: quiz?.lock_after_deadline ?? true,
    total_marks: quiz?.total_marks || "2.00",
    time_limit_minutes: quiz?.time_limit_minutes?.toString() || "",
    difficulty: quiz?.difficulty || "Medium",
    questions: quiz?.questions?.map((q) => ({
      question_text: q.question_text,
      marks: q.marks || "1.00",
      options: q.options?.map((opt) => ({
        option_text: opt.option_text,
        is_correct: opt.is_correct || false,
      })) || [
        { option_text: "", is_correct: false },
        { option_text: "", is_correct: false },
      ],
    })) || [
      {
        question_text: "",
        marks: "1.00",
        options: [
          { option_text: "", is_correct: false },
          { option_text: "", is_correct: false },
        ],
      },
    ],
  };

  return (
    <Formik initialValues={initialValues} onSubmit={handleSubmit} enableReinitialize>
      {({ submitForm, values, setFieldValue }) => (
        <CardBoxModal
          title={isEdit ? "Edit Quiz" : "Create New Quiz"}
          buttonColor="success"
          buttonLabel={isEdit ? "Update Quiz" : "Create Quiz"}
          isActive={isActive}
          onConfirm={submitForm}
          onCancel={onClose}
        >
          {saveError && <p role="alert" className="mb-3 rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-900">{saveError}</p>}
          <div className="max-h-[calc(100vh-250px)] overflow-y-auto px-1">
            <FormField label="Title" labelFor="title">
              {({ className }) => (
                <Field
                  name="title"
                  id="title"
                  placeholder="Enter quiz title"
                  className={className}
                  required
                />
              )}
            </FormField>

            <FormField label="Description" labelFor="description" hasTextareaHeight>
              {({ className }) => (
                <Field
                  name="description"
                  id="description"
                  component="textarea"
                  placeholder="Enter quiz description (optional)"
                  className={className}
                />
              )}
            </FormField>

            <FormField label="Deadline" labelFor="deadline">
              {({ className }) => (
                <Field
                  name="deadline"
                  id="deadline"
                  type="datetime-local"
                  className={className}
                  required
                />
              )}
            </FormField>

            <FormField label="Total Marks" labelFor="total_marks">
              {({ className }) => (
                <Field
                  name="total_marks"
                  id="total_marks"
                  type="number"
                  step="0.1"
                  min="0"
                  placeholder="2.00"
                  className={className}
                  required
                />
              )}
            </FormField>

            <FormField label="Difficulty Level" labelFor="difficulty">
              {({ className }) => (
                <Field name="difficulty" id="difficulty">
                  {({ field }: any) => (
                    <select
                      {...field}
                      className={className}
                      value={values.difficulty}
                      onChange={(e) => setFieldValue("difficulty", e.target.value)}
                    >
                      <option value="Easy">Easy — Recall & foundational understanding</option>
                      <option value="Medium">Medium — Application & light analysis</option>
                      <option value="Hard">Hard — Scenario-based & synthesis</option>
                    </select>
                  )}
                </Field>
              )}
            </FormField>

            <FormField label="Time Limit (minutes, optional)" labelFor="time_limit_minutes">
              {({ className }) => (
                <Field
                  name="time_limit_minutes"
                  id="time_limit_minutes"
                  type="number"
                  min="1"
                  placeholder="e.g., 30"
                  className={className}
                />
              )}
            </FormField>

            <FormField label="Lock After Deadline" labelFor="lock_after_deadline">
              {({ className }) => (
                <Field name="lock_after_deadline" id="lock_after_deadline">
                  {({ field }: any) => (
                    <select
                      {...field}
                      className={className}
                      value={values.lock_after_deadline ? "true" : "false"}
                      onChange={(e) => setFieldValue("lock_after_deadline", e.target.value === "true")}
                    >
                      <option value="true">Yes - Lock submissions after deadline</option>
                      <option value="false">No - Allow late submissions</option>
                    </select>
                  )}
                </Field>
              )}
            </FormField>

            {!isEdit && (
              <div className="mt-6">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-lg font-semibold">Questions</h3>
                  <FieldArray name="questions">
                    {({ push, remove }) => (
                      <Button
                        icon={mdiPlus}
                        label="Add Question"
                        color="info"
                        small
                        onClick={() =>
                          push({
                            question_text: "",
                            marks: "1.00",
                            options: [
                              { option_text: "", is_correct: false },
                              { option_text: "", is_correct: false },
                            ],
                          })
                        }
                      />
                    )}
                  </FieldArray>
                </div>

                <FieldArray name="questions">
                  {({ push, remove, form }) => (
                    <div className="space-y-6">
                      {form.values.questions.map((question: any, questionIndex: number) => (
                        <div
                          key={questionIndex}
                          className="p-4 border rounded-lg "
                        >
                          <div className="flex items-center justify-between mb-3">
                            <h4 className="font-semibold">Question {questionIndex + 1}</h4>
                            {form.values.questions.length > 1 && (
                              <Button
                                icon={mdiDelete}
                                color="danger"
                                small
                                onClick={() => remove(questionIndex)}
                              />
                            )}
                          </div>

                          <FormField label="Question Text" labelFor={`questions.${questionIndex}.question_text`}>
                            {({ className }) => (
                              <Field
                                name={`questions.${questionIndex}.question_text`}
                                id={`questions.${questionIndex}.question_text`}
                                component="textarea"
                                className={className}
                                required
                                placeholder="Enter your question"
                              />
                            )}
                          </FormField>

                          <FormField label="Marks" labelFor={`questions.${questionIndex}.marks`}>
                            {({ className }) => (
                              <Field
                                name={`questions.${questionIndex}.marks`}
                                id={`questions.${questionIndex}.marks`}
                                type="number"
                                step="0.1"
                                min="0"
                                className={className}
                                required
                              />
                            )}
                          </FormField>

                          <div className="mt-4">
                            <div className="flex items-center justify-between mb-2">
                              <label className="text-sm font-medium">Options</label>
                              <FieldArray name={`questions.${questionIndex}.options`}>
                                {({ push: pushOption, remove: removeOption }) => (
                                  <Button
                                    icon={mdiPlus}
                                    label="Add Option"
                                    color="info"
                                    small
                                    onClick={() => pushOption({ option_text: "", is_correct: false })}
                                  />
                                )}
                              </FieldArray>
                            </div>

                            <FieldArray name={`questions.${questionIndex}.options`}>
                              {({ push: pushOption, remove: removeOption, form }) => (
                                <div className="space-y-2">
                                  {form.values.questions[questionIndex].options.map(
                                    (option: any, optionIndex: number) => (
                                      <div
                                        key={optionIndex}
                                        className="flex items-center space-x-2 p-2 border rounded "
                                      >
                                        <Field
                                          name={`questions.${questionIndex}.options.${optionIndex}.option_text`}
                                          placeholder={`Option ${optionIndex + 1}`}
                                          className="flex-1 px-3 py-2 border rounded  "
                                          required
                                        />
                                        <label className="flex items-center space-x-2 text-sm">
                                          <Field
                                            type="checkbox"
                                            name={`questions.${questionIndex}.options.${optionIndex}.is_correct`}
                                          />
                                          <span>Correct</span>
                                        </label>
                                        {form.values.questions[questionIndex].options.length > 2 && (
                                          <Button
                                            icon={mdiMinus}
                                            color="danger"
                                            small
                                            onClick={() => removeOption(optionIndex)}
                                          />
                                        )}
                                      </div>
                                    )
                                  )}
                                </div>
                              )}
                            </FieldArray>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </FieldArray>
              </div>
            )}

            {isEdit && (
              <div className="mt-4 p-4 bg-yellow-50  rounded-lg">
                <p className="text-sm text-yellow-800 ">
                  Note: Questions cannot be edited after quiz creation. You can only update quiz metadata.
                </p>
              </div>
            )}
          </div>
        </CardBoxModal>
      )}
    </Formik>
  );
}

