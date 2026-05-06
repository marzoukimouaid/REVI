export interface RiskScoreBarProps {
  label: string;
  score: number;
}

export function RiskScoreBar({ label, score }: RiskScoreBarProps) {
  const bucket = Math.min(100, Math.max(0, Math.round(score / 10) * 10));
  const widthClass = {
    0: "w-[0%]",
    10: "w-[10%]",
    20: "w-[20%]",
    30: "w-[30%]",
    40: "w-[40%]",
    50: "w-[50%]",
    60: "w-[60%]",
    70: "w-[70%]",
    80: "w-[80%]",
    90: "w-[90%]",
    100: "w-[100%]"
  }[bucket];

  return (
    <div>
      <div className="flex items-center justify-between text-xs text-text-dim">
        <span>{label}</span>
        <span>{score}</span>
      </div>
      <div className="mt-1 h-2 rounded-full bg-surface-2">
        <div className={`h-2 rounded-full bg-accent ${widthClass}`} />
      </div>
    </div>
  );
}
