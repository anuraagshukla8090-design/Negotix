/**
 * useNegotiation — central hook for managing a negotiation session.
 *
 * Owns:
 *  - Message history (displayed in ChatWindow)
 *  - Session state (id, negotiation state, price info, loyalty info)
 *  - Loading / error states
 *  - sendMessage() and confirmDeal() actions
 */
import { useState, useCallback, useRef } from 'react'
import { sendMessage as apiSend, confirmDeal as apiConfirm } from '../api/client'

const NEGOTIATION_STATES = {
  GREETING:  'greeting',
  OFFER:     'offer',
  COUNTER:   'counter',
  ACCEPTED:  'accepted',
  REJECTED:  'rejected',
  EXPIRED:   'expired',
}

export function useNegotiation({ userId, product, platform = 'mock' }) {
  const [messages,    setMessages]    = useState([])
  const [sessionId,   setSessionId]   = useState(null)
  const [state,       setState]       = useState(NEGOTIATION_STATES.GREETING)
  const [priceInfo,   setPriceInfo]   = useState(null)
  const [loyaltyInfo, setLoyaltyInfo] = useState(null)
  const [roundCount,  setRoundCount]  = useState(0)
  const [isTerminal,  setIsTerminal]  = useState(false)
  const [isSending,   setIsSending]   = useState(false)
  const [isConfirming,setIsConfirming]= useState(false)
  const [error,       setError]       = useState(null)
  const [deal,        setDeal]        = useState(null)   // set after confirm-deal
  const sessionRef = useRef(null)     // keep latest sessionId for async closures

  const appendMessage = useCallback((role, content, meta = {}) => {
    setMessages(prev => [...prev, { role, content, timestamp: Date.now(), ...meta }])
  }, [])

  // ── sendMessage ────────────────────────────────────────────────────────────

  const sendMessage = useCallback(async (text) => {
    if (!text.trim() || isSending || isTerminal) return

    setError(null)
    setIsSending(true)
    appendMessage('user', text)

    try {
      const response = await apiSend({
        sessionId:  sessionRef.current,
        userId,
        productId:  product.product_id,
        platform,
        message:    text,
      })

      // Store session on first reply
      if (!sessionRef.current) {
        sessionRef.current = response.session_id
        setSessionId(response.session_id)
      }

      setState(response.state)
      setPriceInfo(response.price_info)
      setLoyaltyInfo(response.loyalty_info)
      setRoundCount(response.round_count)
      setIsTerminal(response.is_terminal)

      appendMessage('assistant', response.reply, {
        price:       response.price_info.current_offer,
        discountPct: response.price_info.discount_pct,
        state:       response.state,
      })
    } catch (err) {
      const msg = err.response?.data?.detail ?? 'Something went wrong. Please try again.'
      setError(msg)
      appendMessage('system', msg)
    } finally {
      setIsSending(false)
    }
  }, [isSending, isTerminal, userId, product, platform, appendMessage])

  // ── confirmDeal ────────────────────────────────────────────────────────────

  const confirmDeal = useCallback(async () => {
    if (!sessionRef.current || isConfirming) return

    setError(null)
    setIsConfirming(true)

    try {
      const result = await apiConfirm({ sessionId: sessionRef.current, userId })
      setDeal(result)
      setIsTerminal(true)
    } catch (err) {
      const msg = err.response?.data?.detail ?? 'Could not confirm deal. Please try again.'
      setError(msg)
    } finally {
      setIsConfirming(false)
    }
  }, [isConfirming, userId])

  // ── Reset ──────────────────────────────────────────────────────────────────

  const reset = useCallback(() => {
    setMessages([])
    setSessionId(null)
    setState(NEGOTIATION_STATES.GREETING)
    setPriceInfo(null)
    setLoyaltyInfo(null)
    setRoundCount(0)
    setIsTerminal(false)
    setIsSending(false)
    setIsConfirming(false)
    setError(null)
    setDeal(null)
    sessionRef.current = null
  }, [])

  return {
    // State
    messages,
    sessionId,
    state,
    priceInfo,
    loyaltyInfo,
    roundCount,
    isTerminal,
    isSending,
    isConfirming,
    error,
    deal,
    // Actions
    sendMessage,
    confirmDeal,
    reset,
    // Helpers
    isAccepted:  state === NEGOTIATION_STATES.ACCEPTED,
    isRejected:  state === NEGOTIATION_STATES.REJECTED,
    isGreeting:  state === NEGOTIATION_STATES.GREETING,
    hasStarted:  messages.length > 0,
    STATES:      NEGOTIATION_STATES,
  }
}