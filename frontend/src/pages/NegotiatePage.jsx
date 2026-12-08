/**
 * NegotiatePage — two-column negotiation view.
 * Left: product info + price display + loyalty badge + deal timeline
 * Right: chat window
 * Floating: confirm modal when deal is accepted
 */
import { useState, useEffect } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowLeft } from 'lucide-react'
import { useNegotiation } from '../hooks/useNegotiation'
import ChatWindow    from '../components/ChatWindow'
import PriceDisplay  from '../components/PriceDisplay'
import LoyaltyBadge  from '../components/LoyaltyBadge'
import DealTimeline  from '../components/DealTimeline'
import ConfirmModal  from '../components/ConfirmModal'
import React from 'react'

export default function NegotiatePage() {
  const { state: routeState }  = useLocation()
  const navigate               = useNavigate()
  const { productId }          = useParams()
  const [showConfirm, setShowConfirm] = useState(false)

  const product = routeState?.product
  const user    = routeState?.user ?? { id: 'GUEST', label: 'Guest', tier: 'guest' }

  const {
    messages, state, priceInfo, loyaltyInfo, roundCount,
    isTerminal, isSending, isConfirming, error, deal,
    sendMessage, confirmDeal, reset, isAccepted,
  } = useNegotiation({
    userId:   user.id,
    product,
    platform: 'mock',
  })

  // Auto-show confirm modal when deal accepted
  useEffect(() => {
    if (isAccepted && !deal) setShowConfirm(true)
  }, [isAccepted, deal])

  if (!product) {
    return (
      <div style={{ padding: 40, textAlign: 'center' }}>
        <p style={{ fontFamily: 'var(--font-display)', fontSize: 22, color: 'var(--ink-muted)', fontStyle: 'italic' }}>
          No product selected.
        </p>
        <button onClick={() => navigate('/')} style={{ marginTop: 16, cursor: 'pointer' }}>
          ← Back to store
        </button>
      </div>
    )
  }

  const maxRounds = product.pricing?.max_rounds ?? 4

  return (
    <>
      {/* ── Layout ──────────────────────────────────────────── */}
      <div style={{
        minHeight:   '100vh',
        display:     'flex',
        flexDirection: 'column',
        background:  'var(--cream)',
      }}>

        {/* Top bar */}
        <header style={{
          background:   '#fff',
          borderBottom: '1px solid var(--cream-dark)',
          padding:      '0 32px',
          height:       56,
          display:      'flex',
          alignItems:   'center',
          gap:          16,
          position:     'sticky',
          top:          0,
          zIndex:       10,
        }}>
          <button
            onClick={() => navigate('/')}
            style={{
              display:    'flex',
              alignItems: 'center',
              gap:        6,
              background: 'none',
              border:     'none',
              color:      'var(--ink-muted)',
              fontSize:   13,
              cursor:     'pointer',
              fontFamily: 'var(--font-body)',
              padding:    '4px 0',
            }}
          >
            <ArrowLeft size={15} />
            Collection
          </button>
          <span style={{ color: 'var(--cream-dark)', fontSize: 18 }}>·</span>
          <span style={{
            fontFamily: 'var(--font-display)',
            fontSize:   17,
            color:      'var(--ink)',
            fontStyle:  'italic',
          }}>
            {product.name}
          </span>

          {/* Round counter pill */}
          {roundCount > 0 && (
            <motion.span
              key={roundCount}
              initial={{ scale: 0.8 }}
              animate={{ scale: 1 }}
              style={{
                marginLeft:   'auto',
                fontSize:     11,
                color:        'var(--ink-muted)',
                background:   'var(--cream-dark)',
                padding:      '3px 10px',
                borderRadius: 20,
              }}
            >
              Round {roundCount} / {maxRounds}
            </motion.span>
          )}
        </header>

        {/* Main content */}
        <div className="negotiate-grid" style={{
          flex:    1,
          display: 'grid',
          gridTemplateColumns: '340px 1fr',
          maxWidth: 1200,
          margin:  '0 auto',
          width:   '100%',
          padding: '24px 32px 32px',
          gap:     24,
        }}>

          {/* ── Left sidebar ── */}
          <aside style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>

            {/* Product image */}
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              style={{
                borderRadius: 'var(--radius-lg)',
                overflow:     'hidden',
                aspectRatio:  '3/4',
                background:   'var(--cream-dark)',
                boxShadow:    'var(--shadow-card)',
              }}
            >
              <img
                src={product.image_url}
                alt={product.name}
                style={{ width: '100%', height: '100%', objectFit: 'cover' }}
              />
            </motion.div>

            {/* Product info */}
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.1 }}
              style={{
                background:   '#fff',
                borderRadius: 'var(--radius-lg)',
                padding:      '16px 20px',
                boxShadow:    'var(--shadow-card)',
              }}
            >
              <p style={{
                fontFamily:  'var(--font-display)',
                fontSize:    21,
                fontWeight:  400,
                color:       'var(--ink)',
                lineHeight:  1.2,
                marginBottom: 6,
              }}>
                {product.name}
              </p>
              <p style={{ fontSize: 12, color: 'var(--ink-muted)', lineHeight: 1.6 }}>
                {product.description}
              </p>

              {/* Price display */}
              <PriceDisplay priceInfo={priceInfo ?? {
                list_price:    product.list_price,
                current_offer: product.list_price,
                discount_pct:  0,
                currency:      product.currency ?? 'USD',
              }} state={state} />

              {/* Deal timeline */}
              <DealTimeline
                messages={messages}
                listPrice={product.list_price}
                currency={product.currency ?? 'USD'}
              />
            </motion.div>

            {/* Loyalty badge */}
            {loyaltyInfo && (
              <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.2 }}>
                <LoyaltyBadge loyalty={loyaltyInfo} />
              </motion.div>
            )}

            {/* Shopping as label */}
            <p style={{ fontSize: 11, color: 'var(--ink-ghost)', textAlign: 'center' }}>
              Shopping as <strong style={{ color: 'var(--ink-muted)' }}>{user.label}</strong>
              {user.tier !== 'guest' && ` · ${user.tier}`}
            </p>
          </aside>

          {/* ── Chat panel ── */}
          <motion.div
            initial={{ opacity: 0, x: 16 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.15 }}
            style={{ height: 'calc(100vh - 130px)', position: 'sticky', top: 72 }}
          >
            <ChatWindow
              messages={messages}
              onSend={sendMessage}
              isSending={isSending}
              isTerminal={isTerminal}
              priceInfo={priceInfo ?? { list_price: product.list_price }}
            />

            {/* Confirm deal button (shown when accepted, modal not open) */}
            {isAccepted && !showConfirm && !deal && (
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                style={{ marginTop: 12 }}
              >
                <button
                  onClick={() => setShowConfirm(true)}
                  style={{
                    width:        '100%',
                    padding:      '14px 0',
                    borderRadius: 'var(--radius-md)',
                    border:       'none',
                    background:   'var(--sage)',
                    color:        '#fff',
                    fontSize:     14,
                    fontWeight:   500,
                    fontFamily:   'var(--font-body)',
                    cursor:       'pointer',
                    letterSpacing: '0.04em',
                  }}
                >
                  Confirm Deal — ${priceInfo?.current_offer?.toFixed(2)}
                </button>
              </motion.div>
            )}

            {/* Rejected state */}
            {state === 'rejected' && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                style={{
                  marginTop:    12,
                  textAlign:    'center',
                  padding:      '16px',
                  background:   '#FEF2F2',
                  borderRadius: 'var(--radius-md)',
                  border:       '1px solid #FCA5A5',
                }}
              >
                <p style={{ fontSize: 13, color: '#991B1B', marginBottom: 10 }}>
                  Negotiation ended without a deal.
                </p>
                <button
                  onClick={() => { reset(); navigate('/') }}
                  style={{
                    fontSize:   12,
                    color:      '#991B1B',
                    background: 'none',
                    border:     'none',
                    cursor:     'pointer',
                    textDecoration: 'underline',
                    fontFamily: 'var(--font-body)',
                  }}
                >
                  Try a different product
                </button>
              </motion.div>
            )}
          </motion.div>
        </div>
      </div>

      {/* ── Confirm / Deal modal ── */}
      <ConfirmModal
        isOpen={showConfirm && !deal}
        priceInfo={priceInfo}
        product={product}
        deal={deal}
        isConfirming={isConfirming}
        onConfirm={confirmDeal}
        onContinue={() => {
          if (deal) { reset(); navigate('/') }
          else setShowConfirm(false)
        }}
      />
    </>
  )
}