import { Card } from "../ui/Card";

export interface StatCardProps {
  label: string;
  value: string;
  delta: string;
  accent: "accent" | "blue" | "red" | "yellow";
}

export function StatCard({ label, value, delta, accent }: StatCardProps) {
  const accentClass = {
    accent: "bg-accent",
    blue: "bg-blue",
    red: "bg-red",
    yellow: "bg-yellow"
  }[accent];

  return (
    <Card className="relative overflow-hidden p-4">
      <div className={`absolute inset-y-0 left-0 w-1 ${accentClass}`} />
      <p className="text-xs uppercase text-text-dim">{label}</p>
      <p className="mt-2 font-display text-2xl text-text">{value}</p>
      <p className="mt-2 text-xs text-text-muted">{delta}</p>
    </Card>
  );
}
