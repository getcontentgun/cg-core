# GET /v1/admin/tenants/<name>/bundles

Lists every bundle that a tenant can be given: the ones in its folder, also those that its
`bundles` list leaves out, and the built-in ones. `contentgun-webapp` asks for it before it changes
that list. What the tenant sees itself is in [`GET /v1/templates`](templates-list.md).

## Request

**Method:** `GET`
**Auth:** `Authorization: Bearer <INTERNAL_KEY>`. No header `X-Contentgun-Tenant`: the path names the
tenant. A key of a tenant is a `401`, its own included.

## Responses

| Status | Body | Description |
|--------|------|-------------|
| `200` | see below | The bundles as the last [reload](admin-reload.md) has loaded them, the tenant's own first |
| `401` | `{"ok": false, "error": "Unauthorized."}` | No internal key |
| `404` | `{"ok": false, "error": "No tenant is called 'nope'."}` | No tenant has this name |

```json
{
  "ok": true,
  "bundles": [
    {
      "name": "acme-brand",
      "builtin": false,
      "colors": { "color-background": "#1e2a36", "color-accent": "#f2b33d" },
      "templates": ["acme-brand/card", "acme-brand/quote"]
    },
    {
      "name": "demo",
      "builtin": true,
      "colors": { "color-background": "#1e2a36", "color-accent": "#f2b33d" },
      "templates": ["demo/card", "demo/card-image"]
    }
  ]
}
```

`colors` is what [`GET /v1/guide`](guide.md) says about them.

## Example

```
curl -sS -H "Authorization: Bearer $INTERNAL_KEY" http://127.0.0.1:8010/v1/admin/tenants/acme/bundles
```
