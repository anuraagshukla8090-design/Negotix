/**
 * DealTimeline — horizontal breadcrumb showing each offer/counter in sequence.
 * Builds from the message history: picks out every message that has a price attached.
 */
import { motion } from 'framer-motion'
import React from 'react'
export default function DealTimeline({ messages, listPrice, currency = 'USD' }) {
  const sym = currency === 'USD' ? '$' : currency

  // Extract only messages that carry a price (assistant counter-offers + deals)
  const priceEvents = messages
    .filter(m => m.price && m.price > 0)
    .map((m, i) => ({
      id:    i,
      role:  m.role,
      price: m.price,
      state: m.state,
      discountPct: m.discountPct,
    }))

  if (priceEvents.length === 0) return null

  return (
    <div style={{ padding: '12px 0 4px' }}>
      <p style={{
        fontSize: 10, fontWeight: 500, letterSpacing: '0.09em',
        textTransform: 'uppercase', color: 'var(--ink-ghost)', marginBottom: 10,
      }}>
        Offer timeline
      </p>

      <div style={{
        display:        'flex',
        alignItems:     'center',
        overflowX:      'auto',
        gap:            0,
        paddingBottom:  4,
      }}>
        {/* List price starting point */}
        <TimelineDot
          label="List"
          price={`${sym}${listPrice.toFixed(0)}`}
          color="var(--ink-ghost)"
          index={-1}
        />
        <Connector />

        {priceEvents.map((ev, i) => {
          const isLast    = i === priceEvents.length - 1
          const isAccepted = ev.state === 'accepted'
          const color = isAccepted ? 'var(--sage)' :
                        ev.role === 'user' ? 'var(--ink-muted)' : 'var(--gold-dark)'

          return (
            <motion.div
              key={ev.id}
              style={{ display: 'flex', alignItems: 'center' }}
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.08, duration: 0.3 }}
            >
              <TimelineDot
                label={ev.role === 'user' ? 'You' : 'Alex'}
                price={`${sym}${ev.price.toFixed(0)}`}
                color={color}
                isLast={isLast && isAccepted}
                index={i}
              />
              {!isLast && <Connector />}
            </motion.div>
          )
        })}
      </div>
    </div>
  )
}

function TimelineDot({ label, price, color, isLast, index }) {
  return (
    <div style={{
      display:       'flex',
      flexDirection: 'column',
      alignItems:    'center',
      gap:           4,
      minWidth:      52,
    }}>
      <div style={{
        width:        isLast ? 10 : 8,
        height:       isLast ? 10 : 8,
        borderRadius: '50%',
        background:   color,
        boxShadow:    isLast ? `0 0 0 3px ${color}33` : 'none',
        transition:   'all 0.3s ease',
      }} />
      <span style={{ fontSize: 9, color, fontWeight: 600, whiteSpace: 'nowrap' }}>
        {price}
      </span>
      <span style={{ fontSize: 9, color: 'var(--ink-ghost)', whiteSpace: 'nowrap' }}>
        {label}
      </span>
    </div>
  )
}

function Connector() {
  return (
    <div style={{
      width:       20,
      height:      1,
      background:  'var(--ink-ghost)',
      opacity:     0.4,
      marginBottom: 18,
      flexShrink:  0,
    }} />
  )
}