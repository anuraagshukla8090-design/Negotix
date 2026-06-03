/**
 * LoyaltyBadge — displays customer tier, purchase count, points, and discount boost.
 * Shown in the negotiation sidebar so buyers see what they've unlocked.
 */
import { motion } from 'framer-motion'
import React from 'react'

const TIER_CONFIG = {
  guest:   { label: 'Guest',   color: '#B8B0A4', bg: '#F1EDE6', icon: '○' },
  regular: { label: 'Regular', color: '#7A7268', bg: '#EDE8E0', icon: '◐' },
  silver:  { label: 'Silver',  color: '#6B7A8D', bg: '#E8ECF0', icon: '◈' },
  gold:    { label: 'Gold',    color: '#8A6A1E', bg: '#F5EDD6', icon: '◆' },
  vip:     { label: 'VIP',     color: '#6B3A2A', bg: '#F0E6E0', icon: '★' },
}

export default function LoyaltyBadge({ loyalty }) {
  if (!loyalty) return null

  const tier   = TIER_CONFIG[loyalty.tier] ?? TIER_CONFIG.guest
  const hasBoost = loyalty.discount_boost_pct > 0

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: 'easeOut' }}
      style={{
        background:   tier.bg,
        borderRadius: 'var(--radius-md)',
        padding:      '14px 16px',
        border:       `1px solid ${tier.color}22`,
      }}
    >
      {/* Tier header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
        <span style={{
          fontSize: 13,
          color:    tier.color,
          fontWeight: 600,
          letterSpacing: '0.08em',
          textTransform: 'uppercase',
        }}>
          {tier.icon} {tier.label}
        </span>
      </div>

      {/* Stats row */}
      <div style={{ display: 'flex', gap: 16 }}>
        <Stat label="Purchases" value={loyalty.total_purchases} />
        <Stat label="Points" value={loyalty.loyalty_points.toLocaleString()} />
        {loyalty.total_spent > 0 && (
          <Stat label="Spent" value={`$${loyalty.total_spent.toLocaleString()}`} />
        )}
      </div>

      {/* Loyalty discount boost */}
      {hasBoost && (
        <motion.div
          initial={{ opacity: 0, scaleX: 0.9 }}
          animate={{ opacity: 1, scaleX: 1 }}
          transition={{ delay: 0.2, duration: 0.35 }}
          style={{
            marginTop:    10,
            paddingTop:   10,
            borderTop:    `1px solid ${tier.color}22`,
            fontSize:     12,
            color:        tier.color,
            display:      'flex',
            alignItems:   'center',
            gap:          6,
          }}
        >
          <span style={{ fontSize: 14 }}>↓</span>
          <span>
            Loyalty unlocked <strong>+{loyalty.discount_boost_pct}% extra discount</strong>
          </span>
        </motion.div>
      )}
    </motion.div>
  )
}

function Stat({ label, value }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
      <span style={{ fontSize: 10, color: 'var(--ink-ghost)', textTransform: 'uppercase', letterSpacing: '0.07em' }}>
        {label}
      </span>
      <span style={{ fontSize: 14, fontWeight: 500, color: 'var(--ink-soft)' }}>
        {value}
      </span>
    </div>
  )
}