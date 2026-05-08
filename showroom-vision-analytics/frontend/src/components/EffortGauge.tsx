interface EffortGaugeProps {
  score: number  // 0-100
  size?: number
  label?: string
}

const RADIUS = 54
const CIRCUMFERENCE = Math.PI * RADIUS  // half circle

function scoreColor(score: number): string {
  if (score >= 75) return '#22c55e'   // green
  if (score >= 40) return '#eab308'   // yellow
  return '#ef4444'                     // red
}

export default function EffortGauge({ score, size = 140, label }: EffortGaugeProps) {
  const clampedScore = Math.max(0, Math.min(100, score))
  const filled = (clampedScore / 100) * CIRCUMFERENCE
  const cx = size / 2
  const cy = size * 0.65
  const r = (size / 2) * 0.77
  const color = scoreColor(clampedScore)

  const startX = cx - r
  const startY = cy
  const endX = cx + r
  const endY = cy

  // SVG arc from left to right (half circle facing up)
  const arcPath = `M ${startX} ${startY} A ${r} ${r} 0 0 1 ${endX} ${endY}`

  const progressOffset = (1 - clampedScore / 100) * Math.PI * r

  return (
    <div className="flex flex-col items-center gap-1" style={{ width: size }}>
      <svg width={size} height={size * 0.7} viewBox={`0 0 ${size} ${size * 0.7}`}>
        {/* Track */}
        <path
          d={arcPath}
          fill="none"
          stroke="#374151"
          strokeWidth={size * 0.07}
          strokeLinecap="round"
        />
        {/* Progress */}
        <path
          d={arcPath}
          fill="none"
          stroke={color}
          strokeWidth={size * 0.07}
          strokeLinecap="round"
          strokeDasharray={`${Math.PI * r}`}
          strokeDashoffset={progressOffset}
          style={{ transition: 'stroke-dashoffset 0.6s ease, stroke 0.4s ease' }}
        />
        {/* Score text */}
        <text
          x={cx}
          y={cy - size * 0.04}
          textAnchor="middle"
          fill={color}
          fontSize={size * 0.22}
          fontWeight="700"
          fontFamily="system-ui"
        >
          {Math.round(clampedScore)}
        </text>
        <text
          x={cx}
          y={cy + size * 0.08}
          textAnchor="middle"
          fill="#9ca3af"
          fontSize={size * 0.09}
          fontFamily="system-ui"
        >
          / 100
        </text>
      </svg>
      {label && <p className="text-xs text-gray-400 text-center">{label}</p>}
    </div>
  )
}
