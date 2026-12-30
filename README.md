# Acme Shop — demo microservices (runnable)

A small but **real** e-commerce microservice stack. It actually runs with
`docker compose up` and is meant as a demo target for **Twinwatch / TwinStrike**:
import it, build a digital twin, and run analyses against the twin.

## Run it

```bash
docker compose up --build
```

Then open <http://localhost:8080> — the storefront loads products live from the
API, which reads Postgres and caches in Redis.

Set `ORDER_API_TOKEN` in the environment (for example
`ORDER_API_TOKEN=my-demo-token docker compose up --build`) to allow order
creation; without it, `POST /api/orders` rejects all requests. Send the token
as `X-API-Token` or `Authorization: Bearer <token>`, and optionally an
`Idempotency-Key` header to deduplicate retries.

Quick checks:

```bash
curl localhost:8080/api/health      # {"db":"up","cache":"up"}
curl localhost:8080/api/products    # seeded product list
curl -X POST localhost:8080/api/orders \
     -H 'content-type: application/json' -H "x-api-token: $ORDER_API_TOKEN" \
     -d '{"product_id":1,"qty":2}'
```

## Topology

| Service | Role | Exposure | Networks |
|---|---|---|---|
| `gateway` | nginx reverse proxy | **`8080:80` (public)** | edge, app |
| `storefront` | static web UI | internal | app |
| `api` | FastAPI (products, orders) | internal `:8000` | app, data |
| `db` | PostgreSQL (critical) | internal | data |
| `cache` | Redis | internal | data |

`gateway` is the only public entry point. `db` is the crown jewel, reachable
only across the `data` network, two hops in from the internet
(internet → gateway → api → db).

## Notes

- `api` builds from `./api` (Python/FastAPI); the rest are stock images.
- The passwords in `docker-compose.yml` are obvious placeholders for a throwaway
  demo target — don't reuse them anywhere real.
