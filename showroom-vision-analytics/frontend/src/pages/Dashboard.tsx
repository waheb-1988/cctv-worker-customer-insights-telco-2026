import { useCallback, useEffect, useState } from 'react'
import { Activity, Clock, TrendingUp, Users } from 'lucide-react'
import axios from 'axios'
import LiveFeed from '../components/LiveFeed'
import AlertPanel, { AlertItem } from '../components/AlertPanel'

interface KPIs {
  active_workers: number
  customers_today: number
  avg_dwell_seconds: number
  engagement_rate: number
  worker_avg_score: number
  alert_count_today: number
  top_zone: string | null
  timestamp: string
}

function formatDwell(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  const m = Math.floor(seconds / 60)
  const s = Math.round(seconds % 60)
  return `${m}m ${s}s`
}

function KpiCard({
  icon: Icon,
  label,
  value,
  sub,
  color = 'text-brand-400',
}: {
  icon: React.ElementType
  label: string
  value: string | number
  sub?: string
  color?: string
}) {
  return (
    <div className="kpi-card">
      <div className="flex items-center justify-between">
        <p className="text-xs text-gray-500 font-medium uppercase tracking-wider">{label}</p>
        <Icon size={16} className={color} />
      </div>
      <p className={`text-3xl font-bold ${color}`}>{value}</p>
      {sub && <p className="text-xs text-gray-600">{sub}</p>}
    </div>
  )
}

export default function Dashboard() {
  const [kpis, setKpis] = useState<KPIs | null>(null)
  const [alerts, setAlerts] = useState<AlertItem[]>([])
  const [cameras, setCameras] = useState<{ id: number; name: string }[]>([])
  const [selectedCam, setSelectedCam] = useState<string>('cam0')

  useEffect(() => {
    const fetchKpis = async () => {
      try {
        const { data } = await axios.get<KPIs>('/api/analytics/dashboard')
        setKpis(data)
      } catch { /* skip */ }
    }
    fetchKpis()
    const interval = setInterval(fetchKpis, 10_000)
    return () => clearInterval(interval)
  }, [])

  useEffect(() => {
    axios.get<{ id: number; name: string }[]>('/api/cameras').then(({ data }) => {
      setCameras(data)
      if (data.length > 0) setSelectedCam(`cam${data[0].id}`)
    }).catch(() => {})
  }, [])

  const handleAlert = useCallback((payload: { rule_name: string; value: number }) => {
    const item: AlertItem = {
      id: `${Date.now()}-${Math.random()}`,
      rule_name: payload.rule_name,
      value: payload.value,
      threshold: 0,
      triggered_at: new Date().toISOString(),
    }
    setAlerts((prev) => [item, ...prev].slice(0, 50))
  }, [])

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-white">Live Dashboard</h1>
          <p className="text-sm text-gray-500 mt-0.5">Real-time showroom analytics</p>
        </div>
        {kpis && (
          <p className="text-xs text-gray-600">
            Updated {new Date(kpis.timestamp).toLocaleTimeString()}
          </p>
        )}
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          icon={Users}
          label="Active Workers"
          value={kpis?.active_workers ?? '—'}
          color="text-green-400"
        />
        <KpiCard
          icon={TrendingUp}
          label="Customers Today"
          value={kpis?.customers_today ?? '—'}
          color="text-blue-400"
        />
        <KpiCard
          icon={Clock}
          label="Avg Dwell Time"
          value={kpis ? formatDwell(kpis.avg_dwell_seconds) : '—'}
          color="text-purple-400"
        />
        <KpiCard
          icon={Activity}
          label="Worker Avg Score"
          value={kpis ? `${Math.round(kpis.worker_avg_score)}` : '—'}
          sub="out of 100"
          color="text-yellow-400"
        />
      </div>

      {/* Live feed + alerts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-3">
          <div className="flex items-center gap-3">
            <h2 className="text-sm font-semibold text-gray-300">Live Feed</h2>
            {cameras.length > 1 && (
              <select
                value={selectedCam}
                onChange={(e) => setSelectedCam(e.target.value)}
                className="text-xs bg-gray-800 border border-gray-700 rounded px-2 py-1 text-gray-300"
              >
                {cameras.map((c) => (
                  <option key={c.id} value={`cam${c.id}`}>
                    {c.name}
                  </option>
                ))}
              </select>
            )}
          </div>
          <LiveFeed
            cameraId={selectedCam}
            onAlert={handleAlert}
            className="aspect-video bg-gray-900"
          />
        </div>

        <div className="card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-gray-300">Active Alerts</h2>
            {alerts.length > 0 && (
              <button
                onClick={() => setAlerts([])}
                className="text-xs text-gray-600 hover:text-gray-400"
              >
                Clear all
              </button>
            )}
          </div>
          <AlertPanel
            alerts={alerts}
            onDismiss={(id) => setAlerts((prev) => prev.filter((a) => a.id !== id))}
          />
        </div>
      </div>
    </div>
  )
}
