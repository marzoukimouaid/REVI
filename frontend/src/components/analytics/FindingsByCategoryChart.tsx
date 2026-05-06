import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export interface FindingsByCategoryChartProps {
  data: Array<{ name: string; value: number }>;
}

export function FindingsByCategoryChart({ data }: FindingsByCategoryChartProps) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data}>
        <CartesianGrid stroke="#1e2d42" strokeDasharray="3 3" />
        <XAxis dataKey="name" stroke="#7a94aa" />
        <YAxis stroke="#7a94aa" />
        <Tooltip />
        <Bar dataKey="value" fill="#f0b429" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
