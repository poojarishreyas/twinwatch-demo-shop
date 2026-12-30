"""Acme Shop API — a small, real FastAPI service.

Talks to Postgres (products, orders) and caches the product list in Redis.
Used as a demo target for Twinwatch / TwinStrike digital twins.
"""
import hashlib
import hmac
import json
import os
import time

import psycopg
import redis
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://shop:shop@db:5432/shop")
REDIS_URL = os.environ.get("REDIS_URL", "redis://cache:6379/0")
ORDER_API_TOKEN = os.environ.get("ORDER_API_TOKEN", "")
ORDER_RATE_LIMIT = 60
IDEMPOTENCY_TTL = 300

app = FastAPI(title="Acme Shop API")
cache = redis.from_url(REDIS_URL, decode_responses=True)


def db():
    """Open a short-lived connection, retrying while Postgres boots."""
    last = None
    for _ in range(10):
        try:
            return psycopg.connect(DATABASE_URL, connect_timeout=3)
        except Exception as exc:  # noqa: BLE001 - demo: retry any connect error
            last = exc
            time.sleep(1)
    raise RuntimeError(f"database unavailable: {last}")


class Order(BaseModel):
    product_id: int = Field(gt=0, le=2147483647)
    qty: int = Field(gt=0, le=1000)


def require_token(request: Request):
    auth = request.headers.get("authorization", "")
    token = auth[7:] if auth.lower().startswith("bearer ") else request.headers.get("x-api-token")
    if not ORDER_API_TOKEN or not token or not hmac.compare_digest(token.encode(), ORDER_API_TOKEN.encode()):
        raise HTTPException(401, "unauthorized", headers={"WWW-Authenticate": "Bearer"})


def rate_limit(request: Request):
    forwarded = request.headers.get("x-forwarded-for", "")
    client = forwarded.split(",")[0].strip() if forwarded else (request.client.host if request.client else "unknown")
    key = f"rate:{client}"
    try:
        count = cache.incr(key)
        if count == 1:
            cache.expire(key, 60)
    except redis.RedisError:
        raise HTTPException(503, "rate limiter unavailable")
    if count > ORDER_RATE_LIMIT:
        raise HTTPException(429, "too many requests")


def idempotency_key(request: Request, order: Order):
    key = request.headers.get("idempotency-key")
    if not key:
        return None
    digest = hmac.new(
        ORDER_API_TOKEN.encode(),
        f"{key}:{order.product_id}:{order.qty}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"order:idem:{digest}"


def clear_idempotency(key):
    if key:
        try:
            cache.delete(key)
        except redis.RedisError:
            pass


@app.get("/")
def root():
    return {"service": "acme-shop-api", "status": "ok"}


@app.get("/health")
def health():
    try:
        with db() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        cache.ping()
        return {"db": "up", "cache": "up"}
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"unhealthy: {exc}")


@app.get("/products")
def products():
    cached = cache.get("products")
    if cached:
        return json.loads(cached)
    with db() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, name, price, stock FROM products ORDER BY id")
        rows = [
            {"id": r[0], "name": r[1], "price": float(r[2]), "stock": r[3]}
            for r in cur.fetchall()
        ]
    cache.setex("products", 30, json.dumps(rows))
    return rows


@app.post("/orders")
def create_order(order: Order, request: Request):
    require_token(request)
    rate_limit(request)
    idem = idempotency_key(request, order)
    if idem:
        try:
            existing = cache.get(idem)
            if existing:
                if existing == "pending":
                    raise HTTPException(409, "request in progress")
                return json.loads(existing)
            reserved = cache.set(idem, "pending", nx=True, ex=IDEMPOTENCY_TTL)
        except redis.RedisError:
            raise HTTPException(503, "cache unavailable")
        if not reserved:
            raise HTTPException(409, "duplicate request")
    try:
        with db() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE products SET stock = stock - %s WHERE id = %s AND stock >= %s RETURNING stock",
                (order.qty, order.product_id, order.qty),
            )
            if cur.fetchone() is None:
                cur.execute("SELECT 1 FROM products WHERE id = %s", (order.product_id,))
                if not cur.fetchone():
                    raise HTTPException(404, "product not found")
                raise HTTPException(409, "not enough stock")
            cur.execute(
                "INSERT INTO orders (product_id, qty) VALUES (%s, %s) RETURNING id",
                (order.product_id, order.qty),
            )
            order_id = cur.fetchone()[0]
            conn.commit()
    except HTTPException:
        clear_idempotency(idem)
        raise
    except (psycopg.errors.CheckViolation, psycopg.errors.NumericValueOutOfRange, psycopg.errors.InvalidTextRepresentation):
        clear_idempotency(idem)
        raise HTTPException(422, "invalid order")
    except psycopg.Error:
        clear_idempotency(idem)
        raise HTTPException(400, "order could not be completed")
    result = {"order_id": order_id, "product_id": order.product_id, "qty": order.qty}
    try:
        if idem:
            cache.setex(idem, IDEMPOTENCY_TTL, json.dumps(result))
        cache.delete("products")
    except redis.RedisError:
        pass
    return result
