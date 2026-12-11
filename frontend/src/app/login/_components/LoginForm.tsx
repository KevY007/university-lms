"use client";

import { Formik, Form, Field } from "formik";
import { useRouter } from "next/navigation";
import { useState } from "react";
import Image from "next/image";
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
        {/* Professional Branding Header */}
        <div className="flex flex-col items-center mb-10">
          <div className="">
            <Image
              src="/logo.png"
              alt="University LMS logo"
              width={140}
              height={140}
              priority
              className="drop-shadow-2xl"
            />
          </div>
          <h1 className="text-4xl font-[family-name:var(--font-playfair)] font-bold mb-3 tracking-wide" style={{ color: '#b89756' }}>
            University LMS
          </h1>
          <p className="text-xs font-light text-gray-500 dark:text-gray-400 text-center tracking-widest uppercase">
            Academic Excellence Management System
          </p>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-100 text-red-700 rounded-md dark:bg-red-900/20 dark:text-red-400">
            {error}
          </div>
        )}

        <FormField label="Login" help="Please enter your login">
          {({ className }) => <Field name="login" className={className} required />}
        </FormField>

        <FormField label="Password" help="Please enter your password">
          {({ className }) => <Field name="password" type="password" className={className} required />}
        </FormField>

        <FormCheckRadio type="checkbox" label="Remember">
          <Field type="checkbox" name="remember" />
        </FormCheckRadio>

        <Divider />

        <div className="mt-6">
          <button
            type="submit"
            disabled={isLoading}
            className="w-full py-3 px-6 text-white font-semibold rounded-lg transition-all duration-200 transform hover:scale-[1.02] active:scale-[0.98] disabled:opacity-70 disabled:cursor-not-allowed disabled:hover:scale-100 shadow-lg hover:shadow-xl"
            style={{
              backgroundColor: '#b89756',
              backgroundImage: 'linear-gradient(135deg, #b89756 0%, #c9a969 100%)'
            }}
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
