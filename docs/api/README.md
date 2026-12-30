# API and dashboard

- `GET /api/documents`, `GET /api/documents/{id}`, `POST /api/documents/{id}/review`
- All need the `X-API-Key` header. Dashboard: `/dashboard`. API reference: `/docs`.

## Limitations
One shared key: no user accounts, roles, audit log or rate limiting, and no HTTPS.
Run it on your own computer only. Extraction and conversion are still started from the
command line. A React frontend is not built; this page is plain HTML and JavaScript.
