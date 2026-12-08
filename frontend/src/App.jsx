import { BrowserRouter, Routes, Route } from 'react-router-dom'
import StorePage         from './pages/StorePage'
import NegotiatePage     from './pages/NegotiatePage'
import WidgetPage        from './pages/WidgetPage'
import MerchantDashboard from './pages/MerchantDashboard'
import DemoPage          from './pages/DemoPage'
import './global.css'
import React from 'react'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* ── Shopper-facing ── */}
        <Route path="/"                    element={<StorePage />} />
        <Route path="/negotiate/:productId" element={<NegotiatePage />} />

        {/* ── Embeddable widget (iframe, no chrome) ── */}
        <Route path="/widget"              element={<WidgetPage />} />

        {/* ── Engine Inspector: see what the engine decides each turn ── */}
        <Route path="/demo"                element={<DemoPage />} />

        {/* ── Merchant control panel ── */}
        <Route path="/dashboard"           element={<MerchantDashboard />} />
      </Routes>
    </BrowserRouter>
  )
}
