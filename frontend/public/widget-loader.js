/**
 * Negotiation Widget Loader — widget-loader.js
 *
 * Drop this one script tag on any product page to add "Make an Offer" negotiation.
 *
 * Usage (Shopify Liquid example):
 *
 *   <script
 *     src="https://your-domain.com/widget-loader.js"
 *     data-product-id="{{ product.id }}"
 *     data-customer-id="{{ customer.id | default: 'guest' }}"
 *     data-merchant-key="sk_live_abc123"
 *     data-platform="shopify"
 *     data-shop="{{ shop.permanent_domain }}"
 *     defer>
 *   </script>
 *
 * The script:
 *   1. Injects a "Make an Offer" button near the Add to Cart button
 *   2. On click: opens a full-viewport overlay with an iframe
 *   3. The iframe loads /widget with product/customer context as URL params
 *   4. Listens for postMessage from the iframe to handle deal confirmation
 */
(function () {
  'use strict';

  // ── Read config from the script tag ────────────────────────────────────────
  var currentScript = document.currentScript || (function () {
    var scripts = document.getElementsByTagName('script');
    return scripts[scripts.length - 1];
  })();

  var config = {
    productId:   currentScript.getAttribute('data-product-id')   || '',
    customerId:  currentScript.getAttribute('data-customer-id')  || 'guest',
    merchantKey: currentScript.getAttribute('data-merchant-key') || 'sk_dev_demo',
    platform:    currentScript.getAttribute('data-platform')     || 'shopify',
    shop:        currentScript.getAttribute('data-shop')         || '',
    apiUrl:      currentScript.getAttribute('data-api-url')      || 'http://localhost:8000',
    buttonText:  currentScript.getAttribute('data-button-text')  || '💬 Make an Offer',
    buttonColor: currentScript.getAttribute('data-button-color') || '#6366f1',
  };

  if (!config.productId) {
    console.warn('[NegotiationWidget] data-product-id is required.');
    return;
  }

  // ── Inject styles ──────────────────────────────────────────────────────────
  var style = document.createElement('style');
  style.textContent = [
    '.neg-btn {',
    '  display: inline-flex;',
    '  align-items: center;',
    '  gap: 8px;',
    '  padding: 12px 24px;',
    '  background: ' + config.buttonColor + ';',
    '  color: #fff;',
    '  border: none;',
    '  border-radius: 8px;',
    '  font-size: 16px;',
    '  font-weight: 600;',
    '  cursor: pointer;',
    '  width: 100%;',
    '  justify-content: center;',
    '  margin-top: 12px;',
    '  transition: opacity 0.2s, transform 0.1s;',
    '  font-family: inherit;',
    '}',
    '.neg-btn:hover { opacity: 0.88; transform: translateY(-1px); }',
    '.neg-btn:active { transform: translateY(0); }',
    '.neg-overlay {',
    '  position: fixed;',
    '  inset: 0;',
    '  background: rgba(0,0,0,0.55);',
    '  z-index: 99999;',
    '  display: flex;',
    '  align-items: center;',
    '  justify-content: center;',
    '  backdrop-filter: blur(4px);',
    '  animation: negFadeIn 0.2s ease;',
    '}',
    '.neg-modal {',
    '  width: min(480px, 96vw);',
    '  height: min(680px, 92vh);',
    '  border-radius: 16px;',
    '  overflow: hidden;',
    '  box-shadow: 0 32px 80px rgba(0,0,0,0.4);',
    '  position: relative;',
    '  background: #fff;',
    '}',
    '.neg-close {',
    '  position: absolute;',
    '  top: 12px;',
    '  right: 12px;',
    '  z-index: 1;',
    '  background: rgba(0,0,0,0.18);',
    '  border: none;',
    '  color: #fff;',
    '  border-radius: 50%;',
    '  width: 32px;',
    '  height: 32px;',
    '  font-size: 18px;',
    '  cursor: pointer;',
    '  display: flex;',
    '  align-items: center;',
    '  justify-content: center;',
    '  line-height: 1;',
    '}',
    '.neg-iframe {',
    '  width: 100%;',
    '  height: 100%;',
    '  border: none;',
    '  display: block;',
    '}',
    '@keyframes negFadeIn {',
    '  from { opacity: 0; }',
    '  to   { opacity: 1; }',
    '}',
  ].join('\n');
  document.head.appendChild(style);

  // ── Build the widget URL ───────────────────────────────────────────────────
  function buildWidgetUrl() {
    var params = new URLSearchParams({
      product_id:   config.productId,
      user_id:      config.customerId,
      merchant_key: config.merchantKey,
      platform:     config.platform,
      shop:         config.shop,
      api_url:      config.apiUrl,
    });
    // Widget page is served by the React frontend
    var origin = window.location.origin;
    return origin + '/widget?' + params.toString();
  }

  // ── Overlay management ─────────────────────────────────────────────────────
  var overlay = null;

  function openWidget() {
    if (overlay) return;

    overlay = document.createElement('div');
    overlay.className = 'neg-overlay';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-modal', 'true');
    overlay.setAttribute('aria-label', 'Price negotiation');

    var modal = document.createElement('div');
    modal.className = 'neg-modal';

    var closeBtn = document.createElement('button');
    closeBtn.className = 'neg-close';
    closeBtn.innerHTML = '&times;';
    closeBtn.setAttribute('aria-label', 'Close negotiation');
    closeBtn.addEventListener('click', closeWidget);

    var iframe = document.createElement('iframe');
    iframe.className = 'neg-iframe';
    iframe.src = buildWidgetUrl();
    iframe.title = 'Negotiate price';
    iframe.setAttribute('allow', 'clipboard-write');

    modal.appendChild(closeBtn);
    modal.appendChild(iframe);
    overlay.appendChild(modal);
    document.body.appendChild(overlay);

    // Close on backdrop click (not on modal click)
    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) closeWidget();
    });

    // Close on Escape key
    document.addEventListener('keydown', handleEscape);

    // Lock body scroll
    document.body.style.overflow = 'hidden';
  }

  function closeWidget() {
    if (!overlay) return;
    document.body.removeChild(overlay);
    overlay = null;
    document.body.style.overflow = '';
    document.removeEventListener('keydown', handleEscape);
  }

  function handleEscape(e) {
    if (e.key === 'Escape') closeWidget();
  }

  // ── Handle messages from the widget iframe ─────────────────────────────────
  window.addEventListener('message', function (e) {
    // Only trust messages from the same origin
    if (e.origin !== window.location.origin) return;
    var data = e.data || {};

    if (data.type === 'NEG_CLOSE') {
      closeWidget();
    }

    if (data.type === 'NEG_DEAL_ACCEPTED') {
      // Merchant can listen for this event to trigger any custom post-deal logic
      // e.g. redirect to checkout with the discount code applied
      var event = new CustomEvent('negotiationDealAccepted', {
        detail: {
          discountCode: data.discountCode,
          productId:    data.productId,
          finalPrice:   data.finalPrice,
          sessionId:    data.sessionId,
        },
        bubbles: true,
      });
      document.dispatchEvent(event);

      // Auto-apply: if Shopify checkout URL is known, redirect with discount
      if (data.discountCode && config.shop) {
        var checkoutUrl = 'https://' + config.shop + '/discount/' + data.discountCode
          + '?redirect=/cart';
        setTimeout(function () {
          window.location.href = checkoutUrl;
        }, 1800); // Small delay so buyer sees the success state
      }
    }
  });

  // ── Inject the button ──────────────────────────────────────────────────────
  function injectButton() {
    var btn = document.createElement('button');
    btn.id = 'neg-widget-trigger';
    btn.className = 'neg-btn';
    btn.textContent = config.buttonText;
    btn.setAttribute('aria-haspopup', 'dialog');
    btn.addEventListener('click', openWidget);

    // Try to insert near the Add to Cart button
    var insertTargets = [
      '[data-testid="add-to-cart"]',
      '.product-form__submit',
      'button[name="add"]',
      '.add-to-cart',
      '#AddToCart',
      '.btn--add-to-cart',
      'form[action*="/cart"] button[type="submit"]',
    ];

    var inserted = false;
    for (var i = 0; i < insertTargets.length; i++) {
      var target = document.querySelector(insertTargets[i]);
      if (target && target.parentElement) {
        target.parentElement.insertBefore(btn, target.nextSibling);
        inserted = true;
        break;
      }
    }

    // Fallback: append to the product form or body
    if (!inserted) {
      var form = document.querySelector('form[action*="/cart"]') || document.body;
      form.appendChild(btn);
    }
  }

  // Wait for DOM ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', injectButton);
  } else {
    injectButton();
  }

})();
