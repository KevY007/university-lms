import { Metadata } from "next";
import { getPageTitle } from "../../_lib/config";
import LoginScreen from "../../login/_components/LoginScreen";

export const metadata: Metadata = {
  title: getPageTitle("Sign in"),
};

export default async function InstitutionLoginPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <LoginScreen slug={slug} />;
}
