/**
 * Demo customers from the backend's mock catalog (backend/adapters/mock/db.py).
 * One per loyalty tier, so you can see how loyalty changes the price floor.
 * Shared by the store page and the /demo Engine Inspector.
 */
export const DEMO_USERS = [
  { id: 'GUEST',   label: 'Guest',   tier: 'guest',   detail: 'New visitor' },
  { id: 'USR-001', label: 'Jordan',  tier: 'regular', detail: '3 purchases' },
  { id: 'USR-002', label: 'Priya',   tier: 'silver',  detail: '8 purchases · 3% boost' },
  { id: 'USR-003', label: 'Marcus',  tier: 'gold',    detail: '17 purchases · 7% boost' },
  { id: 'USR-004', label: 'Aisha',   tier: 'vip',     detail: '34 purchases · 11% boost' },
  { id: 'USR-005', label: 'Tom',     tier: 'gold',    detail: 'Lapsed · welcome back' },
]

export const TIER_COLORS = {
  guest:   '#B8B0A4',
  regular: '#7A7268',
  silver:  '#6B7A8D',
  gold:    '#C9A84C',
  vip:     '#B85C38',
}
