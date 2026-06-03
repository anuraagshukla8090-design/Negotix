/**
 * MerchantDashboard — 3-tab control panel for merchants.
 *
 * Tab 1 — Products: list products, toggle negotiation, set max discount
 * Tab 2 — Activity: recent negotiation events with outcome badges
 * Tab 3 — Settings: agent name, tone, welcome message
 *
 * All data is fetched from /api/v1/merchant/* endpoints.
 * Auth header is sent automatically by the shared axios instance.
 */
import React, { useState, useEffect, useCallback } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  BarChart3, Package, Settings, Zap, TrendingUp, TrendingDown,
  CheckCircle, XCircle, Clock, RefreshCw, Save, ToggleLeft, ToggleRight,
  ChevronRight, AlertCircle, Percent,
} from 'lucide-react'
import {
  getMerchantProducts, updateProductConfig,
  getMerchantSettings, updateMerchantSettings,
  getRecentActivity, getAnalyticsSummary,
} from '../api/client'

// ── Design tokens (match global.css) ──────────────────────────────────────────
const C = {
  cream:     '#F7F4EF',
  creamDark: '#EDE8E0',
  ink:       '#1A1714',
  inkSoft:   '#3D3830',
  inkMuted:  '#7A7268',
  inkGhost:  '#B8B0A4',
  gold:      '#C9A84C',
  goldLight: '#E8D08A',
  rust:      '#B85C38',
  sage:      '#5C7A62',
  sageLight: '#E8F0E9',
  white:     '#fff',
}

const TABS = [
  { id: 'products', label: 'Products',  icon: Package  },
  { id: 'activity', label: 'Activity',  icon: BarChart3 },
  { id: 'settings', label: 'Settings',  icon: Settings  },
]

// ── Root ──────────────────────────────────────────────────────────────────────

