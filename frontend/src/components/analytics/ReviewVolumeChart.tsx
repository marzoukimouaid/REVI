import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";

export interface ReviewVolumeChartProps {
  data: Array<{ name: string; value: number }>;
}

export function ReviewVolumeChart({ data }: ReviewVolumeChartProps) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data}>
        <CartesianGrid stroke="#1e2d42" strokeDasharray="3 3" />
        <XAxis dataKey="name" stroke="#7a94aa" />
        <YAxis stroke="#7a94aa" />
        <Tooltip />
        <Area type="monotone" dataKey="value" stroke="#3d8ef8" fill="rgba(61,142,248,0.2)" />
      </AreaChart>
    </ResponsiveContainer>
  );
}
