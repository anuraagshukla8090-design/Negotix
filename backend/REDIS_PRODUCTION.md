# Redis — Production Configuration Guide

## Why This Matters

By default, Redis stores all data in memory only.
After a server restart or crash, all negotiation sessions, analytics events,
and Shopify tokens stored in Redis are **permanently lost**.

This is acceptable in development. In production it is not.

---

## What Is Stored in Redis

| Key pattern | Content | Loss impact |
|---|---|---|
| `neg:session:{merchant_id}:{session_id}` | Active negotiation sessions | In-progress deals lost on restart |
| `neg:lookup:{merchant_id}:{platform}:{user}:{product}` | Session index | Session resume broken |
| `neg:events:{merchant_id}` | Analytics events (sorted set) | Analytics data wiped |
| `shopify:token:{shop}` | Shopify access tokens | All shops disconnected on restart |
| `merchant:config:{merchant_id}:product:{product_id}` | Product negotiation config | Merchant settings lost |
| `merchant:settings:{merchant_id}` | Agent persona settings | Agent settings lost |

---

## Enable Persistence (Required for Production)

### Option 1 — AOF (Append-Only File) — Recommended

AOF logs every write operation. Survives restarts with minimal data loss.

```conf
# redis.conf
appendonly yes
appendfilename "appendonly.aof"
appendfsync everysec          # Safe balance of performance and durability
auto-aof-rewrite-percentage 100
auto-aof-rewrite-min-size 64mb
```

Start Redis with:
```bash
redis-server /path/to/redis.conf
```

### Option 2 — RDB Snapshots (Backup complement)

```conf
# redis.conf
save 900 1       # Save if at least 1 key changed in 900 seconds
save 300 10      # Save if at least 10 keys changed in 300 seconds
save 60 10000    # Save if at least 10000 keys changed in 60 seconds
dbfilename "dump.rdb"
dir /var/lib/redis
```

### Option 3 — Managed Redis (Easiest)

Use a hosted service — persistence is handled for you:

| Provider | Plan | Notes |
|---|---|---|
| **Redis Cloud** | Free 30 MB | Good for staging |
| **Upstash** | Pay-per-request | Serverless, cheap for low traffic |
| **AWS ElastiCache** | r6g.large (~$120/mo) | Production-grade, multi-AZ |
| **Railway Redis** | $5/mo | Simple, good for small merchants |

Set `REDIS_URL` in `.env`:
```env
REDIS_URL=redis://username:password@your-redis-host:6379/0
```

---

## Recommended Production `redis.conf`

```conf
# Persistence
appendonly yes
appendfsync everysec

# Memory limit (prevents OOM on small servers)
maxmemory 256mb
maxmemory-policy allkeys-lru

# Security
requirepass your_strong_password_here
bind 127.0.0.1

# Performance
tcp-keepalive 300
timeout 0
```

Then update `.env`:
```env
REDIS_URL=redis://:your_strong_password_here@127.0.0.1:6379/0
```

---

## Verify Persistence Is Active

```bash
redis-cli CONFIG GET appendonly
# Should return: appendonly yes

redis-cli CONFIG GET save
# Should return non-empty save schedule
```

After a restart, run:
```bash
redis-cli keys "shopify:token:*"
# Should still show your installed shops
```

---

## Key TTLs in This Application

| Key type | TTL |
|---|---|
| Sessions | `SESSION_TTL_SECONDS` (default 3600 = 1 hour, sliding) |
| Session lookup index | Same as session |
| OAuth CSRF state | 600 seconds (10 minutes, by design) |
| Analytics events | No TTL — capped at 1000 per merchant via `ZREMRANGEBYRANK` |
| Shopify tokens | No TTL — permanent until uninstall webhook |
| Merchant config | No TTL — permanent |
| Merchant settings | No TTL — permanent |

Adjust `SESSION_TTL_SECONDS` in `.env` to control session expiry window.
