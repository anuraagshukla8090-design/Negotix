/**
 * ChatWindow — scrollable message list + input bar.
 * Handles typing indicator, auto-scroll, and quick-offer chips.
 */
import { useEffect, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Send } from 'lucide-react'
import React from 'react'

const QUICK_OFFERS = (listPrice) => {
  if (!listPrice) return []
  return [
    { label: `-10%`, value: Math.round(listPrice * 0.90) },
    { label: `-15%`, value: Math.round(listPrice * 0.85) },
    { label: `-20%`, value: Math.round(listPrice * 0.80) },
  ]
}

export default function ChatWindow({ messages, onSend, isSending, isTerminal, priceInfo }) {
  const [input,     setInput]     = useState('')
  const bottomRef = useRef(null)
  const inputRef  = useRef(null)

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isSending])

  const handleSend = () => {
    const text = input.trim()
    if (!text || isSending || isTerminal) return
    onSend(text)
    setInput('')
    inputRef.current?.focus()
  }

  const handleKey = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend() }
  }

  const quickOffers = QUICK_OFFERS(priceInfo?.list_price)
  const showQuickOffers = messages.length === 1 && !isTerminal

  return (
    <div style={{
      display:       'flex',
      flexDirection: 'column',
      height:        '100%',
      background:    '#fff',
      borderRadius:  'var(--radius-lg)',
      overflow:      'hidden',
      boxShadow:     'var(--shadow-card)',
    }}>

      {/* Header */}
      <div style={{
        padding:      '16px 20px',
        borderBottom: '1px solid var(--cream-dark)',
        display:      'flex',
        alignItems:   'center',
        gap:          10,
      }}>
        <div style={{
          width:        32,
          height:       32,
          borderRadius: '50%',
          background:   'var(--ink)',
          display:      'flex',
          alignItems:   'center',
          justifyContent: 'center',
          fontSize:     13,
          color:        '#fff',
          fontFamily:   'var(--font-display)',
          fontStyle:    'italic',
        }}>A</div>
        <div>
          <p style={{ fontSize: 14, fontWeight: 500, color: 'var(--ink)' }}>Alex</p>
          <p style={{ fontSize: 11, color: 'var(--ink-ghost)' }}>Maison Sales Associate</p>
        </div>
        <div style={{
          marginLeft: 'auto',
          width:      8, height: 8,
          borderRadius: '50%',
          background: 'var(--sage)',
          boxShadow: '0 0 0 2px #fff, 0 0 0 3px var(--sage)',
        }} />
      </div>

      {/* Messages */}
      <div style={{
        flex:       1,
        overflowY:  'auto',
        padding:    '20px 20px 8px',
        display:    'flex',
        flexDirection: 'column',
        gap:        12,
      }}>
        <AnimatePresence initial={false}>
          {messages.map((msg, i) => (
            <MessageBubble key={i} message={msg} />
          ))}
        </AnimatePresence>

        {/* Typing indicator */}
        {isSending && (
          <motion.div
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            style={{ display: 'flex', gap: 4, alignItems: 'center', padding: '8px 0' }}
          >
            {[0, 1, 2].map(i => (
              <motion.span
                key={i}
                animate={{ y: [0, -5, 0] }}
                transition={{ repeat: Infinity, duration: 0.8, delay: i * 0.15 }}
                style={{
                  width: 6, height: 6, borderRadius: '50%',
                  background: 'var(--ink-ghost)', display: 'block',
                }}
              />
            ))}
          </motion.div>
        )}

        {/* Quick offer chips */}
        {showQuickOffers && (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.5 }}
            style={{ display: 'flex', flexWrap: 'wrap', gap: 6, paddingTop: 4 }}
          >
            <span style={{ fontSize: 11, color: 'var(--ink-ghost)', width: '100%' }}>
              Quick offers:
            </span>
            {quickOffers.map(({ label, value }) => (
              <button
                key={label}
                onClick={() => onSend(`How about $${value}?`)}
                style={{
                  padding:      '5px 12px',
                  borderRadius: 20,
                  border:       '1px solid var(--cream-dark)',
                  background:   'var(--cream)',
                  fontSize:     12,
                  color:        'var(--ink-soft)',
                  cursor:       'pointer',
                  fontFamily:   'var(--font-body)',
                  transition:   'var(--transition)',
                }}
                onMouseEnter={e => e.target.style.borderColor = 'var(--gold)'}
                onMouseLeave={e => e.target.style.borderColor = 'var(--cream-dark)'}
              >
                {label} — ${value}
              </button>
            ))}
          </motion.div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input bar */}
      <div style={{
        padding:      '12px 16px',
        borderTop:    '1px solid var(--cream-dark)',
        display:      'flex',
        gap:          8,
        alignItems:   'flex-end',
        background:   '#fff',
      }}>
        <textarea
          ref={inputRef}
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={handleKey}
          disabled={isTerminal || isSending}
          placeholder={isTerminal ? 'Negotiation complete' : 'Make an offer, ask a question…'}
          rows={1}
          style={{
            flex:         1,
            resize:       'none',
            border:       '1px solid var(--cream-dark)',
            borderRadius: 'var(--radius-md)',
            padding:      '10px 14px',
            fontSize:     14,
            fontFamily:   'var(--font-body)',
            color:        'var(--ink)',
            background:   isTerminal ? 'var(--cream)' : '#fff',
            outline:      'none',
            lineHeight:   1.4,
            transition:   'border-color var(--transition)',
          }}
          onFocus={e => e.target.style.borderColor = 'var(--ink-muted)'}
          onBlur={e => e.target.style.borderColor = 'var(--cream-dark)'}
        />
        <button
          onClick={handleSend}
          disabled={!input.trim() || isSending || isTerminal}
          style={{
            width:        40,
            height:       40,
            borderRadius: 'var(--radius-md)',
            border:       'none',
            background:   (!input.trim() || isSending || isTerminal) ? 'var(--cream-dark)' : 'var(--ink)',
            color:        (!input.trim() || isSending || isTerminal) ? 'var(--ink-ghost)' : '#fff',
            cursor:       (!input.trim() || isSending || isTerminal) ? 'not-allowed' : 'pointer',
            display:      'flex',
            alignItems:   'center',
            justifyContent: 'center',
            flexShrink:   0,
            transition:   'var(--transition)',
          }}
        >
          <Send size={16} />
        </button>
      </div>
    </div>
  )
}

