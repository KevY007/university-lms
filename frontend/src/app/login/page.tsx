import { Metadata } from "next";
import { getPageTitle } from "../_lib/config";
import LoginScreen from "./_components/LoginScreen";

export const metadata: Metadata = {
  title: getPageTitle("Sign in"),
};

export default function LoginPage() {
  return <LoginScreen />;
}
