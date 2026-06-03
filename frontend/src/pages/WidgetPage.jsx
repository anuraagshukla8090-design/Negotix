/**
 * WidgetPage — compact single-column chat UI designed for the iframe embed.
 *
 * Reads all config from URL search params (set by widget-loader.js):
 *   ?product_id=123&user_id=guest&merchant_key=sk_live_...&platform=shopify&api_url=...
 *
 * On deal accepted + confirmed:
 *   - Posts NEG_DEAL_ACCEPTED to parent window (widget-loader.js handles checkout redirect)
 *
 * On close button click:
 *   - Posts NEG_CLOSE to parent window
 *
 * Designed to run at 480×680px inside an overlay iframe.
 * No sidebar, no navigation — pure negotiation chat.
 */
import React, { useState, useEffect, useMemo } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Send, X, CheckCircle, XCircle, Tag, ChevronDown } from 'lucide-react'
import { useNegotiation } from '../hooks/useNegotiation'
import { confirmDeal as apiConfirm } from '../api/client'

// ── URL param parsing ──────────────────────────────────────────────────────────

function useWidgetConfig() {
  return useMemo(() => {
    const p = new URLSearchParams(window.location.search)
    return {
      productId:   p.get('product_id') || '',
      userId:      p.get('user_id')    || 'guest',
      platform:    p.get('platform')   || 'shopify',
      apiUrl:      p.get('api_url')    || 'http://localhost:8000',
      shop:        p.get('shop')       || '',
    }
  }, [])
}

// Minimal product stub so useNegotiation has something to pass to the API
function buildProduct(productId) {
  return {
    product_id: productId,
    name:       'Product',
    list_price: 0,
    currency:   'USD',
    pricing:    { max_rounds: 4, list_price: 0 },
  }
}

// ── Main component ─────────────────────────────────────────────────────────────

