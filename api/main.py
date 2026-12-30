"""Acme Shop API — a small, real FastAPI service.

Talks to Postgres (products, orders) and caches the product list in Redis.
Used as a demo target for Twinwatch / TwinStrike digital twins.
"""
import json
import os
import time

import psycopg
import redis
from fastapi import FastAPI, HTTPException
from psycopg import errors as pg_errors
from pydantic import BaseModel, Field

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://shop:shop@db:5432/shop")
REDIS_URL = os.environ.get("REDIS_URL", "redis://cache:6379/0")

app = FastAPI(title="Acme Shop API", redirect_slashes=False)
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
    product_id: int = Field(ge=1)
    qty: int = Field(ge=1, le=1000)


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
def create_order(order: Order):
    if order.qty < 1:
        raise HTTPException(422, "qty must be positive")
    try:
        with db() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE products SET stock = stock - %s WHERE id = %s AND stock >= %s",
                (order.qty, order.product_id, order.qty),
            )
            if cur.rowcount == 0:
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
    except (OverflowError, pg_errors.DataError, pg_errors.IntegrityError):
        raise HTTPException(422, "invalid order")
    cache.delete("products")
    return {"order_id": order_id, "product_id": order.product_id, "qty": order.qty}
