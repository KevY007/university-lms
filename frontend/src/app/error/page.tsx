import React from "react";
import Button from "../_components/Button";
import StatusScreen from "../_components/StatusScreen";
import { getPageTitle } from "../_lib/config";
import { Metadata } from "next";

export const metadata: Metadata = {
  title: getPageTitle("Something went wrong"),
};

export default function ErrorPage() {
  return (
    <StatusScreen
      title="Something went wrong"
      actions={<Button href="/dashboard" label="Back to the dashboard" color="info" />}
    >
      We could not complete that request. Try again in a moment; if it keeps happening, tell your administrator.
    </StatusScreen>
  );
}
