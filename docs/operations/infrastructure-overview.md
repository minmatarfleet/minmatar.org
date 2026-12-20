# Infrastructure overview

The map of how minmatar.org fits together: what pilots reach, what runs on our server, and which outside services it depends on. Start here, then follow the links for detail. What runs where on the server itself, port by port, is in [production-host.md](production-host.md).

Host-specific values (addresses, accounts, keys, firewall rules, bucket names) are not in this repository. They are in the team's private operations notes. Last checked against production on 17 December 2026.

## The picture

```mermaid
flowchart LR
    pilots([Pilots and FCs]) -->|HTTPS| nginx
    mumble([Mumble clients]) -->|64738 TCP/UDP| murmur

    subgraph host [Production host: one physical Linux server]
        nginx[nginx: TLS for every site]
        nginx --> edge[Traefik edge]
        edge --> frontend[frontend: Astro]
        edge --> app[app: Django API]
        nginx --> metabase[Metabase]
        nginx --> amamake[Amamake hub: Node, systemd]
        app --> mariadb[(MariaDB + ProxySQL, on the host)]
        app --> redis[(redis: cache and Celery broker)]
        celery[Celery workers and beat] --> redis
        celery --> mariadb
        bot[Discord bot] --> app
        murmur[voice-murmur] <--> voiceauth[voice-auth]
        voiceauth --> edge
        metabase --> mariadb
        cron[Host cron: backups, prune, disk check]
    end

    celery --> esi[EVE ESI and SSO]
    celery --> zkill[zKillboard]
    app --> discord[Discord API]
    bot --> discord
    cron -->|encrypted| b2[(Offsite object storage)]
    app --> sentry[Sentry]
    frontend --> sentry
    cron --> sentry
    gha[GitHub Actions] -->|SSH, forced-command gate| host
```

## What pilots reach

| Address | What it is | Served by |
| --- | --- | --- |
| `my.minmatar.org` | The website | nginx, then `edge`, then the `frontend` containers |
| `my.minmatar.org/rust` | Rust, the component library's Storybook | nginx, then `edge`, then `rust` |
| `api.minmatar.org` | The Django API, used by the website, the desktop and mobile apps, the bot and the agent MCP endpoint | nginx, then `edge`, then the `app` containers |
| `metabase.minmatar.org` | Metabase dashboards for leadership, read-only on the production data | nginx, then `metabase` |
| `voice.minmatar.org` | Fleet voice on Mumble. Clients connect to port 64738 directly, not through nginx | `voice-murmur`, with `voice-auth` checking each sign-in ([mumble-architecture.md](../mumble-architecture.md)) |
| `amamake.minmatar.org` | The Amamake hub | A separate Node app on the same host, run by systemd. Its code is not in this repository |

DNS for minmatar.org is held at the domain registrar and changed only by the IT owner. Certificates for every site come from Let's Encrypt and are renewed on the host.

## What runs on the host

Everything runs on one physical server. Three layers share it:

1. **Host services**: nginx, certbot, MariaDB 10.6 with ProxySQL in front, a host Redis, the Amamake hub's Node services, the firewall units, and the cron jobs for backups and cleanup. These are configured on the host, not in this repository; [production-host.md](production-host.md) lists them and the rebuild order.
2. **The Compose stack** in `docker-compose-prod.yml`: `edge` (Traefik), `app`, `frontend`, `rust`, the Celery workers and `beat`, `bot`, `redis`, `voice-murmur`, `voice-auth` and `metabase`. A push to `main` rebuilds and rolls it out ([deploys.md](../architecture/deploys.md)).
3. **Data**: the MariaDB databases on the host (the site's database, and Metabase's own application database), the Murmur volume, and the Redis volume (a cache and queue, rebuilt on start, not backed up).

Because the host is shared, a problem in one layer (a full disk, MariaDB running out of memory, a runaway build cache) affects all of them. [maintenance.md](maintenance.md) is the upkeep that keeps that from happening.

## Outside services we depend on

| Service | What for | If it is down |
| --- | --- | --- |
| GitHub and GitHub Actions | Source code, pull requests, CI, and the deploy that runs on every push to `main` | No deploys; the site keeps running |
| Discord | Sign-in identity, roles, pings, the bot, help tickets | Sign-in and role sync stop; the site stays up for signed-in pilots ([incident-response.md](incident-response.md)) |
| EVE Online ESI and SSO | Character data, corporation data, adding characters | Character sync and ESI features stall and catch up later ([external-limits.md](../architecture/external-limits.md)) |
| zKillboard | Killmails for the feed, battle reports and intel | The feed stalls and catches up later |
| Sentry | Errors from the backend, workers, voice service and browser; cron monitors for the host jobs and Celery schedules | We lose alerts, not service ([monitoring.md](../architecture/monitoring.md)) |
| Offsite object storage (Backblaze B2) | Encrypted nightly backups and the 15-minute binary logs | New backups don't leave the host until it is back; the Sentry check-ins alert ([backups.md](backups.md)) |
| Let's Encrypt | TLS certificates | Renewal waits; certificates are renewed weeks before they expire |
| Turso | The website's store of browser push-notification subscriptions | Push notifications stop; the rest of the site is unaffected |
| Domain registrar | DNS for minmatar.org | Nothing changes unless a record has to |

Who holds the accounts for each, and how their credentials are kept and rotated, is in [access-and-secrets.md](access-and-secrets.md).

## Where to go next

- What runs where on the server, the deploy gate, the host's scheduled jobs and the rebuild order: [production-host.md](production-host.md).
- Deploys without downtime: [deploys.md](../architecture/deploys.md).
- Something is broken: [incident-response.md](incident-response.md).
- The server is gone: [disaster-recovery.md](disaster-recovery.md).
- Upkeep, patching and version pins: [maintenance.md](maintenance.md).
- Accounts, env files and secrets: [access-and-secrets.md](access-and-secrets.md).