export default function WidgetPage() {
  const config  = useWidgetConfig()
  const product = useMemo(() => buildProduct(config.productId), [config.productId])

  const [input,       setInput]       = useState('')
  const [showConfirm, setShowConfirm] = useState(false)
  const [confirming,  setConfirming]  = useState(false)
  const [deal,        setDeal]        = useState(null)
  const [confirmErr,  setConfirmErr]  = useState(null)

  const {
    messages, state, priceInfo, roundCount,
    isTerminal, isSending, error,
    sendMessage, isAccepted,
    sessionId,
    STATES,
  } = useNegotiation({
    userId:   config.userId,
    product,
    platform: config.platform,
  })

  // Auto-show confirm panel when deal is accepted
  useEffect(() => {
    if (isAccepted && !deal) setShowConfirm(true)
  }, [isAccepted, deal])

  // ── Confirm deal ────────────────────────────────────────────────────────────

  async function handleConfirm(sessionId) {
    setConfirming(true)
    setConfirmErr(null)
    try {
      const result = await apiConfirm({ sessionId, userId: config.userId })
      setDeal(result)
      setShowConfirm(false)
      // Tell the parent window: deal done, apply discount
      window.parent.postMessage({
        type:         'NEG_DEAL_ACCEPTED',
        discountCode: result.confirmation_code,
        productId:    config.productId,
        finalPrice:   result.deal_price,
        sessionId:    result.session_id,
      }, '*')
    } catch (e) {
      setConfirmErr(e.response?.data?.detail ?? 'Failed to confirm. Please try again.')
    } finally {
      setConfirming(false)
    }
  }

  function handleClose() {
    window.parent.postMessage({ type: 'NEG_CLOSE' }, '*')
  }

  // ── Send handler ────────────────────────────────────────────────────────────

  function handleSend() {
    const text = input.trim()
    if (!text || isSending || isTerminal) return
    sendMessage(text)
    setInput('')
  }

  function handleKey(e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend() }
  }

  // ── Quick offer chips ───────────────────────────────────────────────────────

  const listPrice   = priceInfo?.list_price || 0
  const quickOffers = listPrice > 0 ? [
    { label: '-10%', value: Math.round(listPrice * 0.90) },
    { label: '-15%', value: Math.round(listPrice * 0.85) },
    { label: '-20%', value: Math.round(listPrice * 0.80) },
  ] : []

  // ── UI ─────────────────────────────────────────────────────────────────────

  const isRejected = state === STATES.REJECTED

  return (
    <div style={{
      display:        'flex',
      flexDirection:  'column',
      height:         '100vh',
      background:     '#fff',
      fontFamily:     'var(--font-body, "DM Sans", system-ui, sans-serif)',
      color:          'var(--ink, #1A1714)',
      overflow:       'hidden',
    }}>

      {/* ── Header ─────────────────────────────────────────────────────────── */}
      <div style={{
        padding:      '14px 18px',
        borderBottom: '1px solid #EDE8E0',
        display:      'flex',
        alignItems:   'center',
        gap:          10,
        background:   '#fff',
        flexShrink:   0,
      }}>
        {/* Avatar */}
        <div style={{
          width: 34, height: 34,
          borderRadius: '50%',
          background:   '#1A1714',
          display:      'flex', alignItems: 'center', justifyContent: 'center',
          fontSize:     14, color: '#fff',
          fontFamily:   'Georgia, serif',
          fontStyle:    'italic',
          flexShrink:   0,
        }}>A</div>

        <div style={{ flex: 1, minWidth: 0 }}>
          <p style={{ fontSize: 14, fontWeight: 600, lineHeight: 1.2, margin: 0 }}>Alex</p>
          <p style={{ fontSize: 11, color: '#7A7268', margin: 0 }}>Sales Associate · Make an offer</p>
        </div>

        {/* Price badge */}
        {priceInfo && (
          <div style={{
            display:      'flex',
            flexDirection: 'column',
            alignItems:   'flex-end',
            marginRight:   8,
          }}>
            <span style={{ fontSize: 11, color: '#7A7268' }}>List price</span>
            <span style={{ fontSize: 16, fontWeight: 700, color: '#1A1714' }}>
              ${priceInfo.list_price?.toFixed(2)}
            </span>
          </div>
        )}

        {/* Close button */}
        <button
          id="neg-widget-close"
          onClick={handleClose}
          style={{
            background: 'none', border: 'none',
            cursor: 'pointer', padding: 4,
            color: '#B8B0A4', display: 'flex', alignItems: 'center',
            borderRadius: 6,
            transition: 'color 0.15s, background 0.15s',
          }}
          onMouseEnter={e => { e.currentTarget.style.color = '#1A1714'; e.currentTarget.style.background = '#F7F4EF' }}
          onMouseLeave={e => { e.currentTarget.style.color = '#B8B0A4'; e.currentTarget.style.background = 'none' }}
          aria-label="Close widget"
        >
          <X size={18} />
        </button>
      </div>

      {/* ── Messages ──────────────────────────────────────────────────────── */}
      <div style={{
        flex:          1,
        overflowY:     'auto',
        padding:       '16px 16px 8px',
        display:       'flex',
        flexDirection: 'column',
        gap:           10,
      }}>
        <AnimatePresence initial={false}>
          {messages.map((msg, i) => (
            <WidgetBubble key={i} message={msg} />
          ))}
        </AnimatePresence>

        {/* Typing indicator */}
        {isSending && (
          <motion.div
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            style={{ display: 'flex', gap: 4, padding: '6px 0' }}
          >
            {[0, 1, 2].map(i => (
              <motion.span
                key={i}
                animate={{ y: [0, -5, 0] }}
                transition={{ repeat: Infinity, duration: 0.8, delay: i * 0.15 }}
                style={{
                  width: 6, height: 6, borderRadius: '50%',
                  background: '#B8B0A4', display: 'block',
                }}
              />
            ))}
          </motion.div>
        )}

        {/* Quick offer chips — show after first AI message */}
        {messages.length === 1 && !isTerminal && quickOffers.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.4 }}
            style={{ display: 'flex', flexWrap: 'wrap', gap: 6, paddingTop: 2 }}
          >
            <span style={{ fontSize: 11, color: '#B8B0A4', width: '100%' }}>Quick offers:</span>
            {quickOffers.map(({ label, value }) => (
              <button
                key={label}
                onClick={() => sendMessage(`How about $${value}?`)}
                style={{
                  padding: '5px 12px', borderRadius: 20,
                  border: '1px solid #EDE8E0', background: '#F7F4EF',
                  fontSize: 12, color: '#3D3830',
                  cursor: 'pointer', fontFamily: 'inherit',
                  transition: 'border-color 0.15s',
                }}
                onMouseEnter={e => e.currentTarget.style.borderColor = '#C9A84C'}
                onMouseLeave={e => e.currentTarget.style.borderColor = '#EDE8E0'}
              >
                {label} — ${value}
              </button>
            ))}
          </motion.div>
        )}

        {/* Deal accepted — confirm panel */}
        {isAccepted && showConfirm && !deal && (
          <ConfirmPanel
            priceInfo={priceInfo}
            onConfirm={() => handleConfirm(sessionId)}
            confirming={confirming}
            error={confirmErr}
          />
        )}

        {/* Deal complete */}
        {deal && (
          <DealSuccess deal={deal} />
        )}

        {/* Rejected state */}
        {isRejected && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            style={{
              background: '#FEF2F2', border: '1px solid #FCA5A5',
              borderRadius: 12, padding: '14px 16px', textAlign: 'center',
            }}
          >
            <XCircle size={20} color="#EF4444" style={{ margin: '0 auto 6px' }} />
            <p style={{ fontSize: 13, color: '#991B1B', margin: 0 }}>
              Negotiation ended — no deal reached.
            </p>
          </motion.div>
        )}

        <div id="neg-messages-bottom" />
      </div>

      {/* ── Input bar ──────────────────────────────────────────────────────── */}
      {!deal && (
        <div style={{
          padding:    '10px 14px',
          borderTop:  '1px solid #EDE8E0',
          display:    'flex',
          gap:        8,
          alignItems: 'flex-end',
          background: '#fff',
          flexShrink: 0,
        }}>
          <textarea
            id="neg-widget-input"
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKey}
            disabled={isTerminal || isSending}
            placeholder={isTerminal ? 'Negotiation complete' : 'Make an offer…'}
            rows={1}
            style={{
              flex:         1,
              resize:       'none',
              border:       '1px solid #EDE8E0',
              borderRadius: 10,
              padding:      '9px 13px',
              fontSize:     14,
              fontFamily:   'inherit',
              color:        '#1A1714',
              background:   isTerminal ? '#F7F4EF' : '#fff',
              outline:      'none',
              lineHeight:   1.4,
              transition:   'border-color 0.2s',
            }}
            onFocus={e => e.target.style.borderColor = '#7A7268'}
            onBlur={e => e.target.style.borderColor = '#EDE8E0'}
          />
          <button
            id="neg-widget-send"
            onClick={handleSend}
            disabled={!input.trim() || isSending || isTerminal}
            style={{
              width: 38, height: 38, flexShrink: 0,
              borderRadius: 10, border: 'none',
              background: (!input.trim() || isSending || isTerminal) ? '#EDE8E0' : '#1A1714',
              color:      (!input.trim() || isSending || isTerminal) ? '#B8B0A4' : '#fff',
              cursor:     (!input.trim() || isSending || isTerminal) ? 'not-allowed' : 'pointer',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              transition: 'background 0.2s, color 0.2s',
            }}
            aria-label="Send message"
          >
            <Send size={15} />
          </button>
        </div>
      )}

      {/* Round counter footer */}
      {roundCount > 0 && !isTerminal && (
        <div style={{
          textAlign: 'center', padding: '4px 0 8px',
          fontSize: 10, color: '#B8B0A4',
          flexShrink: 0,
        }}>
          Round {roundCount} of {priceInfo ? 4 : '?'}
        </div>
      )}
    </div>
  )
}

