"use client";

import { Formik, Form, Field } from "formik";
import { useRouter } from "next/navigation";
import { useState } from "react";
import Divider from "../../_components/Divider";
import FormField from "../../_components/FormField";
import FormCheckRadio from "../../_components/FormField/CheckRadio";
import { login } from "@/lib/api";

type LoginForm = {
  login: string;
  password: string;
  remember: boolean;
};

export default function LoginForm() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (formValues: LoginForm) => {
    setError(null);
    setIsLoading(true);
    try {
      await login({ username: formValues.login, password: formValues.password });
      router.push("/dashboard");
    } catch (err) {
      setError("Invalid username or password");
      console.error("Login error:", err);
    } finally {
      setIsLoading(false);
    }
  };

  const initialValues: LoginForm = {
    login: "",
    password: "",
    remember: false,
  };

  return (
    <Formik initialValues={initialValues} onSubmit={handleSubmit}>
      <Form>
        <div className="mb-8 flex flex-col items-center text-center">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.svg" alt="" width={56} height={56} className="mb-4 h-14 w-14" />
          <h1 className="text-3xl font-semibold text-ink">UniLMS</h1>
          <p className="mt-1 text-sm text-gray-600">Sign in to your institution&rsquo;s workspace.</p>
        </div>

        {error && (
          <div role="alert" className="mb-4 rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            {error}
          </div>
        )}

        <FormField label="Email or username">
          {({ className }) => <Field name="login" className={className} required />}
        </FormField>

        <FormField label="Password">
          {({ className }) => <Field name="password" type="password" className={className} required />}
        </FormField>

        <FormCheckRadio type="checkbox" label="Keep me signed in">
          <Field type="checkbox" name="remember" />
        </FormCheckRadio>

        <Divider />

        <div className="mt-6">
          <button
            type="submit"
            disabled={isLoading}
            className="w-full rounded-md bg-blue-600 px-6 py-3 font-semibold text-white transition-colors duration-150 hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-70"
          >
            {isLoading ? (
              <span className="flex items-center justify-center">
                <svg className="animate-spin -ml-1 mr-3 h-5 w-5 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                Logging in...
              </span>
            ) : (
              "Sign In"
            )}
          </button>
        </div>
      </Form>
    </Formik>
  );
}