export default function MerchantDashboard() {
  const [tab, setTab] = useState('products')

  return (
    <div style={{
      minHeight:  '100vh',
      background: C.cream,
      fontFamily: '"DM Sans", system-ui, sans-serif',
      color:      C.ink,
    }}>
      <DashboardHeader />

      {/* Tab bar */}
      <div style={{
        background:   C.white,
        borderBottom: `1px solid ${C.creamDark}`,
        position:     'sticky',
        top:          0,
        zIndex:       10,
      }}>
        <div style={{
          maxWidth: 1100, margin: '0 auto', padding: '0 32px',
          display: 'flex', gap: 0,
        }}>
          {TABS.map(t => {
            const Icon   = t.icon
            const active = tab === t.id
            return (
              <button
                key={t.id}
                id={`tab-${t.id}`}
                onClick={() => setTab(t.id)}
                style={{
                  display:       'flex',
                  alignItems:    'center',
                  gap:           8,
                  padding:       '16px 20px',
                  border:        'none',
                  background:    'none',
                  cursor:        'pointer',
                  fontFamily:    'inherit',
                  fontSize:      14,
                  fontWeight:    active ? 600 : 400,
                  color:         active ? C.ink : C.inkMuted,
                  borderBottom:  active ? `2px solid ${C.ink}` : '2px solid transparent',
                  transition:    'color 0.15s, border-color 0.15s',
                  whiteSpace:    'nowrap',
                }}
              >
                <Icon size={15} />
                {t.label}
              </button>
            )
          })}
        </div>
      </div>

      {/* Tab panels */}
      <div style={{ maxWidth: 1100, margin: '0 auto', padding: '32px' }}>
        <AnimatePresence mode="wait">
          {tab === 'products' && (
            <motion.div key="products"
              initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
              <ProductsTab />
            </motion.div>
          )}
          {tab === 'activity' && (
            <motion.div key="activity"
              initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
              <ActivityTab />
            </motion.div>
          )}
          {tab === 'settings' && (
            <motion.div key="settings"
              initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
              <SettingsTab />
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}

// ── Header ─────────────────────────────────────────────────────────────────────

function DashboardHeader() {
  return (
    <header style={{
      background:   C.ink,
      padding:      '0 32px',
      height:       60,
      display:      'flex',
      alignItems:   'center',
      gap:          14,
    }}>
      <div style={{
        width: 30, height: 30, borderRadius: 8,
        background: C.gold,
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}>
        <Zap size={16} color={C.ink} strokeWidth={2.5} />
      </div>
      <div>
        <p style={{ color: C.white, fontSize: 15, fontWeight: 600, margin: 0, lineHeight: 1.2 }}>
          Negotiation Engine
        </p>
        <p style={{ color: C.inkGhost, fontSize: 11, margin: 0 }}>
          Merchant Control Panel
        </p>
      </div>
    </header>
  )
}

// ── Products Tab ───────────────────────────────────────────────────────────────

function ProductsTab() {
  const [loading,  setLoading]  = useState(true)
  const [products, setProducts] = useState([])
  const [saving,   setSaving]   = useState({})
  const [configs,  setConfigs]  = useState({})
  const [toast,    setToast]    = useState(null)
  const [error,    setError]    = useState(null)

  useEffect(() => {
    getMerchantProducts('mock')
      .then(data => {
        setProducts(data.products || [])
        const initial = {}
        ;(data.products || []).forEach(p => { initial[p.product_id] = p.config })
        setConfigs(initial)
      })
      .catch(() => setError('Failed to load products. Make sure the backend is running.'))
      .finally(() => setLoading(false))
  }, [])

  function updateLocal(productId, field, value) {
    setConfigs(prev => ({
      ...prev,
      [productId]: { ...prev[productId], [field]: value },
    }))
  }

  async function saveConfig(productId) {
    setSaving(prev => ({ ...prev, [productId]: true }))
    try {
      await updateProductConfig(productId, configs[productId])
      showToast(`Saved for ${products.find(p => p.product_id === productId)?.name}`)
    } catch {
      showToast('Failed to save — try again', true)
    } finally {
      setSaving(prev => ({ ...prev, [productId]: false }))
    }
  }

  function showToast(msg, isError = false) {
    setToast({ msg, isError })
    setTimeout(() => setToast(null), 3000)
  }

  if (loading) return <LoadingState label="Loading products…" />
  if (error)   return <ErrorState msg={error} />

  return (
    <div>
      <SectionHeading
        title="Negotiable Products"
        sub={`${products.length} products · Toggle negotiation and set max discount per product`}
      />

      {products.length === 0 && (
        <EmptyState icon={<Package size={32} color={C.inkGhost} />} msg="No products found." />
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        {products.map(p => {
          const cfg     = configs[p.product_id] || {}
          const enabled = cfg.negotiation_enabled !== false
          const disc    = cfg.max_discount_pct ?? 20
          const isSave  = saving[p.product_id]

          return (
            <motion.div
              key={p.product_id}
              layout
              style={{
                background:   C.white,
                borderRadius: 14,
                padding:      '18px 22px',
                boxShadow:    '0 1px 8px rgba(26,23,20,0.06)',
                display:      'grid',
                gridTemplateColumns: '48px 1fr auto',
                gap:          16,
                alignItems:   'center',
                opacity:      enabled ? 1 : 0.65,
                transition:   'opacity 0.2s',
              }}
            >
              {/* Product image */}
              <div style={{
                width: 48, height: 48, borderRadius: 10,
                background: C.creamDark, overflow: 'hidden', flexShrink: 0,
              }}>
                {p.image_url
                  ? <img src={p.image_url} alt={p.name} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                  : <div style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                      <Package size={20} color={C.inkGhost} />
                    </div>
                }
              </div>

              {/* Product info + controls */}
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
                  <p style={{ fontWeight: 600, fontSize: 14, margin: 0 }}>{p.name}</p>
                  <span style={{ fontSize: 11, color: C.inkMuted }}>
                    ${p.list_price?.toFixed(2)} · {p.category || 'General'}
                  </span>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: 20, flexWrap: 'wrap' }}>
                  {/* Negotiation toggle */}
                  <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
                    <button
                      id={`toggle-${p.product_id}`}
                      onClick={() => updateLocal(p.product_id, 'negotiation_enabled', !enabled)}
                      style={{ background: 'none', border: 'none', cursor: 'pointer', display: 'flex', padding: 0 }}
                      aria-label={`Toggle negotiation for ${p.name}`}
                    >
                      {enabled
                        ? <ToggleRight size={26} color={C.sage} strokeWidth={1.5} />
                        : <ToggleLeft  size={26} color={C.inkGhost} strokeWidth={1.5} />
                      }
                    </button>
                    <span style={{ fontSize: 13, color: enabled ? C.sage : C.inkGhost }}>
                      {enabled ? 'Negotiation ON' : 'Negotiation OFF'}
                    </span>
                  </label>

                  {/* Discount slider */}
                  {enabled && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Percent size={13} color={C.inkMuted} />
                      <span style={{ fontSize: 12, color: C.inkMuted, whiteSpace: 'nowrap' }}>
                        Max discount:
                      </span>
                      <input
                        id={`disc-${p.product_id}`}
                        type="range" min={5} max={40} step={1}
                        value={disc}
                        onChange={e => updateLocal(p.product_id, 'max_discount_pct', Number(e.target.value))}
                        style={{ width: 100, accentColor: C.gold, cursor: 'pointer' }}
                      />
                      <span style={{
                        fontSize: 13, fontWeight: 700,
                        color: disc >= 30 ? C.rust : disc >= 20 ? C.gold : C.sage,
                        minWidth: 32,
                      }}>
                        {disc}%
                      </span>
                    </div>
                  )}
                </div>
              </div>

              {/* Save button */}
              <button
                id={`save-${p.product_id}`}
                onClick={() => saveConfig(p.product_id)}
                disabled={isSave}
                style={{
                  display:      'flex',
                  alignItems:   'center',
                  gap:          6,
                  padding:      '8px 16px',
                  borderRadius: 8,
                  border:       `1px solid ${C.creamDark}`,
                  background:   isSave ? C.cream : C.white,
                  color:        isSave ? C.inkGhost : C.inkSoft,
                  fontSize:     13,
                  fontWeight:   500,
                  cursor:       isSave ? 'wait' : 'pointer',
                  fontFamily:   'inherit',
                  whiteSpace:   'nowrap',
                  transition:   'background 0.15s',
                }}
              >
                {isSave ? <RefreshCw size={13} style={{ animation: 'spin 1s linear infinite' }} /> : <Save size={13} />}
                {isSave ? 'Saving…' : 'Save'}
              </button>
            </motion.div>
          )
        })}
      </div>

      {/* Toast notification */}
      <AnimatePresence>
        {toast && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 20 }}
            style={{
              position:     'fixed',
              bottom:       32,
              left:         '50%',
              transform:    'translateX(-50%)',
              background:   toast.isError ? C.rust : C.ink,
              color:        C.white,
              padding:      '10px 22px',
              borderRadius: 30,
              fontSize:     13,
              fontWeight:   500,
              zIndex:       100,
              whiteSpace:   'nowrap',
              boxShadow:    '0 4px 20px rgba(0,0,0,0.2)',
            }}
          >
            {toast.msg}
          </motion.div>
        )}
      </AnimatePresence>

      <style>{`@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }`}</style>
    </div>
  )
}

