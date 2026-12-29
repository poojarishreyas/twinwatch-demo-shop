# Acme Shop — demo microservices

A small, deliberately typical e-commerce microservice stack, meant as a demo
target for **Twinwatch / TwinStrike** — import it, build a digital twin, and run
analyses against the twin.

## Topology

| Service | Role | Exposure | Networks |
|---|---|---|---|
| `gateway` | Public edge (nginx) | `8080:80` (public) | edge, app |
| `storefront` | Web UI | internal | app |
| `auth` | Login / JWT | internal | app, data |
| `orders` | Order processing | internal | app, data |
| `payments` | Payment handling (critical) | internal | data |
| `db` | PostgreSQL (critical datastore) | internal | data |
| `cache` | Redis | internal | data |
| `queue` | RabbitMQ | internal | data |

`gateway` is the only public entry point. `payments` and `db` are the crown
jewels, reachable only across the `data` network.

## Use it

In Twinwatch → **Import from GitHub**, paste this repo's URL, then build the
twin and run an analysis.

> Credentials in this compose file are obvious placeholders for a throwaway demo
> target. Don't reuse them anywhere real.