// ── Sub-components ─────────────────────────────────────────────────────────────

function WidgetBubble({ message }) {
  const isUser   = message.role === 'user'
  const isSystem = message.role === 'system'

  if (isSystem) {
    return (
      <div style={{ textAlign: 'center', fontSize: 12, color: '#B85C38', padding: '2px 0' }}>
        {message.content}
      </div>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 6, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.2 }}
      style={{ display: 'flex', justifyContent: isUser ? 'flex-end' : 'flex-start' }}
    >
      <div style={{
        maxWidth:     '80%',
        background:   isUser ? '#1A1714' : '#F7F4EF',
        color:        isUser ? '#fff' : '#1A1714',
        borderRadius: isUser
          ? '16px 16px 4px 16px'
          : '16px 16px 16px 4px',
        padding:  '10px 14px',
        fontSize: 14,
        lineHeight: 1.5,
      }}>
        <p style={{ margin: 0 }}>{message.content}</p>
        {message.state === 'accepted' && message.price && (
          <div style={{
            marginTop: 8, paddingTop: 8,
            borderTop: '1px solid rgba(255,255,255,0.2)',
            display: 'flex', alignItems: 'center', gap: 6,
            fontSize: 12, fontWeight: 600,
          }}>
            <Tag size={11} />
            <span>Deal: ${message.price.toFixed(2)}</span>
          </div>
        )}
      </div>
    </motion.div>
  )
}

