import Button from "./_components/Button";
import StatusScreen from "./_components/StatusScreen";

export default function NotFound() {
  return (
    <StatusScreen
      title="Page not found"
      actions={<Button href="/dashboard" label="Back to the dashboard" color="info" />}
    >
      The page you asked for does not exist, or you do not have access to it.
    </StatusScreen>
  );
}
