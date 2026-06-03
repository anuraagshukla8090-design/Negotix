/**
 * PriceDisplay — shows the current price on the table with animated transitions.
 * Displays list price (struck through), current offer, and savings badge.
 */
import { useEffect, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import React from 'react'

function useAnimatedPrice(target) {
  const [display, setDisplay] = useState(target)
  const prev = useRef(target)

  useEffect(() => {
    if (prev.current === target) return
    const start = prev.current
    const end   = target
    const delta = end - start
    const dur   = 600
    const t0    = performance.now()

    function tick(now) {
      const p = Math.min((now - t0) / dur, 1)
      const ease = 1 - Math.pow(1 - p, 3)
      setDisplay(start + delta * ease)
      if (p < 1) requestAnimationFrame(tick)
      else { setDisplay(end); prev.current = end }
    }
    requestAnimationFrame(tick)
  }, [target])

  return display
}

const STATE_LABELS = {
  greeting: null,
  offer:    { text: 'Asking price',  color: 'var(--ink-muted)' },
  counter:  { text: 'Counter offer', color: 'var(--gold-dark)' },
  accepted: { text: 'Deal locked!',  color: 'var(--sage)' },
  rejected: { text: 'No deal',       color: 'var(--rust)' },
}

export default function PriceDisplay({ priceInfo, state }) {
  if (!priceInfo) return null

  const { list_price, current_offer, discount_pct, currency } = priceInfo
  const animatedPrice = useAnimatedPrice(current_offer)
  const label = STATE_LABELS[state]
  const hasDiscount = discount_pct > 0
  const sym = currency === 'USD' ? '$' : currency

  return (
    <div style={{ textAlign: 'center', padding: '20px 0 8px' }}>

      {/* State label */}
      <AnimatePresence mode="wait">
        {label && (
          <motion.p
            key={state}
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 6 }}
            style={{
              fontSize:      11,
              fontWeight:    500,
              letterSpacing: '0.1em',
              textTransform: 'uppercase',
              color:         label.color,
              marginBottom:  8,
            }}
          >
            {label.text}
          </motion.p>
        )}
      </AnimatePresence>

      {/* Main price */}
      <motion.div
        key={Math.round(current_offer)}
        initial={{ scale: 0.95, opacity: 0.7 }}
        animate={{ scale: 1,    opacity: 1 }}
        transition={{ duration: 0.3, ease: 'easeOut' }}
        style={{
          fontFamily: 'var(--font-display)',
          fontSize:   52,
          fontWeight: 300,
          lineHeight: 1,
          color:      state === 'accepted' ? 'var(--sage)' :
                      state === 'rejected' ? 'var(--rust)' : 'var(--ink)',
          letterSpacing: '-0.02em',
        }}
      >
        {sym}{animatedPrice.toFixed(2)}
      </motion.div>

      {/* List price + savings */}
      {hasDiscount && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10, marginTop: 8 }}
        >
          <span style={{
            fontFamily:     'var(--font-display)',
            fontSize:       20,
            color:          'var(--ink-ghost)',
            textDecoration: 'line-through',
          }}>
            {sym}{list_price.toFixed(2)}
          </span>
          <AnimatePresence>
            <motion.span
              key={discount_pct}
              initial={{ scale: 0.8, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              style={{
                background:    'var(--gold)',
                color:         '#fff',
                fontSize:      11,
                fontWeight:    600,
                letterSpacing: '0.06em',
                padding:       '3px 8px',
                borderRadius:  'var(--radius-sm)',
              }}
            >
              -{discount_pct.toFixed(1)}%
            </motion.span>
          </AnimatePresence>
        </motion.div>
      )}

      {/* Savings amount */}
      {hasDiscount && (
        <p style={{ fontSize: 12, color: 'var(--ink-ghost)', marginTop: 4 }}>
          You save {sym}{(list_price - current_offer).toFixed(2)}
        </p>
      )}
    </div>
  )
}