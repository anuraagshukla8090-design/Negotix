/**
 * API client for the Negotiation Engine backend.
 * All calls go through axios with a shared base URL.
 * Default base URL is relative ('/api/v1'): in dev the Vite proxy forwards it to
 * http://localhost:8000 (see vite.config.js); in production serve the app and API
 * from the same origin, or set VITE_API_URL.
 */
import axios from 'axios'

const http = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '/api/v1',
  headers: {
    'Content-Type': 'application/json',
    // API key is injected from the environment so it's never hardcoded.
    // In development the backend accepts 'sk_dev_demo' by default.
    'X-API-Key': import.meta.env.VITE_API_KEY ?? 'sk_dev_demo',
  },
  timeout: 30_000,
})

// ── Chat ──────────────────────────────────────────────────────────────────────

/**
 * Send a message in a negotiation session.
 * If sessionId is null, backend creates a new session.
 *
 * @returns {Promise<ChatResponse>}
 *   { session_id, reply, state, price_info, loyalty_info, is_terminal, round_count }
 */
export async function sendMessage({ sessionId, userId, productId, platform = 'mock', message }) {
  const { data } = await http.post('/chat', {
    session_id:  sessionId ?? undefined,
    user_id:     userId,
    product_id:  productId,
    platform,
    message,
  })
  return data
}

// ── Deal confirmation ─────────────────────────────────────────────────────────

/**
 * Confirm a negotiated deal.
 * Session must be in ACCEPTED state.
 *
 * @returns {Promise<DealConfirmation>}
 *   { deal_price, discount_pct, confirmation_code, message, ... }
 */
export async function confirmDeal({ sessionId, userId }) {
  const { data } = await http.post('/confirm-deal', {
    session_id: sessionId,
    user_id:    userId,
  })
  return data
}

// ── Products ──────────────────────────────────────────────────────────────────

/**
 * Fetch all products from the mock catalog.
 * @returns {Promise<{ products: Product[] }>}
 */
export async function getProducts(platform = 'mock') {
  const { data } = await http.get('/products', { params: { platform } })
  return data.products
}

// ── Session ───────────────────────────────────────────────────────────────────

/**
 * Fetch current session state (for debug/polling).
 */
export async function getSession(sessionId) {
  const { data } = await http.get(`/session/${sessionId}`)
  return data
}

// ── Merchant control panel ────────────────────────────────────────────────────

/**
 * List merchant's products with negotiation config.
 * @param {string} platform - e.g. 'mock' or 'shopify:store.myshopify.com'
 */
export async function getMerchantProducts(platform = 'mock') {
  const { data } = await http.get('/merchant/products', { params: { platform } })
  return data
}

/**
 * Update per-product negotiation config.
 * @param {string} productId
 * @param {{ max_discount_pct: number, negotiation_enabled: boolean, max_rounds: number }} config
 */
export async function updateProductConfig(productId, config) {
  const { data } = await http.put(`/merchant/products/${productId}/config`, config)
  return data
}

/**
 * Get merchant settings (agent name, tone, welcome message).
 */
export async function getMerchantSettings() {
  const { data } = await http.get('/merchant/settings')
  return data
}

/**
 * Update merchant settings.
 * @param {{ agent_name: string, agent_tone: string, welcome_message: string }} settings
 */
export async function updateMerchantSettings(settings) {
  const { data } = await http.put('/merchant/settings', settings)
  return data
}

/**
 * Get recent negotiation activity events.
 * @param {number} limit - max events to return (default 50)
 */
export async function getRecentActivity(limit = 50) {
  const { data } = await http.get('/merchant/analytics/recent', { params: { limit } })
  return data
}

/**
 * Get analytics summary (acceptance rate, avg discount, avg rounds).
 */
export async function getAnalyticsSummary() {
  const { data } = await http.get('/merchant/analytics/summary')
  return data
}
// ── System ────────────────────────────────────────────────────────────────────

/**
 * Backend health: which store (redis | memory) and LLM mode (llm | template) are active.
 */
export async function getHealth() {
  const { data } = await http.get('/health')
  return data
}
