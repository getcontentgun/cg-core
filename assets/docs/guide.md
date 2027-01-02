# GET /v1/guide

What the calling tenant can do with its templates, as examples: every bundle with its example
carousel, and every template with its description and its sample texts. The tool `guide` of the
remote MCP server hands it to Claude, which answers a question for help with example requests
taken from it, see [mcp/remote.md](mcp/remote.md#tools). `contentgun-webapp` shows the templates to
the customers with it.

## Request

**Method:** `GET`
**Auth:** `Authorization: Bearer <key>`

## Responses

| Status | Body | Description |
|--------|------|-------------|
| `200` | see below | The guide |
| `401` | `{"ok": false, "error": "Unauthorized."}` | Missing or wrong key |

```json
{
  "ok": true,
  "bundles": [
    {
      "name": "demo",
      "description": "A neutral demo bundle: slate cards with an amber accent, Space Grotesk headlines, Inter text and JetBrains Mono code.",
      "revision": "4be1f07c9a2d6358",
      "colors": {
        "color-background": "#1e2a36",
        "color-text": "#f3efe6",
        "color-accent": "#f2b33d",
        "color-on-accent": "#1e2a36",
        "color-muted": "#9aabbc",
        "color-line": "rgba(154, 171, 188, 0.35)",
        "color-code-background": "#16202a",
        "color-code-bar": "#233140",
        "color-code-text": "#e6e1d6",
        "color-code-line-number": "#627487",
        "color-code-highlight": "rgba(242, 179, 61, 0.14)",
        "color-code-keyword": "#f2b33d",
        "color-code-string": "#a3d39c",
        "color-code-number": "#f4a582",
        "color-code-comment": "#7f91a3",
        "color-code-function": "#8fc3ee",
        "color-code-type": "#7fd1c4",
        "color-code-builtin": "#c9a9ef",
        "color-code-decorator": "#ee9fc4",
        "color-code-operator": "#c5cfd9",
        "color-code-inserted": "#a3d39c",
        "color-code-deleted": "#f08c82"
      },
      "carousel": {
        "prompt": "Erstelle mit ContentGun ein Karussell mit 5 Folien.\nTitelfolie: Drei Gewohnheiten für bessere Beiträge.\nThema: Arbeitsweise\nDazwischen drei Folien, je eine Gewohnheit. Die Texte schreibst du selbst.\nSchlussfolie: Klein anfangen, regelmäßig liefern.\nGib es mir auch als PDF.",
        "slides": [
          {
            "template": "demo/carousel-cover",
            "fields": {
              "topic": "Arbeitsweise",
              "headline": "Drei Gewohnheiten für bessere Beiträge.",
              "subline": "Und wie du sie in deinen Alltag holst."
            },
            "icon_name": null
          },
          {
            "template": "demo/carousel-content",
            "fields": {
              "headline": "Erst das Ziel, dann der Text",
              "body": "Wer vor dem Schreiben festlegt, was ein Beitrag erreichen soll, braucht weniger Runden in der Abstimmung und trifft den Ton schneller."
            },
            "icon_name": null
          },
          {
            "template": "demo/carousel-content",
            "fields": {
              "headline": "Ein Gedanke pro Folie",
              "body": "Jede Folie trägt genau eine Aussage. Was nicht hineinpasst, bekommt eine eigene Folie oder fällt weg."
            },
            "icon_name": null
          },
          {
            "template": "demo/carousel-content",
            "fields": {
              "headline": "Feste Zeiten statt Eingebung",
              "body": "Ein Termin pro Woche für Ideen und einer fürs Schreiben: So entstehen Beiträge auch in vollen Wochen."
            },
            "icon_name": null
          },
          {
            "template": "demo/carousel-closing",
            "fields": {
              "headline": "Klein anfangen, regelmäßig liefern.",
              "cta": "Welche Gewohnheit probierst du als Erstes aus?"
            },
            "icon_name": null
          }
        ]
      }
    }
  ],
  "templates": [
    {
      "id": "demo/card",
      "bundle": "demo",
      "description": "Slate card: an amber bar above a large left-aligned headline, a subline under it, and the handle in the header row.",
      "accepts_image": false,
      "has_fallback_image": false,
      "themes": [],
      "samples": {
        "headline": "Gute Vorlagen sparen jede Woche Stunden.",
        "subline": "Text rein, fertige Karte raus.",
        "handle": "@contentgun"
      },
      "code_sample": null
    },
    {
      "id": "demo/card-image",
      "bundle": "demo",
      "description": "Card on a full-bleed background image under a slate gradient: the headline and subline at the bottom, the handle in the header row. Without an image it uses the bundle's fallback image.",
      "accepts_image": true,
      "has_fallback_image": true,
      "themes": [],
      "samples": {
        "headline": "Ein Bild trägt die Stimmung, die Zeile die Aussage.",
        "subline": "Das Bild kommt mit der Anfrage.",
        "handle": "@contentgun"
      },
      "code_sample": null
    },
    {
      "id": "demo/carousel-closing",
      "bundle": "demo",
      "description": "Last carousel slide: an amber bar, the resolution headline, the call-to-action question, and the header row with handle and pagination.",
      "accepts_image": false,
      "has_fallback_image": false,
      "themes": [],
      "samples": {
        "headline": "Klein anfangen, regelmäßig liefern.",
        "cta": "Welche Gewohnheit probierst du als Erstes aus?",
        "pagination": "5/5",
        "handle": "@contentgun"
      },
      "code_sample": null
    },
    {
      "id": "demo/carousel-content",
      "bundle": "demo",
      "description": "Carousel content slide: an amber bar, the headline, body text, an optional image or icon under it, and the header row with handle and pagination. An icon is drawn in amber, or with icon_color 'text' in the text color; an image is shown as sent.",
      "accepts_image": true,
      "has_fallback_image": false,
      "themes": [],
      "samples": {
        "headline": "Erst das Ziel, dann der Text",
        "body": "Wer vor dem Schreiben festlegt, was ein Beitrag erreichen soll, braucht weniger Runden in der Abstimmung und trifft den Ton schneller.",
        "pagination": "2/5",
        "handle": "@contentgun"
      },
      "code_sample": null
    },
    {
      "id": "demo/carousel-cover",
      "bundle": "demo",
      "description": "First carousel slide: the topic in an amber label, the hook headline, a subline, the handle in the header row and an amber swipe button at the bottom right.",
      "accepts_image": false,
      "has_fallback_image": false,
      "themes": [],
      "samples": {
        "headline": "Drei Gewohnheiten für bessere Beiträge.",
        "topic": "Arbeitsweise",
        "subline": "Und wie du sie in deinen Alltag holst.",
        "handle": "@contentgun"
      },
      "code_sample": null
    },
    {
      "id": "demo/code",
      "bundle": "demo",
      "description": "Code card: an amber bar, the headline, and under it the code in a dark window with an optional file name in the window's bar, highlighted in the bundle's colors. The code comes as code with its language, a short name such as python, javascript or bash, and optionally line_numbers and highlight_lines. At most 14 lines of 48 columns, so cut the snippet down to the lines that make the point.",
      "accepts_image": false,
      "has_fallback_image": false,
      "themes": [],
      "samples": {
        "headline": "Eine Karte, ein Aufruf",
        "filename": "render.py",
        "handle": "@contentgun"
      },
      "code_sample": {
        "code": "import httpx\n\ndef render(headline: str) -> bytes:\n    response = httpx.post(\n        f\"{BASE_URL}/v1/render\",\n        json={\"headline\": headline},\n        headers={\"Authorization\": AUTH},\n    )\n    response.raise_for_status()\n    return response.content\n",
        "language": "python",
        "line_numbers": true,
        "highlight_lines": [
          6
        ]
      }
    },
    {
      "id": "demo/quote",
      "bundle": "demo",
      "description": "Quote card for testimonials, customer voices and quotes from talks: an amber quotation mark, an optional headline as the hook, the quote, and under it the author with role or source and an optional round portrait from the image. Send the quote without quotation marks; the card draws its own.",
      "accepts_image": true,
      "has_fallback_image": false,
      "themes": [],
      "samples": {
        "headline": "Vier Stunden pro Woche gespart",
        "quote": "Seit wir unsere Karten aus Vorlagen bauen, geht kein Beitrag mehr in die dritte Abstimmungsrunde.",
        "author": "Maria Beispiel",
        "role": "Leiterin Marketing, Beispiel GmbH",
        "handle": "@contentgun"
      },
      "code_sample": null
    }
  ],
  "videos": []
}
```

## Example

```
curl -s -H "Authorization: Bearer $API_KEY" http://127.0.0.1:8010/v1/guide
```

## Notes

- The guide covers the bundles and templates that [`GET /v1/templates`](templates-list.md) lists for the same key, in the same order: the bundles by name, the templates by id. The example above is what the one tenant of a fresh clone gets. What a render request needs, the formats, fields, limits and icons, comes from that route.
- `samples` is the `[samples]` table of the template's `template.toml`, which [`GET /v1/debug/html`](debug-html.md) shows as its preview. The listing leaves it out, and the render endpoint never falls back to it. `accepts_image` says whether the template takes a picture, as in the listing.
- `carousel` is the example carousel of the bundle's `guide.toml`, see [Template bundles](bundles/README.md#guidetoml), with the request that makes it as `prompt`; a bundle without the file has `null`. The slides come in order, a `carousel-cover`, one or more `carousel-content` and a `carousel-closing`, each with the id of its template, its fields as the file gives them, and `icon_name`, an icon of the bundle's set or `null`. The service checked every slide like a render request when it loaded the bundle.
- The slides of an example carousel usually carry neither pagination nor handle: whoever renders the carousel numbers the slides and sets the handle, as the MCP tool `render_carousel` does.
- `themes` are the values the field `theme` takes, the default first, as the CSS of the bundle selects them with `data-theme`, see [Template bundles](bundles/README.md#look). It is empty for a template without the field. `has_fallback_image` says whether a card without an image shows one of the bundle, and `code_sample` is the `[code_sample]` of a template with code, else `null`.
- `videos` are the templates that the videos of a bundle are cut with, see [Template bundles](bundles/README.md#videos). The service does not render them, so `GET /v1/templates` does not list them. Each has its `id`, `bundle`, `name`, `description`, `formats` and `samples`, and a still at the address below. The bundle `demo` has none.
- `revision`, `colors` and `videos` are for `contentgun-webapp`, and the tool `guide` leaves them out. `revision` changes with every file of the bundle and with the version of the service, so a picture of a card is good for as long as it stays the same. `colors` holds the custom properties of the bundle that are a color, by their name without the `--` in front.

## GET /v1/guide/pictures/<bundle>/<template>

The still of a template of `videos`, as the file in the bundle.

**Method:** `GET`
**Auth:** `Authorization: Bearer <key>`

| Status | Body | Description |
|--------|------|-------------|
| `200` | the image | `image/png`, `image/jpeg` or `image/webp` |
| `401` | `{"ok": false, "error": "Unauthorized."}` | Missing or wrong key |
| `404` | `{"ok": false, "error": "No video template is called 'acme/talking-head'."}` | The tenant has no video template of this name. A card has no still: render it |
