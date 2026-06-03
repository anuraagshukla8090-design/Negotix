/**
 * StorePage — editorial product grid + user selector for testing loyalty tiers.
 */
import { useState, useEffect } from 'react'
import { motion } from 'framer-motion'
import { useNavigate } from 'react-router-dom'
import ProductCard from '../components/ProductCard'
import { getProducts } from '../api/client'
import React from 'react'

const MOCK_USERS = [
  { id: 'GUEST',   label: 'Guest',   tier: 'guest',   detail: 'New visitor' },
  { id: 'USR-001', label: 'Jordan',  tier: 'regular', detail: '3 purchases' },
  { id: 'USR-002', label: 'Priya',   tier: 'silver',  detail: '8 purchases · 3% boost' },
  { id: 'USR-003', label: 'Marcus',  tier: 'gold',    detail: '17 purchases · 7% boost' },
  { id: 'USR-004', label: 'Aisha',   tier: 'vip',     detail: '34 purchases · 11% boost' },
  { id: 'USR-005', label: 'Tom',     tier: 'gold',    detail: 'Lapsed · welcome back' },
]

const TIER_COLORS = {
  guest:   '#B8B0A4',
  regular: '#7A7268',
  silver:  '#6B7A8D',
  gold:    '#C9A84C',
  vip:     '#B85C38',
}

const CATEGORIES = ['all', 'shoes', 'jackets', 'bags']

export default function StorePage() {
  const [products,    setProducts]    = useState([])
  const [loading,     setLoading]     = useState(true)
  const [error,       setError]       = useState(null)
  

  const [activeUser,  setActiveUser]  = useState(MOCK_USERS[0])
  const [activeCategory, setActiveCategory] = useState('all')
  const navigate = useNavigate()

  useEffect(() => {
    getProducts()
      .then(setProducts)
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  const filtered = activeCategory === 'all'
    ? products || []
    : (products ||[]).filter(p => p.category === activeCategory)

  const handleSelect = (product) => {
    navigate(`/negotiate/${product.product_id}`, {
      state: { product, user: activeUser }
    })
  }

  return (
    <div style={{ minHeight: '100vh', background: 'var(--cream)' }}>

      {/* Masthead */}
      <header style={{
        borderBottom: '1px solid var(--cream-dark)',
        padding:      '0 48px',
        display:      'flex',
        alignItems:   'center',
        justifyContent: 'space-between',
        height:       64,
        background:   '#fff',
        position:     'sticky',
        top:          0,
        zIndex:       10,
      }}>
        <h1 style={{
          fontFamily:   'var(--font-display)',
          fontSize:     26,
          fontWeight:   300,
          letterSpacing: '-0.02em',
          color:        'var(--ink)',
        }}>
          Maison
        </h1>
        <p style={{ fontSize: 12, color: 'var(--ink-ghost)', fontStyle: 'italic' }}>
          Make an offer on anything
        </p>
      </header>

      <div style={{ maxWidth: 1200, margin: '0 auto', padding: '0 32px' }}>

        {/* Hero text */}
        <div style={{ padding: '56px 0 40px', textAlign: 'center' }}>
          <motion.h2
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            style={{
              fontFamily:   'var(--font-display)',
              fontSize:     'clamp(44px, 7vw, 80px)',
              fontWeight:   300,
              lineHeight:   0.95,
              color:        'var(--ink)',
              letterSpacing: '-0.02em',
              marginBottom: 12,
            }}
          >
            The art of<br /><em>the deal</em>
          </motion.h2>
          <motion.p
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ delay: 0.2 }}
            style={{ fontSize: 15, color: 'var(--ink-muted)', maxWidth: 400, margin: '0 auto' }}
          >
            Every price is a starting point. Negotiate directly with our AI sales assistant.
          </motion.p>
        </div>

        {/* User selector (demo panel) */}
        <div style={{
          background:   '#fff',
          borderRadius: 'var(--radius-lg)',
          padding:      '16px 20px',
          marginBottom: 32,
          boxShadow:    'var(--shadow-card)',
        }}>
          <p style={{
            fontSize:      10,
            fontWeight:    500,
            letterSpacing: '0.1em',
            textTransform: 'uppercase',
            color:         'var(--ink-ghost)',
            marginBottom:  12,
          }}>
            Demo: shopping as…
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {MOCK_USERS.map(user => (
              <button
                key={user.id}
                onClick={() => setActiveUser(user)}
                style={{
                  padding:      '6px 14px',
                  borderRadius: 20,
                  border:       `1.5px solid ${activeUser.id === user.id ? TIER_COLORS[user.tier] : 'var(--cream-dark)'}`,
                  background:   activeUser.id === user.id ? `${TIER_COLORS[user.tier]}12` : 'transparent',
                  color:        activeUser.id === user.id ? TIER_COLORS[user.tier] : 'var(--ink-muted)',
                  fontSize:     12,
                  fontWeight:   activeUser.id === user.id ? 600 : 400,
                  fontFamily:   'var(--font-body)',
                  cursor:       'pointer',
                  transition:   'var(--transition)',
                  display:      'flex',
                  flexDirection: 'column',
                  alignItems:   'flex-start',
                  gap:          0,
                }}
              >
                <span>{user.label}</span>
                <span style={{ fontSize: 10, opacity: 0.7, fontWeight: 400 }}>{user.detail}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Category filter */}
        <div style={{ display: 'flex', gap: 6, marginBottom: 28 }}>
          {CATEGORIES.map(cat => (
            <button
              key={cat}
              onClick={() => setActiveCategory(cat)}
              style={{
                padding:      '7px 16px',
                borderRadius: 20,
                border:       `1px solid ${activeCategory === cat ? 'var(--ink)' : 'var(--cream-dark)'}`,
                background:   activeCategory === cat ? 'var(--ink)' : 'transparent',
                color:        activeCategory === cat ? '#fff' : 'var(--ink-muted)',
                fontSize:     12,
                fontWeight:   500,
                fontFamily:   'var(--font-body)',
                cursor:       'pointer',
                textTransform: 'capitalize',
                transition:   'var(--transition)',
                letterSpacing: '0.02em',
              }}
            >
              {cat}
            </button>
          ))}
        </div>

        {/* Product grid */}
        {loading && (
          <div style={{ textAlign: 'center', padding: '80px 0', color: 'var(--ink-ghost)' }}>
            <p style={{ fontFamily: 'var(--font-display)', fontSize: 22, fontStyle: 'italic' }}>
              Loading collection…
            </p>
          </div>
        )}

        {error && (
          <div style={{
            background:   '#FEF2F2',
            border:       '1px solid #FCA5A5',
            borderRadius: 'var(--radius-md)',
            padding:      '16px 20px',
            color:        '#991B1B',
            fontSize:     14,
            marginBottom: 24,
          }}>
            <strong>Could not load products.</strong> Make sure the backend is running at localhost:8000.
            <br />
            <code style={{ fontSize: 12, opacity: 0.8 }}>{error}</code>
          </div>
        )}

        {!loading && !error && (
          <motion.div
            layout
            style={{
              display:               'grid',
              gridTemplateColumns:   'repeat(auto-fill, minmax(260px, 1fr))',
              gap:                   24,
              paddingBottom:         60,
            }}
          >
            {filtered?.map((product, i) => (
              <motion.div
                key={product.product_id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: i * 0.07, duration: 0.35 }}
              >
                <ProductCard product={product} onSelect={handleSelect} />
              </motion.div>
            ))}
          </motion.div>
        )}
      </div>
    </div>
  )
}