function ConfirmPanel({ priceInfo, onConfirm, confirming, error }) {
  const discount = priceInfo?.discount_pct ?? 0
  const price    = priceInfo?.current_offer

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      style={{
        background:   '#F0FDF4',
        border:       '1px solid #86EFAC',
        borderRadius: 14,
        padding:      '16px',
        marginTop:    4,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
        <CheckCircle size={18} color="#16A34A" />
        <p style={{ fontSize: 14, fontWeight: 600, color: '#15803D', margin: 0 }}>
          Deal agreed! Lock it in?
        </p>
      </div>

      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        background: '#fff', borderRadius: 10, padding: '10px 14px', marginBottom: 12,
      }}>
        <span style={{ fontSize: 13, color: '#3D3830' }}>Your price</span>
        <div style={{ textAlign: 'right' }}>
          <span style={{ fontSize: 20, fontWeight: 700, color: '#15803D' }}>
            ${price?.toFixed(2)}
          </span>
          {discount > 0 && (
            <span style={{
              marginLeft: 8, fontSize: 11, background: '#DCFCE7',
              color: '#15803D', padding: '2px 7px', borderRadius: 20,
            }}>
              -{discount.toFixed(0)}% off
            </span>
          )}
        </div>
      </div>

      {error && (
        <p style={{ fontSize: 12, color: '#DC2626', marginBottom: 10, margin: '0 0 10px' }}>
          {error}
        </p>
      )}

      <button
        id="neg-confirm-deal-btn"
        onClick={onConfirm}
        disabled={confirming}
        style={{
          width: '100%', padding: '11px 0',
          borderRadius: 10, border: 'none',
          background: confirming ? '#86EFAC' : '#16A34A',
          color: '#fff', fontSize: 14, fontWeight: 600,
          cursor: confirming ? 'wait' : 'pointer',
          fontFamily: 'inherit',
          transition: 'background 0.2s',
        }}
      >
        {confirming ? 'Confirming…' : 'Confirm Deal & Get Code'}
      </button>

      <p style={{ fontSize: 11, color: '#7A7268', textAlign: 'center', marginTop: 8, marginBottom: 0 }}>
        You'll receive a one-time discount code to use at checkout
      </p>
    </motion.div>
  )
}

function DealSuccess({ deal }) {
  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.95 }}
      animate={{ opacity: 1, scale: 1 }}
      style={{
        background:   '#F0FDF4',
        border:       '2px solid #86EFAC',
        borderRadius: 16,
        padding:      '20px 18px',
        textAlign:    'center',
      }}
    >
      <div style={{
        width: 48, height: 48, borderRadius: '50%',
        background: '#16A34A',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        margin: '0 auto 12px',
      }}>
        <CheckCircle size={26} color="#fff" strokeWidth={2.5} />
      </div>

      <p style={{ fontSize: 16, fontWeight: 700, color: '#15803D', margin: '0 0 4px' }}>
        Deal confirmed! 🎉
      </p>
      <p style={{ fontSize: 13, color: '#3D3830', margin: '0 0 16px' }}>
        You saved {deal.discount_pct?.toFixed(1)}% off list price
      </p>

      <div style={{
        background: '#fff', borderRadius: 12, padding: '14px',
        border: '1px dashed #86EFAC', marginBottom: 14,
      }}>
        <p style={{ fontSize: 11, color: '#7A7268', margin: '0 0 4px' }}>Your discount code</p>
        <p style={{
          fontSize: 22, fontWeight: 800, letterSpacing: '0.1em',
          color: '#15803D', margin: 0,
          fontFamily: 'monospace',
        }}>
          {deal.confirmation_code}
        </p>
        <p style={{ fontSize: 11, color: '#7A7268', margin: '6px 0 0' }}>
          Use this at checkout · Valid for 2 hours
        </p>
      </div>

      <p style={{ fontSize: 12, color: '#7A7268', margin: 0 }}>
        Taking you to checkout…
      </p>
    </motion.div>
  )
}
