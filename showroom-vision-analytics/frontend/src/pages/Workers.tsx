import { useEffect, useState } from 'react'
import axios from 'axios'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import EffortGauge from '../components/EffortGauge'
import clsx from 'clsx'

interface WorkerSummary {
  worker_id: number
  track_id: number
  average_score: number
  peak_score: number
  status: 'HIGH' | 'MEDIUM' | 'LOW'
  event_count: number
}

interface TimelinePoint {
  hour: string
  avg_score: number
  engagement_count: number
}

const STATUS_BADGE: Record<string, string> = {
  HIGH: 'badge-high',
  MEDIUM: 'badge-medium',
  LOW: 'badge-low',
}

export default function Workers() {
  const [workers, setWorkers] = useState<WorkerSummary[]>([])
  const [selected, setSelected] = useState<number | null>(null)
  const [timeline, setTimeline] = useState<TimelinePoint[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const load = async () => {
      try {
        const { data } = await axios.get<WorkerSummary[]>('/api/workers/summary')
        setWorkers(data)
        if (data.length > 0 && selected === null) {
          setSelected(data[0].worker_id)
        }
      } finally {
        setLoading(false)
      }
    }
    load()
    const interval = setInterval(load, 15_000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    if (selected === null) return
    axios
      .get<TimelinePoint[]>(`/api/workers/${selected}/timeline?hours=8`)
      .then(({ data }) => setTimeline(data))
      .catch(() => {})
  }, [selected])

  if (loading)
    return (
      <div className="p-6 text-gray-500 text-sm animate-pulse">Loading worker data…</div>
    )

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Worker Effort Analytics</h1>
        <p className="text-sm text-gray-500 mt-0.5">Effort scores, engagement events, zone coverage</p>
      </div>

      {workers.length === 0 ? (
        <div className="card text-center py-12 text-gray-600">
          <p>No worker data for today.</p>
          <p className="text-sm mt-1">Workers will appear when detected by YOLO.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
          {/* Worker cards */}
          <div className="xl:col-span-1 space-y-3">
            {workers.map((w) => (
              <button
                key={w.worker_id}
                onClick={() => setSelected(w.worker_id)}
                className={clsx(
                  'w-full text-left card hover:border-gray-700 transition-colors',
                  selected === w.worker_id && 'border-brand-600/60 bg-brand-900/10',
                )}
              >
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <p className="font-semibold text-white text-sm">
                      Worker #{w.track_id}
                    </p>
                    <p className="text-xs text-gray-500">{w.event_count} events today</p>
                  </div>
                  <span className={STATUS_BADGE[w.status]}>{w.status}</span>
                </div>
                <EffortGauge score={w.average_score} size={110} />
                <div className="mt-2 flex justify-between text-xs text-gray-500">
                  <span>Avg: {w.average_score.toFixed(1)}</span>
                  <span>Peak: {w.peak_score.toFixed(1)}</span>
                </div>
              </button>
            ))}
          </div>

          {/* Timeline chart */}
          <div className="xl:col-span-2 card">
            <h2 className="text-sm font-semibold text-gray-300 mb-4">
              Effort Score Timeline — Last 8 Hours
              {selected !== null && (
                <span className="text-gray-600 ml-2">
                  (Worker #{workers.find((w) => w.worker_id === selected)?.track_id ?? selected})
                </span>
              )}
            </h2>

            {timeline.length === 0 ? (
              <div className="flex items-center justify-center h-48 text-gray-600 text-sm">
                No timeline data yet
              </div>
            ) : (
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={timeline} margin={{ top: 4, right: 16, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                  <XAxis
                    dataKey="hour"
                    tickFormatter={(v) => v?.slice(11, 16) ?? v}
                    tick={{ fill: '#9ca3af', fontSize: 11 }}
                  />
                  <YAxis domain={[0, 100]} tick={{ fill: '#9ca3af', fontSize: 11 }} width={32} />
                  <Tooltip
                    contentStyle={{ background: '#111827', border: '1px solid #374151', borderRadius: 8 }}
                    labelStyle={{ color: '#f3f4f6' }}
                    formatter={(v: number) => [`${v.toFixed(1)}`, 'Avg Score']}
                  />
                  <Line
                    type="monotone"
                    dataKey="avg_score"
                    stroke="#3b82f6"
                    strokeWidth={2}
                    dot={false}
                    activeDot={{ r: 4 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            )}

            {/* Engagement table */}
            {timeline.length > 0 && (
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-xs text-gray-400">
                  <thead>
                    <tr className="border-b border-gray-800">
                      <th className="text-left py-2 font-medium text-gray-500">Hour</th>
                      <th className="text-right py-2 font-medium text-gray-500">Avg Score</th>
                      <th className="text-right py-2 font-medium text-gray-500">Engagements</th>
                    </tr>
                  </thead>
                  <tbody>
                    {timeline.map((row, i) => (
                      <tr key={i} className="border-b border-gray-800/50 hover:bg-gray-800/30">
                        <td className="py-1.5">{row.hour?.slice(11, 16) ?? row.hour}</td>
                        <td className="text-right">{row.avg_score?.toFixed(1) ?? '—'}</td>
                        <td className="text-right">{row.engagement_count ?? 0}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