// ── Activity Tab ───────────────────────────────────────────────────────────────

function ActivityTab() {
  const [loading,  setLoading]  = useState(true)
  const [events,   setEvents]   = useState([])
  const [summary,  setSummary]  = useState(null)
  const [error,    setError]    = useState(null)

  const load = useCallback(() => {
    setLoading(true)
    Promise.all([getRecentActivity(50), getAnalyticsSummary()])
      .then(([act, sum]) => {
        setEvents(act.events || [])
        setSummary(sum)
      })
      .catch(() => setError('Failed to load activity. Make sure the backend is running.'))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  if (loading) return <LoadingState label="Loading activity…" />
  if (error)   return <ErrorState msg={error} />

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', marginBottom: 24 }}>
        <SectionHeading
          title="Negotiation Activity"
          sub="Last 50 negotiation turns across all sessions"
        />
        <button
          id="refresh-activity"
          onClick={load}
          style={{
            display: 'flex', alignItems: 'center', gap: 6,
            padding: '8px 14px', borderRadius: 8,
            border: `1px solid ${C.creamDark}`, background: C.white,
            color: C.inkMuted, fontSize: 13, cursor: 'pointer', fontFamily: 'inherit',
          }}
        >
          <RefreshCw size={13} /> Refresh
        </button>
      </div>

      {/* Summary cards */}
      {summary && (
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))',
          gap: 14, marginBottom: 28,
        }}>
          <StatCard label="Total"      value={summary.total_negotiations} color={C.ink}  />
          <StatCard label="Accepted"   value={summary.total_accepted}     color={C.sage} icon={<TrendingUp size={14} />} />
          <StatCard label="Rejected"   value={summary.total_rejected}     color={C.rust} icon={<TrendingDown size={14} />} />
          <StatCard label="Accept rate" value={`${summary.acceptance_rate_pct}%`} color={C.gold} />
          <StatCard label="Avg discount" value={`${summary.avg_discount_pct}%`}   color={C.inkSoft} />
          <StatCard label="Avg rounds"  value={summary.avg_rounds}                color={C.inkSoft} />
        </div>
      )}

      {events.length === 0 && (
        <EmptyState
          icon={<BarChart3 size={32} color={C.inkGhost} />}
          msg="No activity yet. Start a negotiation to see data here."
        />
      )}

      {/* Events table */}
      {events.length > 0 && (
        <div style={{
          background: C.white, borderRadius: 14,
          overflow: 'hidden',
          boxShadow: '0 1px 8px rgba(26,23,20,0.06)',
        }}>
          {/* Table header */}
          <div style={{
            display: 'grid',
            gridTemplateColumns: '100px 1fr 80px 90px 80px 80px',
            padding: '12px 20px',
            background: C.cream,
            borderBottom: `1px solid ${C.creamDark}`,
            fontSize: 11, fontWeight: 600,
            color: C.inkMuted, textTransform: 'uppercase', letterSpacing: '0.05em',
          }}>
            <span>Outcome</span>
            <span>Product</span>
            <span>Platform</span>
            <span>Price</span>
            <span>Discount</span>
            <span>Rounds</span>
          </div>

          {events.map((e, i) => (
            <div key={e.event_id || i} style={{
              display: 'grid',
              gridTemplateColumns: '100px 1fr 80px 90px 80px 80px',
              padding: '13px 20px',
              borderBottom: i < events.length - 1 ? `1px solid ${C.cream}` : 'none',
              alignItems: 'center',
              fontSize: 13,
              transition: 'background 0.1s',
            }}
            onMouseEnter={ev => ev.currentTarget.style.background = C.cream}
            onMouseLeave={ev => ev.currentTarget.style.background = 'transparent'}
            >
              <OutcomeBadge type={e.event_type} />
              <span style={{ color: C.inkSoft, fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {e.product_id}
              </span>
              <span style={{ color: C.inkMuted, fontSize: 11 }}>{e.platform}</span>
              <span style={{ fontWeight: 600, color: C.ink }}>
                {e.validated_price ? `$${e.validated_price.toFixed(2)}` : '—'}
              </span>
              <span style={{ color: e.discount_pct > 0 ? C.sage : C.inkGhost, fontWeight: e.discount_pct > 0 ? 600 : 400 }}>
                {e.discount_pct > 0 ? `-${e.discount_pct.toFixed(1)}%` : '—'}
              </span>
              <span style={{ color: C.inkMuted }}>{e.round_count}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ── Settings Tab ───────────────────────────────────────────────────────────────

const TONES = [
  { value: 'friendly',      label: 'Friendly',      desc: 'Warm, approachable, conversational' },
  { value: 'professional',  label: 'Professional',  desc: 'Polished, formal, precise' },
  { value: 'casual',        label: 'Casual',        desc: 'Relaxed, informal, like a friend' },
  { value: 'enthusiastic',  label: 'Enthusiastic',  desc: 'Energetic, positive, upbeat' },
]

function SettingsTab() {
  const [loading, setLoading] = useState(true)
  const [saving,  setSaving]  = useState(false)
  const [saved,   setSaved]   = useState(false)
  const [error,   setError]   = useState(null)
  const [form,    setForm]    = useState({
    agent_name:      'Alex',
    agent_tone:      'friendly',
    welcome_message: '',
  })

  useEffect(() => {
    getMerchantSettings()
      .then(s => setForm({ agent_name: s.agent_name, agent_tone: s.agent_tone, welcome_message: s.welcome_message || '' }))
      .catch(() => setError('Failed to load settings.'))
      .finally(() => setLoading(false))
  }, [])

  async function handleSave() {
    setSaving(true)
    setSaved(false)
    try {
      await updateMerchantSettings(form)
      setSaved(true)
      setTimeout(() => setSaved(false), 3000)
    } catch {
      setError('Failed to save settings.')
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <LoadingState label="Loading settings…" />

  return (
    <div style={{ maxWidth: 620 }}>
      <SectionHeading
        title="Agent Settings"
        sub="Customize how your negotiation agent talks to customers"
      />

      {error && (
        <div style={{
          display: 'flex', alignItems: 'center', gap: 8,
          background: '#FEF2F2', border: '1px solid #FCA5A5',
          borderRadius: 10, padding: '12px 16px', marginBottom: 20,
          fontSize: 13, color: '#991B1B',
        }}>
          <AlertCircle size={15} /> {error}
        </div>
      )}

      <Card>
        {/* Agent name */}
        <FieldGroup label="Agent Name" hint="The name your negotiation AI introduces itself as">
          <input
            id="setting-agent-name"
            type="text"
            value={form.agent_name}
            onChange={e => setForm(f => ({ ...f, agent_name: e.target.value }))}
            maxLength={32}
            style={inputStyle}
            placeholder="Alex"
          />
        </FieldGroup>

        <Divider />

        {/* Tone */}
        <FieldGroup label="Conversation Tone" hint="How your agent communicates with buyers">
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            {TONES.map(t => (
              <button
                key={t.value}
                id={`tone-${t.value}`}
                onClick={() => setForm(f => ({ ...f, agent_tone: t.value }))}
                style={{
                  padding:      '12px 14px',
                  borderRadius: 10,
                  border:       `2px solid ${form.agent_tone === t.value ? C.ink : C.creamDark}`,
                  background:   form.agent_tone === t.value ? C.ink : C.white,
                  color:        form.agent_tone === t.value ? C.white : C.inkSoft,
                  cursor:       'pointer',
                  textAlign:    'left',
                  fontFamily:   'inherit',
                  transition:   'all 0.15s',
                }}
              >
                <p style={{ fontSize: 13, fontWeight: 600, margin: '0 0 2px' }}>{t.label}</p>
                <p style={{ fontSize: 11, opacity: 0.7, margin: 0 }}>{t.desc}</p>
              </button>
            ))}
          </div>
        </FieldGroup>

        <Divider />

        {/* Welcome message */}
        <FieldGroup
          label="Custom Welcome Message"
          hint="Shown at the start of every negotiation. Leave blank for the default greeting."
        >
          <textarea
            id="setting-welcome-msg"
            value={form.welcome_message}
            onChange={e => setForm(f => ({ ...f, welcome_message: e.target.value }))}
            rows={3}
            maxLength={500}
            placeholder="Hi! I'm Alex. I'd love to help you get the best price on this item…"
            style={{ ...inputStyle, resize: 'vertical', lineHeight: 1.5 }}
          />
          <p style={{ fontSize: 11, color: C.inkGhost, marginTop: 4, marginBottom: 0 }}>
            {form.welcome_message.length} / 500
          </p>
        </FieldGroup>
      </Card>

      {/* Preview box */}
      <div style={{
        background: C.cream,
        borderRadius: 12, padding: '16px 18px',
        border: `1px solid ${C.creamDark}`,
        marginTop: 16, marginBottom: 24,
      }}>
        <p style={{ fontSize: 11, color: C.inkMuted, marginBottom: 8, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
          Preview greeting
        </p>
        <div style={{
          display: 'flex', gap: 10, alignItems: 'flex-start',
        }}>
          <div style={{
            width: 30, height: 30, flexShrink: 0,
            borderRadius: '50%', background: C.ink,
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 13, color: C.white, fontFamily: 'Georgia, serif', fontStyle: 'italic',
          }}>
            {form.agent_name?.[0]?.toUpperCase() || 'A'}
          </div>
          <div style={{
            background: C.white, borderRadius: '12px 12px 12px 4px',
            padding: '10px 14px', fontSize: 13, color: C.inkSoft, lineHeight: 1.5,
            maxWidth: '80%',
          }}>
            {form.welcome_message ||
              `Hi! I'm ${form.agent_name || 'Alex'}. I see you're interested in this item — I'd love to help you get the best deal. What price were you thinking?`
            }
          </div>
        </div>
      </div>

      {/* Save button */}
      <button
        id="save-settings"
        onClick={handleSave}
        disabled={saving}
        style={{
          display:      'flex',
          alignItems:   'center',
          gap:          8,
          padding:      '12px 28px',
          borderRadius: 10,
          border:       'none',
          background:   saved ? C.sage : C.ink,
          color:        C.white,
          fontSize:     14,
          fontWeight:   600,
          cursor:       saving ? 'wait' : 'pointer',
          fontFamily:   'inherit',
          transition:   'background 0.2s',
        }}
      >
        {saving ? <RefreshCw size={15} style={{ animation: 'spin 1s linear infinite' }} /> : <Save size={15} />}
        {saving ? 'Saving…' : saved ? '✓ Saved!' : 'Save Settings'}
      </button>

      <style>{`@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }`}</style>
    </div>
  )
}

// ── Shared sub-components ──────────────────────────────────────────────────────

function SectionHeading({ title, sub }) {
  return (
    <div style={{ marginBottom: 20 }}>
      <h1 style={{ fontSize: 22, fontWeight: 700, margin: '0 0 4px', color: C.ink }}>{title}</h1>
      {sub && <p style={{ fontSize: 13, color: C.inkMuted, margin: 0 }}>{sub}</p>}
    </div>
  )
}

function StatCard({ label, value, color, icon }) {
  return (
    <div style={{
      background: C.white, borderRadius: 12, padding: '16px 18px',
      boxShadow: '0 1px 6px rgba(26,23,20,0.05)',
    }}>
      <p style={{ fontSize: 11, color: C.inkMuted, margin: '0 0 6px', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
        {label}
      </p>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
        {icon && <span style={{ color }}>{icon}</span>}
        <p style={{ fontSize: 24, fontWeight: 800, margin: 0, color }}>{value}</p>
      </div>
    </div>
  )
}

function OutcomeBadge({ type }) {
  const map = {
    accepted: { bg: '#DCFCE7', color: '#15803D', icon: <CheckCircle size={11} />, label: 'Accepted' },
    rejected: { bg: '#FEE2E2', color: '#DC2626', icon: <XCircle size={11} />, label: 'Rejected' },
    turn:     { bg: '#F3F4F6', color: '#6B7280', icon: <Clock size={11} />, label: 'Turn' },
  }
  const s = map[type] || map.turn
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 4,
      background: s.bg, color: s.color,
      padding: '3px 8px', borderRadius: 20,
      fontSize: 11, fontWeight: 600, whiteSpace: 'nowrap',
    }}>
      {s.icon} {s.label}
    </span>
  )
}

function Card({ children }) {
  return (
    <div style={{
      background: C.white, borderRadius: 14,
      boxShadow: '0 1px 8px rgba(26,23,20,0.06)',
      overflow: 'hidden',
    }}>
      {children}
    </div>
  )
}

function FieldGroup({ label, hint, children }) {
  return (
    <div style={{ padding: '20px 22px' }}>
      <label style={{ display: 'block', marginBottom: 6 }}>
        <p style={{ fontSize: 14, fontWeight: 600, color: C.ink, margin: '0 0 3px' }}>{label}</p>
        {hint && <p style={{ fontSize: 12, color: C.inkMuted, margin: 0 }}>{hint}</p>}
      </label>
      <div style={{ marginTop: 10 }}>{children}</div>
    </div>
  )
}

function Divider() {
  return <div style={{ height: 1, background: C.cream }} />
}

function LoadingState({ label }) {
  return (
    <div style={{ textAlign: 'center', padding: '64px 32px' }}>
      <motion.div animate={{ rotate: 360 }} transition={{ repeat: Infinity, duration: 1, ease: 'linear' }}
        style={{ display: 'inline-block', marginBottom: 14 }}>
        <RefreshCw size={24} color={C.inkGhost} />
      </motion.div>
      <p style={{ color: C.inkMuted, fontSize: 14, margin: 0 }}>{label}</p>
    </div>
  )
}

function ErrorState({ msg }) {
  return (
    <div style={{
      textAlign: 'center', padding: '48px 32px',
      background: C.white, borderRadius: 14,
      boxShadow: '0 1px 8px rgba(26,23,20,0.06)',
    }}>
      <AlertCircle size={28} color={C.rust} style={{ marginBottom: 12 }} />
      <p style={{ color: C.rust, fontSize: 14, margin: 0 }}>{msg}</p>
    </div>
  )
}

function EmptyState({ icon, msg }) {
  return (
    <div style={{
      textAlign: 'center', padding: '48px 32px',
      background: C.white, borderRadius: 14,
      boxShadow: '0 1px 8px rgba(26,23,20,0.06)',
    }}>
      <div style={{ marginBottom: 12 }}>{icon}</div>
      <p style={{ color: C.inkMuted, fontSize: 14, margin: 0 }}>{msg}</p>
    </div>
  )
}

const inputStyle = {
  width:        '100%',
  padding:      '10px 14px',
  borderRadius: 8,
  border:       `1px solid #EDE8E0`,
  fontSize:     14,
  fontFamily:   'inherit',
  color:        '#1A1714',
  outline:      'none',
  transition:   'border-color 0.15s',
  background:   '#fff',
}
