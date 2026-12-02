# personal-website

## Run the API locally

From the repository root, with your Python environment active:

```sh
python -m pip install -r server/requirements.txt
gunicorn --reload --bind 127.0.0.1:8080 server.main:app
```

Cloud Run uses the same `server.main:app` entry point and binds to its
assigned port.

To run Vite, the Express proxy, and Flask together, use `bash ./run-local.sh`
from the repository root. It uses `server/venv` and `client/.env`; the local
proxy configuration should point `API_BASE_URL` to `http://127.0.0.1:8080`
and set `PORT=3000`. For local GeoIP verification, provide the database path:

```sh
GEOIP_DATABASE_PATH=/absolute/path/to/dbip-city-lite.mmdb \
TRUST_VISITOR_PROXY=1 TRUST_PROXY_HOPS=0 TRUST_CLOUDFLARE=0 \
bash ./run-local.sh
```

Use the Vite URL printed by the script; it chooses the next port when 5173
is already occupied. Ordinary localhost visits correctly have unknown
country/region. For controlled location testing, send a known public test IP
in `X-Visitor-IP` directly to local Flask on port 8080. The frontend proxy
deliberately overwrites this header and ignores spoofed forwarding headers
when `TRUST_PROXY_HOPS=0`.

## Neon

The `neon/` directory holds the Neon CLI configuration and tooling. Run
`npm ci` there to install the tooling. From that directory, `neon deploy`
applies `neon.ts` to the linked branch and writes credentials to the ignored
`neon/.env.local` file.

Keep database schema changes in `neon/migrations/`. To set up visitor
tracking, select the target branch and database in the Neon SQL Editor and
run each pending file in `neon/migrations/` once, in numerical order.
Apply the migrations before deploying code that writes visitor records.

Flask loads `neon/.env.local` for local development. On Cloud Run, expose
the pooled `DATABASE_URL` to the API service from Secret Manager. Use
`DATABASE_URL_UNPOOLED` for schema migrations.

## Visitor analytics

`POST /api/visit` records anonymous browser activity, not authentication.
The existing `visitor_id` cookie lasts one year and remains HttpOnly,
SameSite=Lax, and Secure on Cloud Run. Clearing cookies or using another
browser creates another visitor. Cookie IDs must never authorize access.

Apply migrations 003 through 005 after migrations 001 and 002 **before
deploying the API**, using a direct connection. Test migrations on a Neon
development branch before applying them to production. Existing visitor rows
remain intact; historical sessions and locations cannot be reconstructed.

Each visitor has a new session after 30 minutes without a tracking request.
Reloads, tabs sharing a cookie, and React Router navigation update the active
session. The visitor upsert serializes concurrent requests across API workers.
Sessions retain the first request's attribution and estimated location:

- `country_code`: ISO country code, such as `US`.
- `region_code`: the country's first-level subdivision code, such as `IL`.
  Interpret it together with `country_code`.
- `region_name`: the state/province name when available. Providers such as
  DB-IP City Lite supply this without an ISO subdivision code.
- `landing_page`: pathname only; query parameters and fragments are removed.
- `referrer_hostname`: hostname only; the browser omits same-origin referrers.
- `utm_source`, `utm_medium`, `utm_campaign`, `utm_term`, `utm_content`:
  allowlisted campaign values, limited to 200 characters each.
- `started_at`, `last_seen_at`, `request_count`: observed tracking activity.

The frontend sends a request on initial load and pathname/search navigation.
Article hash routes are normalized: `/#articles` is stored as `/articles`,
and `/#articles/<slug>` is stored as `/articles/<slug>`. Moving between the
article list and individual articles creates tracking requests. Ordinary
section anchors and consecutive navigation to the same pathname/search do not.

Each request with a known page path also inserts a `public.page_views` row
with `page_path`, `viewed_at`, and `session_id`, even during an existing session.
Reloads and returning to a page after visiting another page count as new views.
Query parameters and ordinary fragments are not stored in page paths.
Session landing pages still retain only the first request's path.
Deleting a visitor cascades through sessions to their page views.
Historical page views cannot be reconstructed; counts begin after deployment.

To see views and distinct cookie-based visitors for the changelog, article list,
and each article (over the last 30 days):

```sql
SELECT pv.page_path,
       count(*) AS page_views,
       count(DISTINCT s.visitor_id) AS unique_visitors
FROM public.page_views AS pv
JOIN public.visit_sessions AS s USING (session_id)
WHERE pv.viewed_at >= now() - interval '30 days'
  AND (pv.page_path IN ('/change-log', '/articles')
       OR pv.page_path LIKE '/articles/%')
GROUP BY pv.page_path
ORDER BY page_views DESC, pv.page_path;
```

