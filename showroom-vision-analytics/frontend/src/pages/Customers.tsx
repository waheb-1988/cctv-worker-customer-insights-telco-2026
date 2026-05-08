import { useEffect, useState } from 'react'
import axios from 'axios'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Legend,
} from 'recharts'
import ZoneChart from '../components/ZoneChart'

interface CustomerSummary {
  date: string
  total_customers: number
  avg_dwell_seconds: number
  browser_count: number
  interested_count: number
  engaged_count: number
  lost_count: number
  conversion_rate: number
  hourly_counts: Record<string, number>
  zone_stats: {
    zone_name: string
    avg_dwell_seconds: number
    visit_count: number
    unique_customers: number
    hot_rank: number
  }[]
}

interface Journey {
  customer_id: number
  track_id: number
  entry_time: string
  total_dwell_seconds: number
  zone_sequence: string[]
}

const BEHAVIOR_COLORS = ['#3b82f6', '#8b5cf6', '#22c55e', '#ef4444']

function formatDwell(s: number) {
  if (s < 60) return `${Math.round(s)}s`
  return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`
}

export default function Customers() {
  const [summary, setSummary] = useState<CustomerSummary | null>(null)
  const [journeys, setJourneys] = useState<Journey[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const load = async () => {
      try {
        const [{ data: sum }, { data: jrn }] = await Promise.all([
          axios.get<CustomerSummary>('/api/customers/summary'),
          axios.get<Journey[]>('/api/customers/journeys?limit=20'),
        ])
        setSummary(sum)
        setJourneys(jrn)
      } finally {
        setLoading(false)
      }
    }
    load()
    const interval = setInterval(load, 30_000)
    return () => clearInterval(interval)
  }, [])

  if (loading)
    return <div className="p-6 text-gray-500 text-sm animate-pulse">Loading customer data…</div>

  const hourlyData = summary
    ? Object.entries(summary.hourly_counts).map(([hour, count]) => ({ hour, count }))
    : []

  const behaviorData = summary
    ? [
        { name: 'Browser', value: summary.browser_count },
        { name: 'Interested', value: summary.interested_count },
        { name: 'Engaged', value: summary.engaged_count },
        { name: 'Lost', value: summary.lost_count },
      ].filter((d) => d.value > 0)
    : []

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Customer Behavior Analytics</h1>
        <p className="text-sm text-gray-500 mt-0.5">Journey tracking, dwell times, and conversion signals</p>
      </div>

      {/* KPI row */}
      {summary && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { label: 'Total Today', value: summary.total_customers, color: 'text-blue-400' },
            { label: 'Avg Dwell', value: formatDwell(summary.avg_dwell_seconds), color: 'text-purple-400' },
            { label: 'Engaged', value: summary.engaged_count, color: 'text-green-400' },
            { label: 'Conversion Rate', value: `${summary.conversion_rate}%`, color: 'text-yellow-400' },
          ].map((kpi) => (
            <div key={kpi.label} className="kpi-card">
              <p className="text-xs text-gray-500 font-medium uppercase tracking-wider">{kpi.label}</p>
              <p className={`text-3xl font-bold ${kpi.color}`}>{kpi.value}</p>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Hourly bar chart */}
        <div className="card">
          <h2 className="text-sm font-semibold text-gray-300 mb-4">Customer Arrivals per Hour</h2>
          {hourlyData.length === 0 ? (
            <div className="h-40 flex items-center justify-center text-gray-600 text-sm">No data</div>
          ) : (
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={hourlyData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#374151" vertical={false} />
                <XAxis dataKey="hour" tick={{ fill: '#9ca3af', fontSize: 10 }} />
                <YAxis tick={{ fill: '#9ca3af', fontSize: 10 }} width={28} />
                <Tooltip
                  contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: 8 }}
                  formatter={(v: number) => [v, 'Customers']}
                />
                <Bar dataKey="count" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Behavior pie */}
        <div className="card">
          <h2 className="text-sm font-semibold text-gray-300 mb-4">Behavior Type Distribution</h2>
          {behaviorData.length === 0 ? (
            <div className="h-40 flex items-center justify-center text-gray-600 text-sm">No data</div>
          ) : (
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie
                  data={behaviorData}
                  cx="50%"
                  cy="50%"
                  innerRadius={50}
                  outerRadius={80}
                  paddingAngle={3}
                  dataKey="value"
                  label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
                  labelLine={false}
                >
                  {behaviorData.map((_, index) => (
                    <Cell key={index} fill={BEHAVIOR_COLORS[index % BEHAVIOR_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: 8 }}
                />
                <Legend iconSize={10} wrapperStyle={{ fontSize: 12, color: '#9ca3af' }} />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {/* Zone dwell chart */}
      {summary && summary.zone_stats.length > 0 && (
        <div className="card">
          <h2 className="text-sm font-semibold text-gray-300 mb-4">Zone Dwell Times (avg)</h2>
          <ZoneChart data={summary.zone_stats} />
        </div>
      )}

      {/* Journey table */}
      <div className="card">
        <h2 className="text-sm font-semibold text-gray-300 mb-4">Recent Customer Journeys</h2>
        {journeys.length === 0 ? (
          <p className="text-sm text-gray-600">No journeys recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-gray-400">
              <thead>
                <tr className="border-b border-gray-800">
                  <th className="text-left py-2 font-medium text-gray-500">Track ID</th>
                  <th className="text-left py-2 font-medium text-gray-500">Entry</th>
                  <th className="text-right py-2 font-medium text-gray-500">Dwell</th>
                  <th className="text-left py-2 font-medium text-gray-500">Zone Sequence</th>
                </tr>
              </thead>
              <tbody>
                {journeys.map((j) => (
                  <tr key={j.customer_id} className="border-b border-gray-800/50 hover:bg-gray-800/20">
                    <td className="py-1.5">#{j.track_id}</td>
                    <td>{j.entry_time ? new Date(j.entry_time).toLocaleTimeString() : '—'}</td>
                    <td className="text-right">{formatDwell(j.total_dwell_seconds)}</td>
                    <td>
                      <span className="flex gap-1 flex-wrap">
                        {j.zone_sequence.slice(0, 5).map((z, i) => (
                          <span
                            key={i}
                            className="bg-gray-800 text-gray-300 px-1.5 py-0.5 rounded text-xs"
                          >
                            {z.replace(/_/g, ' ')}
                          </span>
                        ))}
                        {j.zone_sequence.length > 5 && (
                          <span className="text-gray-600">+{j.zone_sequence.length - 5}</span>
                        )}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
