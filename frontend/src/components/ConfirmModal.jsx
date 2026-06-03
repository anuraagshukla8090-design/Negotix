/**
 * ConfirmModal — shown when negotiation state === 'accepted'.
 * Displays deal summary and triggers POST /confirm-deal.
 */
import { motion, AnimatePresence } from 'framer-motion'
import { CheckCircle, Loader } from 'lucide-react'
import React from 'react'

export default function ConfirmModal({ isOpen, priceInfo, product, deal, isConfirming, onConfirm, onContinue }) {
  if (!isOpen && !deal) return null

  const sym = priceInfo?.currency === 'USD' ? '$' : (priceInfo?.currency ?? '$')

  return (
    <AnimatePresence>
      {(isOpen || deal) && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          style={{
            position:       'fixed',
            inset:          0,
            background:     'rgba(26,23,20,0.55)',
            display:        'flex',
            alignItems:     'center',
            justifyContent: 'center',
            zIndex:         100,
            padding:        20,
            backdropFilter: 'blur(4px)',
          }}
        >
          <motion.div
            initial={{ scale: 0.92, opacity: 0, y: 20 }}
            animate={{ scale: 1, opacity: 1, y: 0 }}
            exit={{ scale: 0.96, opacity: 0 }}
            transition={{ type: 'spring', stiffness: 300, damping: 30 }}
            style={{
              background:   '#fff',
              borderRadius: 'var(--radius-xl)',
              padding:      '36px 32px',
              maxWidth:     440,
              width:        '100%',
              boxShadow:    'var(--shadow-lift)',
            }}
          >
            {deal ? (
              /* ── Confirmed state ── */
              <DealConfirmed deal={deal} product={product} sym={sym} onContinue={onContinue} />
            ) : (
              /* ── Pre-confirm state ── */
              <DealSummary
                priceInfo={priceInfo}
                product={product}
                sym={sym}
                isConfirming={isConfirming}
                onConfirm={onConfirm}
                onDecline={onContinue}
              />
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

function DealSummary({ priceInfo, product, sym, isConfirming, onConfirm, onDecline }) {
  const savings = priceInfo.list_price - priceInfo.current_offer

  return (
    <>
      <p style={{
        fontFamily:   'var(--font-display)',
        fontSize:     11,
        letterSpacing: '0.12em',
        textTransform: 'uppercase',
        color:        'var(--ink-ghost)',
        marginBottom: 6,
      }}>
        Deal offer accepted
      </p>
      <h2 style={{
        fontFamily: 'var(--font-display)',
        fontSize:   32,
        fontWeight: 300,
        color:      'var(--ink)',
        lineHeight: 1.1,
        marginBottom: 24,
      }}>
        Confirm your<br /><em>purchase</em>
      </h2>

      {/* Product row */}
      <div style={{
        display:       'flex',
        gap:           14,
        alignItems:    'center',
        padding:       '14px 0',
        borderTop:     '1px solid var(--cream-dark)',
        borderBottom:  '1px solid var(--cream-dark)',
        marginBottom:  20,
      }}>
        <img
          src={product.image_url}
          alt={product.name}
          style={{ width: 64, height: 64, objectFit: 'cover', borderRadius: 'var(--radius-md)' }}
        />
        <div style={{ flex: 1 }}>
          <p style={{ fontFamily: 'var(--font-display)', fontSize: 17, color: 'var(--ink)', lineHeight: 1.2 }}>
            {product.name}
          </p>
          <p style={{ fontSize: 12, color: 'var(--ink-ghost)', marginTop: 2 }}>{product.category}</p>
        </div>
      </div>

      {/* Price breakdown */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 28 }}>
        <PriceRow label="Original price"  value={`${sym}${priceInfo.list_price.toFixed(2)}`}    muted />
        <PriceRow label="Your negotiated price" value={`${sym}${priceInfo.current_offer.toFixed(2)}`} highlight />
        <PriceRow label="You save"        value={`${sym}${savings.toFixed(2)} (${priceInfo.discount_pct.toFixed(1)}%)`} accent />
      </div>

      {/* CTA */}
      <button
        onClick={onConfirm}
        disabled={isConfirming}
        style={{
          width:        '100%',
          padding:      '14px 0',
          borderRadius: 'var(--radius-md)',
          border:       'none',
          background:   'var(--ink)',
          color:        '#fff',
          fontSize:     14,
          fontWeight:   500,
          fontFamily:   'var(--font-body)',
          letterSpacing: '0.04em',
          cursor:       isConfirming ? 'wait' : 'pointer',
          display:      'flex',
          alignItems:   'center',
          justifyContent: 'center',
          gap:          8,
          marginBottom: 10,
          transition:   'var(--transition)',
        }}
      >
        {isConfirming ? <Loader size={16} style={{ animation: 'spin 1s linear infinite' }} /> : null}
        {isConfirming ? 'Processing…' : 'Confirm Deal'}
      </button>
      <button
        onClick={onDecline}
        style={{
          width:        '100%',
          padding:      '10px 0',
          borderRadius: 'var(--radius-md)',
          border:       'none',
          background:   'transparent',
          color:        'var(--ink-muted)',
          fontSize:     13,
          fontFamily:   'var(--font-body)',
          cursor:       'pointer',
        }}
      >
        Keep negotiating
      </button>
    </>
  )
}

function DealConfirmed({ deal, product, sym, onContinue }) {
  return (
    <div style={{ textAlign: 'center' }}>
      <motion.div
        initial={{ scale: 0 }}
        animate={{ scale: 1 }}
        transition={{ type: 'spring', stiffness: 260, damping: 20, delay: 0.1 }}
        style={{ display: 'inline-block', color: 'var(--sage)', marginBottom: 16 }}
      >
        <CheckCircle size={52} strokeWidth={1.5} />
      </motion.div>

      <h2 style={{
        fontFamily: 'var(--font-display)',
        fontSize:   30,
        fontWeight: 300,
        color:      'var(--ink)',
        marginBottom: 8,
      }}>
        Deal complete!
      </h2>
      <p style={{ fontSize: 14, color: 'var(--ink-muted)', marginBottom: 24 }}>
        {deal.message}
      </p>

      <div style={{
        background:   'var(--cream)',
        borderRadius: 'var(--radius-md)',
        padding:      '16px 20px',
        marginBottom: 24,
        textAlign:    'left',
      }}>
        <p style={{ fontSize: 11, color: 'var(--ink-ghost)', textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 10 }}>
          Order summary
        </p>
        <PriceRow label="Final price" value={`${sym}${deal.deal_price.toFixed(2)}`} highlight />
        <PriceRow label="Saved"       value={`${sym}${(deal.original_price - deal.deal_price).toFixed(2)}`} accent />
        <PriceRow label="Order ref"   value={deal.confirmation_code} />
      </div>

      <button
        onClick={onContinue}
        style={{
          width:        '100%',
          padding:      '13px 0',
          borderRadius: 'var(--radius-md)',
          border:       'none',
          background:   'var(--ink)',
          color:        '#fff',
          fontSize:     14,
          fontFamily:   'var(--font-body)',
          cursor:       'pointer',
        }}
      >
        Continue shopping
      </button>
    </div>
  )
}

function PriceRow({ label, value, muted, highlight, accent }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '3px 0' }}>
      <span style={{ fontSize: 13, color: 'var(--ink-muted)' }}>{label}</span>
      <span style={{
        fontSize:   13,
        fontWeight: highlight ? 600 : 400,
        color:      accent    ? 'var(--sage)' :
                    muted     ? 'var(--ink-ghost)' : 'var(--ink)',
        textDecoration: muted ? 'line-through' : 'none',
      }}>
        {value}
      </span>
    </div>
  )
}