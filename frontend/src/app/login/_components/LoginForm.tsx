"use client";

import { Formik, Form, Field } from "formik";
import { useRouter } from "next/navigation";
import { useState } from "react";
import Button from "../../_components/Button";
import Buttons from "../../_components/Buttons";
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

        <Buttons>
          <Button type="submit" label={isLoading ? "Logging in..." : "Login"} color="info" isGrouped disabled={isLoading} />
        </Buttons>
      </Form>
    </Formik>
  );
}
