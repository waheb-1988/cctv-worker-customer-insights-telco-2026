import { useEffect, useState } from 'react'
import axios from 'axios'
import { RefreshCw, Calendar } from 'lucide-react'
import clsx from 'clsx'

type HeatmapType = 'worker' | 'customer' | 'combined'

interface Camera {
  id: number
  name: string
}

const TYPE_LABELS: Record<HeatmapType, string> = {
  worker: 'Worker Paths',
  customer: 'Customer Paths',
  combined: 'Combined',
}

export default function HeatmapPage() {
  const [cameras, setCameras] = useState<Camera[]>([])
  const [selectedCam, setSelectedCam] = useState<string>('')
  const [htype, setHtype] = useState<HeatmapType>('combined')
  const [date, setDate] = useState<string>(new Date().toISOString().slice(0, 10))
  const [imgSrc, setImgSrc] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    axios.get<Camera[]>('/api/cameras').then(({ data }) => {
      setCameras(data)
      if (data.length > 0) setSelectedCam(String(data[0].id))
    })
  }, [])

  const loadHeatmap = async () => {
    if (!selectedCam) return
    setLoading(true)
    setError(null)
    try {
      const url = `/api/heatmap/cam${selectedCam}?hmap_type=${htype}&target_date=${date}`
      const { data, headers } = await axios.get(url, { responseType: 'blob' })
      const objectUrl = URL.createObjectURL(new Blob([data], { type: headers['content-type'] }))
      setImgSrc((prev) => { if (prev) URL.revokeObjectURL(prev); return objectUrl })
    } catch (err: unknown) {
      if (axios.isAxiosError(err) && err.response?.status === 404) {
        setError('Heatmap not yet generated for this date and camera.')
      } else {
        setError('Failed to load heatmap.')
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (selectedCam) loadHeatmap()
  }, [selectedCam, htype, date])

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Zone Heatmaps</h1>
        <p className="text-sm text-gray-500 mt-0.5">
          Movement concentration across the showroom floor
        </p>
      </div>

      {/* Controls */}
      <div className="card flex flex-wrap gap-4 items-end">
        {/* Camera selector */}
        <div className="space-y-1">
          <label className="text-xs text-gray-500 font-medium">Camera</label>
          <select
            value={selectedCam}
            onChange={(e) => setSelectedCam(e.target.value)}
            className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-gray-200"
          >
            {cameras.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name}
              </option>
            ))}
            {cameras.length === 0 && <option value="0">Default (cam0)</option>}
          </select>
        </div>

        {/* Type toggle */}
        <div className="space-y-1">
          <label className="text-xs text-gray-500 font-medium">Heatmap Type</label>
          <div className="flex rounded-lg overflow-hidden border border-gray-700">
            {(Object.keys(TYPE_LABELS) as HeatmapType[]).map((t) => (
              <button
                key={t}
                onClick={() => setHtype(t)}
                className={clsx(
                  'px-3 py-2 text-xs font-medium transition-colors',
                  htype === t
                    ? 'bg-brand-700 text-white'
                    : 'bg-gray-800 text-gray-400 hover:text-white',
                )}
              >
                {TYPE_LABELS[t]}
              </button>
            ))}
          </div>
        </div>

        {/* Date picker */}
        <div className="space-y-1">
          <label className="text-xs text-gray-500 font-medium flex items-center gap-1">
            <Calendar size={11} /> Date
          </label>
          <input
            type="date"
            value={date}
            onChange={(e) => setDate(e.target.value)}
            max={new Date().toISOString().slice(0, 10)}
            className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-gray-200"
          />
        </div>

        <button
          onClick={loadHeatmap}
          disabled={loading}
          className="flex items-center gap-2 px-4 py-2 bg-brand-700 hover:bg-brand-600 rounded-lg text-sm font-medium text-white transition-colors disabled:opacity-50"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {/* Image display */}
      <div className="card">
        {loading && (
          <div className="flex items-center justify-center h-96 text-gray-500 animate-pulse">
            Generating heatmap…
          </div>
        )}
        {!loading && error && (
          <div className="flex flex-col items-center justify-center h-96 text-gray-600 gap-2">
            <p className="text-sm">{error}</p>
            <p className="text-xs">
              Heatmaps are generated every 5 minutes from live detection data.
            </p>
          </div>
        )}
        {!loading && !error && imgSrc && (
          <img
            src={imgSrc}
            alt={`${htype} heatmap for ${date}`}
            className="w-full rounded-lg object-contain max-h-[600px]"
          />
        )}
        {!loading && !error && !imgSrc && (
          <div className="flex items-center justify-center h-96 text-gray-600 text-sm">
            Select a camera and date to view the heatmap.
          </div>
        )}
      </div>

      {/* Legend */}
      <div className="card">
        <h3 className="text-xs font-semibold text-gray-400 mb-3">Heatmap Legend</h3>
        <div className="flex items-center gap-1 h-4 rounded overflow-hidden w-full max-w-xs">
          {['#0000ff', '#00ffff', '#00ff00', '#ffff00', '#ff8800', '#ff0000'].map((color, i) => (
            <div key={i} className="flex-1 h-full" style={{ backgroundColor: color }} />
          ))}
        </div>
        <div className="flex justify-between text-xs text-gray-600 mt-1 max-w-xs">
          <span>Low density</span>
          <span>High density</span>
        </div>
      </div>
    </div>
  )
}
