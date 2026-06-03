/**
 * ProductCard — editorial fashion card with hover reveal and category tag.
 * Used in the store grid on StorePage.
 */
import { useState } from 'react'
import { motion } from 'framer-motion'
import { Tag } from 'lucide-react'
import React from 'react'

const CATEGORY_COLORS = {
  shoes:   { bg: '#F0EDE6', text: '#6B5C3E' },
  jackets: { bg: '#E6EAF0', text: '#3E4E6B' },
  bags:    { bg: '#E6F0E8', text: '#3E6B4A' },
}

export default function ProductCard({ product, onSelect }) {
  const [hovered, setHovered] = useState(false)
  const cat     = CATEGORY_COLORS[product.category] ?? { bg: '#F0EDE6', text: '#6B5C3E' }
  const savings = product.max_discount_pct
    ? `Up to ${product.max_discount_pct ?? 20}% off`
    : null

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      whileHover={{ y: -4 }}
      transition={{ duration: 0.3, ease: 'easeOut' }}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onClick={() => onSelect(product)}
      style={{
        cursor:       'pointer',
        background:   '#fff',
        borderRadius: 'var(--radius-lg)',
        overflow:     'hidden',
        boxShadow:    hovered ? 'var(--shadow-lift)' : 'var(--shadow-card)',
        transition:   'box-shadow var(--transition)',
      }}
    >
      {/* Image */}
      <div style={{ position: 'relative', paddingBottom: '120%', overflow: 'hidden', background: 'var(--cream)' }}>
        <img
          src={product.image_url || `https://placehold.co/400x480?text=${encodeURIComponent(product.name)}`}
          alt={product.name}
          style={{
            position:   'absolute',
            inset:      0,
            width:      '100%',
            height:     '100%',
            objectFit:  'cover',
            transition: 'transform 0.5s ease',
            transform:  hovered ? 'scale(1.04)' : 'scale(1)',
          }}
        />

        {/* Category tag */}
        <div style={{
          position:     'absolute',
          top:          12,
          left:         12,
          background:   cat.bg,
          color:        cat.text,
          fontSize:     10,
          fontWeight:   600,
          letterSpacing: '0.08em',
          textTransform: 'uppercase',
          padding:      '4px 10px',
          borderRadius: 20,
          display:      'flex',
          alignItems:   'center',
          gap:          4,
        }}>
          <Tag size={9} />
          {product.category}
        </div>

        {/* Negotiate hover overlay */}
        <motion.div
          animate={{ opacity: hovered ? 1 : 0 }}
          transition={{ duration: 0.2 }}
          style={{
            position:       'absolute',
            bottom:         0, left: 0, right: 0,
            background:     'linear-gradient(transparent, rgba(26,23,20,0.82))',
            padding:        '32px 16px 16px',
            display:        'flex',
            alignItems:     'flex-end',
            justifyContent: 'center',
          }}
        >
          <span style={{
            color:        '#fff',
            fontSize:     13,
            fontWeight:   500,
            letterSpacing: '0.06em',
          }}>
            Make an offer →
          </span>
        </motion.div>
      </div>

      {/* Info */}
      <div style={{ padding: '14px 16px 16px' }}>
        <p style={{
          fontFamily:  'var(--font-display)',
          fontSize:    18,
          fontWeight:  400,
          color:       'var(--ink)',
          lineHeight:  1.2,
          marginBottom: 4,
        }}>
          {product.name}
        </p>
        <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between' }}>
          <span style={{
            fontFamily: 'var(--font-display)',
            fontSize:   20,
            fontWeight: 300,
            color:      'var(--ink-soft)',
          }}>
            ${product.list_price.toFixed(2)}
          </span>
          {savings && (
            <span style={{ fontSize: 11, color: 'var(--gold-dark)', fontWeight: 500 }}>
              {savings}
            </span>
          )}
        </div>
      </div>
    </motion.div>
  )
}