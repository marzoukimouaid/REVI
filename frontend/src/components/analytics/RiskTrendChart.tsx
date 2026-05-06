import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

export interface RiskTrendChartProps {
  data: Array<{ name: string; score: number }>;
}

export function RiskTrendChart({ data }: RiskTrendChartProps) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data}>
        <CartesianGrid stroke="#1e2d42" strokeDasharray="3 3" />
        <XAxis dataKey="name" stroke="#7a94aa" />
        <YAxis stroke="#7a94aa" />
        <Tooltip />
        <Area type="monotone" dataKey="score" stroke="#00e5a0" fill="rgba(0,229,160,0.2)" />
      </AreaChart>
    </ResponsiveContainer>
  );
}
