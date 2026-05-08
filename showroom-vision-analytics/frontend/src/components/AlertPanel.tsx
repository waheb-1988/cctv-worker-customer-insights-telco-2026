import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, Bell, CheckCircle, X } from 'lucide-react'
import { formatDistanceToNow } from 'date-fns'

export interface AlertItem {
  id: string
  rule_name: string
  value: number
  threshold: number
  camera_id?: string | number
  triggered_at: string
  resolved?: boolean
}

interface AlertPanelProps {
  alerts: AlertItem[]
  onDismiss?: (id: string) => void
  maxVisible?: number
}

function ruleLabel(rule: string): string {
  const map: Record<string, string> = {
    worker_idle_too_long: 'Worker Idle Too Long',
    no_worker_in_showroom: 'No Worker in Showroom',
    customer_ignored: 'Customer Unattended',
    high_traffic: 'High Customer Traffic',
    suspicious_loitering: 'Suspicious Loitering',
  }
  return map[rule] ?? rule.replace(/_/g, ' ')
}

function severity(rule: string): 'high' | 'medium' | 'low' {
  if (['no_worker_in_showroom', 'suspicious_loitering'].includes(rule)) return 'high'
  if (['worker_idle_too_long', 'customer_ignored'].includes(rule)) return 'medium'
  return 'low'
}

const SEV_STYLES = {
  high: 'border-red-500/40 bg-red-950/40',
  medium: 'border-yellow-500/40 bg-yellow-950/30',
  low: 'border-blue-500/40 bg-blue-950/30',
}

const SEV_ICON_COLOR = {
  high: 'text-red-400',
  medium: 'text-yellow-400',
  low: 'text-blue-400',
}

export default function AlertPanel({ alerts, onDismiss, maxVisible = 8 }: AlertPanelProps) {
  const visible = alerts.slice(0, maxVisible)

  if (alerts.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center h-32 text-gray-600">
        <CheckCircle size={28} className="mb-2 opacity-40" />
        <p className="text-sm">No active alerts</p>
      </div>
    )
  }

  return (
    <div className="space-y-2 overflow-y-auto max-h-80">
      {visible.map((alert) => {
        const sev = severity(alert.rule_name)
        return (
          <div
            key={alert.id}
            className={`flex items-start gap-3 p-3 rounded-lg border text-sm ${SEV_STYLES[sev]}`}
          >
            <AlertTriangle size={15} className={`mt-0.5 flex-shrink-0 ${SEV_ICON_COLOR[sev]}`} />
            <div className="flex-1 min-w-0">
              <p className="font-medium text-gray-200 leading-tight">{ruleLabel(alert.rule_name)}</p>
              <p className="text-xs text-gray-500 mt-0.5">
                {alert.camera_id ? `Cam ${alert.camera_id} · ` : ''}
                {formatDistanceToNow(new Date(alert.triggered_at), { addSuffix: true })}
              </p>
            </div>
            {onDismiss && (
              <button
                onClick={() => onDismiss(alert.id)}
                className="text-gray-600 hover:text-gray-300 transition-colors flex-shrink-0"
              >
                <X size={13} />
              </button>
            )}
          </div>
        )
      })}
      {alerts.length > maxVisible && (
        <p className="text-xs text-gray-600 text-center pt-1">
          +{alerts.length - maxVisible} more alerts
        </p>
      )}
    </div>
  )
}
