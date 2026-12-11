import React from "react";
import CardBox from "../_components/CardBox";
import SectionFullScreen from "../_components/Section/FullScreen";
import { getPageTitle } from "../_lib/config";
import { Metadata } from "next";
import LoginForm from "./_components/LoginForm";

export const metadata: Metadata = {
  title: getPageTitle("Login"),
};

const LoginPage = () => {
  return (
    <SectionFullScreen>
      <CardBox className="w-full max-w-md">
        <LoginForm />
      </CardBox>
    </SectionFullScreen>
  );
};

export default LoginPage;
