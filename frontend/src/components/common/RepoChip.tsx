import { Badge } from "../ui/Badge";

export function RepoChip({ name }: { name: string }) {
  return (
    <Badge tone="blue" className="font-mono text-[11px]">
      {name}
    </Badge>
  );
}
