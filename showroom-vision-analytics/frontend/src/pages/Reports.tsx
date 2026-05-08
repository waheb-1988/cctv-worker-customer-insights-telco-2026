import { useState } from 'react'
import { Download, FileSpreadsheet, FileText } from 'lucide-react'
import axios from 'axios'

type ExportFormat = 'xlsx' | 'pdf'

interface ExportState {
  loading: boolean
  error: string | null
}

function formatDateLocal(date: Date): string {
  return date.toISOString().slice(0, 10)
}

export default function Reports() {
  const today = formatDateLocal(new Date())
  const weekAgo = formatDateLocal(new Date(Date.now() - 7 * 86400_000))

  const [startDate, setStartDate] = useState(weekAgo)
  const [endDate, setEndDate] = useState(today)
  const [exportState, setExportState] = useState<Record<ExportFormat, ExportState>>({
    xlsx: { loading: false, error: null },
    pdf: { loading: false, error: null },
  })

  const handleExport = async (fmt: ExportFormat) => {
    setExportState((prev) => ({ ...prev, [fmt]: { loading: true, error: null } }))
    try {
      const { data, headers } = await axios.get('/api/reports/export', {
        params: { start: startDate, end: endDate, fmt },
        responseType: 'blob',
      })
      const contentType = headers['content-type'] as string
      const url = URL.createObjectURL(new Blob([data], { type: contentType }))
      const a = document.createElement('a')
      a.href = url
      a.download = `showroom_report_${startDate}_${endDate}.${fmt}`
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      setExportState((prev) => ({
        ...prev,
        [fmt]: { loading: false, error: 'Export failed. Please try again.' },
      }))
      return
    }
    setExportState((prev) => ({ ...prev, [fmt]: { loading: false, error: null } }))
  }

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Reports & Export</h1>
        <p className="text-sm text-gray-500 mt-0.5">Download historical analytics as Excel or PDF</p>
      </div>

      {/* Date range picker */}
      <div className="card space-y-4">
        <h2 className="text-sm font-semibold text-gray-300">Date Range</h2>
        <div className="flex flex-wrap gap-4 items-end">
          <div className="space-y-1">
            <label className="text-xs text-gray-500">Start Date</label>
            <input
              type="date"
              value={startDate}
              max={endDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-gray-200"
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs text-gray-500">End Date</label>
            <input
              type="date"
              value={endDate}
              min={startDate}
              max={today}
              onChange={(e) => setEndDate(e.target.value)}
              className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-2 text-sm text-gray-200"
            />
          </div>
        </div>
      </div>

      {/* Export buttons */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {/* Excel */}
        <div className="card space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-green-900/30 rounded-lg flex items-center justify-center">
              <FileSpreadsheet size={20} className="text-green-400" />
            </div>
            <div>
              <p className="font-medium text-white text-sm">Excel Report</p>
              <p className="text-xs text-gray-500">Workers + Customers sheets (.xlsx)</p>
            </div>
          </div>
          {exportState.xlsx.error && (
            <p className="text-xs text-red-400">{exportState.xlsx.error}</p>
          )}
          <button
            onClick={() => handleExport('xlsx')}
            disabled={exportState.xlsx.loading}
            className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-green-700 hover:bg-green-600 rounded-lg text-sm font-medium text-white transition-colors disabled:opacity-50"
          >
            <Download size={15} />
            {exportState.xlsx.loading ? 'Generating…' : 'Download Excel'}
          </button>
        </div>

        {/* PDF */}
        <div className="card space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-red-900/30 rounded-lg flex items-center justify-center">
              <FileText size={20} className="text-red-400" />
            </div>
            <div>
              <p className="font-medium text-white text-sm">PDF Report</p>
              <p className="text-xs text-gray-500">Formatted summary with tables (.pdf)</p>
            </div>
          </div>
          {exportState.pdf.error && (
            <p className="text-xs text-red-400">{exportState.pdf.error}</p>
          )}
          <button
            onClick={() => handleExport('pdf')}
            disabled={exportState.pdf.loading}
            className="w-full flex items-center justify-center gap-2 px-4 py-2.5 bg-red-800 hover:bg-red-700 rounded-lg text-sm font-medium text-white transition-colors disabled:opacity-50"
          >
            <Download size={15} />
            {exportState.pdf.loading ? 'Generating…' : 'Download PDF'}
          </button>
        </div>
      </div>

      {/* Report contents info */}
      <div className="card">
        <h2 className="text-sm font-semibold text-gray-300 mb-3">Report Contents</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm text-gray-400">
          <div className="space-y-2">
            <p className="font-medium text-gray-300">Worker Analytics</p>
            <ul className="space-y-1 text-xs list-disc list-inside text-gray-500">
              <li>Track ID and effort scores per worker</li>
              <li>Average and peak activity scores</li>
              <li>Total engagement events</li>
              <li>Effort classification (HIGH / MEDIUM / LOW)</li>
            </ul>
          </div>
          <div className="space-y-2">
            <p className="font-medium text-gray-300">Customer Analytics</p>
            <ul className="space-y-1 text-xs list-disc list-inside text-gray-500">
              <li>Customer entry and exit times</li>
              <li>Total dwell time per visit</li>
              <li>Zone visit sequences</li>
              <li>Behavior classification</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  )
}