There is no heartbeat. Idle time and reading time are not measured, and
`request_count` is not a count of people or unique pages.
Empty requests from older clients still work, with unknown attribution.
Tracking failures never block page rendering; API status and latency remain
visible in Express logs. Track 429/502/503 responses in production monitoring.

### Proxy trust before deployment

Express defaults to trusting no forwarding headers locally. On Cloud Run it
requires `TRUST_PROXY_HOPS`, the verified number of trusted proxy hops in the
direct ingress path. The client deployment workflow requires the GitHub
repository variable `CLIENT_TRUST_PROXY_HOPS` (1–99) and applies it to Cloud Run.
Do not guess this value or use `trust proxy = true`.

Verify the ingress path in your deployment: direct Cloud Run, an external load
balancer, or a CDN can produce different forwarding chains. Count from the
application socket toward the client, excluding the client itself. A Google
external Application Load Balancer appends the client IP and forwarding-rule
IP to `X-Forwarded-For`; account for any additional Cloud Run proxy entries.
See [Express proxy trust](https://expressjs.com/en/guide/behind-proxies/) and
[Google's forwarding-header documentation](https://docs.cloud.google.com/load-balancing/docs/https#x-forwarded-for_header).

The production domain `ryanctruong.com` uses Cloudflare, and direct Cloud Run
URLs are also reachable. The verified direct Cloud Run suffix is one hop:
`CLIENT_TRUST_PROXY_HOPS=1`. Set `CLIENT_TRUST_CLOUDFLARE=1` to additionally
trust one Cloudflare peer from its published IPv4/IPv6 ranges beyond that suffix. The workflow
applies these as `TRUST_PROXY_HOPS` and `TRUST_CLOUDFLARE` on the frontend.
This supports both entry paths: direct requests stop at their actual client
IP, while Cloudflare requests can resolve through the known Cloudflare peer.
Do not use a fixed count of two for both routes.

The committed ranges in `client/cloudflare-ips.json` come from
[Cloudflare's official list](https://www.cloudflare.com/ips/). Refresh and
review them when Cloudflare updates its proxy networks. Revalidate the policy
after ingress changes and when adding other proxies. If restricting traffic
to Cloudflare is a separate requirement, enforce it at the ingress layer;
the analytics trust policy does not prevent direct access.

A temporary private Cloud Run probe on 2026-11-28 confirmed that direct
requests have a single trusted socket hop and that a spoofed header prefix
is preserved ahead of the real client IP. Proxy tests cover direct requests,
Cloudflare IPv4/IPv6 peers, and spoofed prefixes. After releasing the new code,
verify the actual production-domain path from two external networks as well.
Do not retain IPs in analytics or create a public header-echo endpoint.

Express resolves `request.ip` using that policy for all rate limiters and
overwrites the private `X-Visitor-IP` header sent to Flask. It never forwards
incoming `X-Visitor-IP`, `X-Forwarded-For`, or `X-Forwarded-Proto` headers.
Flask deliberately does not use a blanket `ProxyFix` configuration.

The API deployment sets `TRUST_VISITOR_PROXY=1`, verifies that invoker IAM checking
is enabled and no public service IAM bindings exist, and preserves that policy.
Its smoke test also requires anonymous calls to return 403. IAM changes are
managed separately: the deployment account has Cloud Run Developer permission,
which permits deployment/invocation without granting IAM policy administration.
Keep API `roles/run.invoker` permission restricted to the website
runtime service account and trusted deployment operators; verify there is no
`allUsers` or `allAuthenticatedUsers` binding and that the Cloud Run invoker
IAM check is enabled. Header trust relies on this private API boundary.
For local proxy/geolocation testing, start Flask with
`TRUST_VISITOR_PROXY=1`; leave this unset if testing Flask directly.

Rate limits use Express's in-memory store per instance. They are basic abuse
protection, not a service-wide quota across Cloud Run instances or revisions.

### Country and region lookup

The API uses a local MaxMind-compatible **City** database (DB-IP City Lite,
GeoLite2 City, or GeoIP2 City). Obtain the database under its provider's
license, decompress it, and mount it read-only into the API container.
Set the API's `GEOIP_DATABASE_PATH` to that path.
For Cloud Run, a read-only Cloud Storage volume is one option; grant the API
service account access only to the database bucket. Do not commit database
files, provider credentials, or license keys. Replace the file periodically
and restart/redeploy API workers so they open the updated database.

The production dataset is DB-IP City Lite, November 2026, from
[the official download](https://db-ip.com/db/download/ip-to-city-lite).
The decompressed database matches the provider's published SHA-1 checksum
`a6f14e8da5565c713cdda9f1959a904b2eb88337`. It is licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); the application
footer supplies the required DB-IP attribution link. The dataset's free tier
has reduced coverage and accuracy. No provider API account or key is needed.

Production infrastructure prepared on 2026-11-28:

- Migrations 003 and 004 applied to the `production` Neon branch after validation
  on an expiring branch cloned from production.
- Private regional bucket: `gs://rt-pweb-prod-geoip`, with uniform bucket access
  and public access prevention. The API runtime account has bucket-level
  `roles/storage.objectViewer` permission.
- Versioned object: `dbip-city-lite-2026-11.mmdb`.
- Read-only API mount: `/geoip` using the Cloud Run second-generation environment.
- API settings: `GEOIP_DATABASE_PATH=/geoip/dbip-city-lite-2026-11.mmdb`,
  `TRUST_VISITOR_PROXY=1`, and 512 MiB memory.
- API invoker IAM checking enabled; anonymous backend requests return 403,
  while `/api/health` through the website returns 200.

An isolated private probe read the mounted file as UID 10001 using the API
runtime service account and verified its checksum. A separate smoke test
used the real database through Flask against the Neon verification branch
and confirmed country/region persistence. Infrastructure configuration uses
the existing application images; release the pending code to activate the new
session tracking, proxy policy, and GeoIP lookup on the production site.

The deployment workflow preserves separately configured volumes and environment
variables. It does not download a fresh database on each deployment. For a
monthly refresh, verify the next official download against its published
checksum, upload it under a new versioned object name, validate lookups, then
update `GEOIP_DATABASE_PATH` in a new API revision. Preserve the previous
object/path so rollback remains possible. Keep attribution when using DB-IP.
When no database is configured, the API logs a startup warning and records
NULL country/region. A configured file that cannot be opened fails startup.
Private, invalid, and unmapped IP addresses also produce unknown locations.
GeoIP is approximate; VPNs and network routing affect it. No IP addresses,
coordinates, full referrer URLs, or arbitrary query parameters are stored in
the analytics tables. There are no outbound geolocation requests.

### Verification

Run `node --test proxy.test.mjs` from `client/`. Run
`python -m unittest discover -s server/tests -v` from the repository root.
Database tests need `TEST_DATABASE_URL` pointing to a **fresh, disposable**
PostgreSQL database whose name ends in `_test`; they apply all migrations and
truncate visitor/session/contact tables between tests. Never point this at a
development or production database containing data you want to keep. CI runs
these tests against its own PostgreSQL service.

Choose and document an analytics retention period before launch, and include
the actual cookie/analytics behavior in your privacy information. Database
records currently persist until explicitly deleted; cookie expiry does not
remove them. Deleting a visitor cascades to their sessions and preserves
contact submissions with a NULL visitor reference.

## Articles and changelog content

Add articles to `client/src/pages/Articles/content/` and release notes to
`client/src/pages/ChangeLog/content/` as `.md` files. Both use the shared
`MarkdownContent` component and frontmatter parser. Entries appear newest first.

```markdown
---
title: Origin Update
date: 2026-11-24
description: A short summary of the release.
---

## Added

- Describe what changed.
```

Use a unique title within each collection and a valid `YYYY-MM-DD` date.
Descriptions are optional. Markdown supports links, lists, images, tables,
and fenced code blocks with syntax highlighting and a copy button.

## Site releases

`client/package.json` is the source of truth for the site version. To prepare
a release, run `npm version <MAJOR.MINOR.PATCH> --no-git-tag-version` in
`client/`, then add `client/src/pages/ChangeLog/content/v<VERSION>.md`
(for example, `v1.0.0.md`). Use the version in the title and describe the
release in the Markdown body. Commit the package, lockfile, and changelog
together and merge to `main`.

Package or changelog changes trigger both production deployment workflows.
After either deployment completes successfully, `Release site` checks that
the latest client and server deployment runs for that exact commit both
succeeded, including their smoke tests. Only
then does it publish `v<VERSION>` targeting that commit, using the changelog
body as the release notes. An existing site release is left unchanged;
ordinary deployments without a version bump do not publish a new version.
Only `Release site` creates GitHub release tags and releases. The client and
server workflows deploy their services without creating separate releases.
Deployment history remains available in GitHub Actions and the container image
identifiers. Previously published deployment tags and releases are retained.

If a deployment fails, rerun that deployment in GitHub Actions. Its successful
completion triggers another release check. If only `Release site` fails,
rerun that workflow after correcting the cause. Both deployment runs must
exist for the same commit; success on a different commit does not count.
This automation becomes active when the workflow is merged into the default
branch. Creating the site release does not itself deploy either service.
