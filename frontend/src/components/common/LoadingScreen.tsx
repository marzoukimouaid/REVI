import { Card } from "../ui/Card";

export function LoadingScreen({ label }: { label: string }) {
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Card className="px-6 py-4 text-sm text-text-muted">{label}...</Card>
    </div>
  );
}
