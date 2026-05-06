import type { TimelineEvent } from "../../types/analysis.types";

export interface TimelineProps {
  events: TimelineEvent[];
}

export function Timeline({ events }: TimelineProps) {
  return (
    <div className="space-y-3">
      {events.map((event) => (
        <div key={event.id} className="flex items-start gap-3">
          <div
            className={`mt-1 h-2.5 w-2.5 rounded-full ${
              event.status === "DONE"
                ? "bg-accent"
                : event.status === "ERROR"
                  ? "bg-red"
                  : "bg-yellow"
            }`}
          />
          <div>
            <p className="text-sm text-text">{event.label}</p>
            <p className="text-xs text-text-dim">{event.timestamp}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
