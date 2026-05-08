import { useCallback, useEffect, useRef, useState } from 'react'
import { useWebSocket } from '../hooks/useWebSocket'
import { Wifi, WifiOff, Loader2 } from 'lucide-react'
import clsx from 'clsx'

interface Detection {
  track_id: number
  bbox: { x1: number; y1: number; x2: number; y2: number }
  confidence: number
  label: string
  cx: number
  cy: number
}

interface FrameMetadata {
  camera_id: string
  timestamp: string
  frame_number: number
  detections: Detection[]
  worker_count: number
  customer_count: number
  active_alerts: string[]
}

interface LiveFeedProps {
  cameraId: string
  onMetadata?: (meta: FrameMetadata) => void
  onAlert?: (alert: { rule_name: string; value: number }) => void
  className?: string
}

const WS_BASE = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/live`

export default function LiveFeed({ cameraId, onMetadata, onAlert, className }: LiveFeedProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [meta, setMeta] = useState<FrameMetadata | null>(null)
  const imgRef = useRef<HTMLImageElement>(new Image())

  const handleMessage = useCallback(
    (data: unknown) => {
      const msg = data as { type: string; frame?: string; metadata?: FrameMetadata; payload?: unknown }

      if (msg.type === 'frame' && msg.frame && canvasRef.current) {
        const img = imgRef.current
        img.onload = () => {
          const ctx = canvasRef.current?.getContext('2d')
          if (!ctx || !canvasRef.current) return
          canvasRef.current.width = img.naturalWidth
          canvasRef.current.height = img.naturalHeight
          ctx.drawImage(img, 0, 0)
        }
        img.src = `data:image/jpeg;base64,${msg.frame}`

        if (msg.metadata) {
          setMeta(msg.metadata)
          onMetadata?.(msg.metadata)
        }
      }

      if (msg.type === 'alert' && onAlert) {
        onAlert(msg.payload as { rule_name: string; value: number })
      }
    },
    [onMetadata, onAlert],
  )

  const { status } = useWebSocket(`${WS_BASE}/${cameraId}`, {
    onMessage: handleMessage,
    autoReconnect: true,
    reconnectDelayMs: 3000,
  })

  return (
    <div className={clsx('relative bg-black rounded-xl overflow-hidden', className)}>
      <canvas ref={canvasRef} className="w-full h-full object-contain" />

      {/* Status overlay */}
      <div className="absolute top-2 right-2 flex items-center gap-1.5 bg-black/60 rounded-full px-2.5 py-1 text-xs">
        {status === 'connected' ? (
          <>
            <Wifi size={12} className="text-green-400" />
            <span className="text-green-400">LIVE</span>
          </>
        ) : status === 'connecting' ? (
          <>
            <Loader2 size={12} className="text-yellow-400 animate-spin" />
            <span className="text-yellow-400">Connecting…</span>
          </>
        ) : (
          <>
            <WifiOff size={12} className="text-red-400" />
            <span className="text-red-400">Offline</span>
          </>
        )}
      </div>

      {/* Stats overlay */}
      {meta && (
        <div className="absolute bottom-2 left-2 flex gap-2 text-xs">
          <span className="bg-black/60 rounded px-2 py-0.5 text-green-400">
            {meta.worker_count} workers
          </span>
          <span className="bg-black/60 rounded px-2 py-0.5 text-blue-400">
            {meta.customer_count} customers
          </span>
          {meta.active_alerts.length > 0 && (
            <span className="bg-red-900/60 rounded px-2 py-0.5 text-red-400 animate-pulse">
              {meta.active_alerts.length} alert{meta.active_alerts.length > 1 ? 's' : ''}
            </span>
          )}
        </div>
      )}

      {status !== 'connected' && (
        <div className="absolute inset-0 flex items-center justify-center bg-gray-950/80">
          <div className="text-center text-gray-500">
            <WifiOff size={40} className="mx-auto mb-2 opacity-30" />
            <p className="text-sm">Camera {cameraId} — {status}</p>
          </div>
        </div>
      )}
    </div>
  )
}
