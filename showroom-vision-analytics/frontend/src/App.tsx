import { BrowserRouter, NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { Activity, BarChart2, MapPin, Users, FileText, Camera } from 'lucide-react'
import Dashboard from './pages/Dashboard'
import Workers from './pages/Workers'
import Customers from './pages/Customers'
import Heatmap from './pages/Heatmap'
import Reports from './pages/Reports'

const NAV = [
  { to: '/', icon: Activity, label: 'Dashboard', exact: true },
  { to: '/workers', icon: Users, label: 'Workers', exact: false },
  { to: '/customers', icon: Camera, label: 'Customers', exact: false },
  { to: '/heatmap', icon: MapPin, label: 'Heatmap', exact: false },
  { to: '/reports', icon: FileText, label: 'Reports', exact: false },
]

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex h-screen overflow-hidden">
        {/* Sidebar */}
        <aside className="w-56 flex-shrink-0 bg-gray-900 border-r border-gray-800 flex flex-col">
          <div className="p-5 border-b border-gray-800">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 bg-brand-600 rounded-lg flex items-center justify-center">
                <BarChart2 size={16} className="text-white" />
              </div>
              <div>
                <p className="text-sm font-bold text-white">ShowroomVA</p>
                <p className="text-xs text-gray-500">Vision Analytics</p>
              </div>
            </div>
          </div>

          <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
            {NAV.map(({ to, icon: Icon, label, exact }) => (
              <NavLink
                key={to}
                to={to}
                end={exact}
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
              >
                <Icon size={16} />
                {label}
              </NavLink>
            ))}
          </nav>

          <div className="p-4 border-t border-gray-800 text-xs text-gray-600">
            YOLOv8x · ByteTrack · v1.0
          </div>
        </aside>

        {/* Main content */}
        <main className="flex-1 overflow-y-auto bg-gray-950">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/workers" element={<Workers />} />
            <Route path="/customers" element={<Customers />} />
            <Route path="/heatmap" element={<Heatmap />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