// ── Individual message bubble ─────────────────────────────────────────────────

function MessageBubble({ message }) {
  const isUser   = message.role === 'user'
  const isSystem = message.role === 'system'

  if (isSystem) {
    return (
      <div style={{ textAlign: 'center', fontSize: 12, color: 'var(--rust)', padding: '4px 0' }}>
        {message.content}
      </div>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 8, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.25, ease: 'easeOut' }}
      style={{
        display:       'flex',
        justifyContent: isUser ? 'flex-end' : 'flex-start',
      }}
    >
      <div style={{
        maxWidth:     '78%',
        background:   isUser ? 'var(--ink)' : 'var(--cream)',
        color:        isUser ? '#fff' : 'var(--ink)',
        borderRadius: isUser
          ? 'var(--radius-lg) var(--radius-lg) var(--radius-sm) var(--radius-lg)'
          : 'var(--radius-lg) var(--radius-lg) var(--radius-lg) var(--radius-sm)',
        padding:      '11px 16px',
        fontSize:     14,
        lineHeight:   1.55,
      }}>
        <p>{message.content}</p>
        {/* Show price badge on accepted messages */}
        {message.state === 'accepted' && message.price && (
          <div style={{
            marginTop:    8,
            paddingTop:   8,
            borderTop:    '1px solid rgba(255,255,255,0.2)',
            display:      'flex',
            alignItems:   'center',
            gap:          6,
            fontSize:     12,
            fontWeight:   500,
          }}>
            <span style={{ opacity: 0.7 }}>Deal at</span>
            <span style={{
              background:    'rgba(255,255,255,0.2)',
              padding:       '2px 8px',
              borderRadius:  4,
            }}>
              ${message.price.toFixed(2)}
            </span>
          </div>
        )}
      </div>
    </motion.div>
  )
}