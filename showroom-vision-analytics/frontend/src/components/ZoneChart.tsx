import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

interface ZoneData {
  zone_name: string
  avg_dwell_seconds: number
  visit_count: number
  unique_customers: number
}

interface ZoneChartProps {
  data: ZoneData[]
}

const ZONE_COLORS: Record<string, string> = {
  reception: '#3b82f6',
  display_zone_a: '#8b5cf6',
  display_zone_b: '#a855f7',
  test_drive_desk: '#f59e0b',
  lounge: '#10b981',
  exit: '#ef4444',
}

function formatZoneName(name: string): string {
  return name
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

function formatSeconds(s: number): string {
  if (s < 60) return `${Math.round(s)}s`
  return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`
}

export default function ZoneChart({ data }: ZoneChartProps) {
  const chartData = data.map((d) => ({
    ...d,
    name: formatZoneName(d.zone_name),
    fill: ZONE_COLORS[d.zone_name] ?? '#6b7280',
  }))

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 40 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#374151" vertical={false} />
        <XAxis
          dataKey="name"
          tick={{ fill: '#9ca3af', fontSize: 11 }}
          angle={-35}
          textAnchor="end"
          interval={0}
        />
        <YAxis
          tickFormatter={(v) => `${Math.round(v)}s`}
          tick={{ fill: '#9ca3af', fontSize: 11 }}
          width={40}
        />
        <Tooltip
          contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: 8 }}
          labelStyle={{ color: '#f3f4f6' }}
          formatter={(value: number, _: string, entry) => [
            formatSeconds(value),
            `Avg Dwell · ${(entry.payload as ZoneData).visit_count} visits`,
          ]}
        />
        <Bar dataKey="avg_dwell_seconds" radius={[4, 4, 0, 0]}>
          {chartData.map((entry, index) => (
            <rect key={index} fill={entry.fill} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}
