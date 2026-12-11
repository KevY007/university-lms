"use client";

import Button from "./_components/Button";
import StatusScreen from "./_components/StatusScreen";

export default function GlobalRouteError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <StatusScreen
      title="Something went wrong"
      actions={
        <>
          <Button label="Try again" color="info" onClick={reset} />
          <Button href="/dashboard" label="Dashboard" />
        </>
      }
    >
      This page hit an unexpected problem. Trying again often fixes it.
    </StatusScreen>
  );
}
