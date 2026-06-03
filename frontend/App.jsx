import { BrowserRouter, Routes, Route } from 'react-router-dom'
import StorePage         from './src/pages/StorePage'
import NegotiatePage     from './src/pages/NegotiatePage'
import WidgetPage        from './src/pages/WidgetPage'
import MerchantDashboard from './src/pages/MerchantDashboard'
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

        {/* ── Merchant control panel ── */}
        <Route path="/dashboard"           element={<MerchantDashboard />} />
      </Routes>
    </BrowserRouter>
  )
}