# Metadata, sharing and public delivery

Apply to public page templates and actual sharing/export features. Record private routes separately so metadata, preview endpoints and caches do not expose private content. Use intended platforms and product requirements to select card formats; recommended tags and optional SEO features are not universal blockers.

## Freeze the population

Inventory home, content/detail, listing/search, locale, shared-result and error templates that exist. Include query/hash state when it changes the shared object. Record which routes are public, indexable and intended to produce a preview. Choose explicit representative URLs per template, retain the full inventory and label sampling. Do not replace a route-level audit with the home page.

## Inspect initial responses

- Fetch actual public URLs without a logged-in session. Record time, user agent, status, redirect chain, final URL, content type and relevant headers. Compare an ordinary request with a documented target crawler user agent when relevant; spoofing that agent does not prove the provider's own crawler reached the page.
- Inspect the initial HTML head: title, description, canonical, robots, `og:title`, `og:type`, `og:image`, `og:url`, relevant descriptions/locales and card fields for intended platforms. Preserve ordered repeated image properties; multiple images are valid, while conflicting page identity needs investigation.
- Compare identity and content across route templates and with the rendered page. Preview data must describe the public object being shared; canonical policy for search/filter variants follows product intent. Record absent, blank, conflicting, stale and hydration-only values distinctly.
- Check crawl/index intent against response directives, authentication and actual status. Inspect scoped robots/sitemap/language alternates when applicable; a sitemap is not proof of indexing, noindex is not access control, and structured data must describe real visible content.

## Fetch and inspect preview assets

Resolve advertised image URLs against the actual response URL, then verify an unauthenticated GET, redirects, response MIME, actual file signature and decoded dimensions. Check advertised type/dimensions against the file. Inspect image content, legibility and relevant crops at the destination's supported formats, including fallback and dynamically generated images. Use current destination documentation for size/format limits rather than a universal image-size rule. Missing recommended alt or dimension metadata is distinct from a required property or broken image.

Verify cache/version behavior for changed metadata or generated assets using safe existing controls. Keep query strings and preview responses free of credentials/private content. A successful image response does not establish a readable card; an attractive local composition does not establish a real platform preview.

## Exercise the actual sharing journey

In authorized dev resources, drive existing copy-link, native-share, social-link and export controls through the canonical browser/platform harness. Inspect exact payload, public URL, encoding, state and file names. Reload the copied/generated URL in a fresh recipient context where the harness permits it; verify the intended result without relying on sender local storage. Keep the task's browser/session invariant.

Inspect actual generated files/images, not only the on-page preview. Check cancellation, denied permission, unsupported native sharing and copy/export failure. Native OS-sheet and touch behavior require the actual supported platform; source inspection or mocked share calls cannot satisfy those rows. Read non-HTTP targets rather than launching native applications.

Stop before external send, publish or notification. Third-party preview-debugger submissions, cache-refresh requests and new exports need their applicable authorization; private content stays inside approved resources. If platform access or permission is unavailable, retain that receiving-preview/native-flow row as unverified and finish the other checks.

## Evidence and result

Keep response metadata and asset receipts with URLs, times, user agents and status; preserve browser states and actual output artifacts for interactive checks. Separate these evidence layers:

1. Initial HTTP/crawler-visible metadata.
2. Browser-rendered metadata and working controls.
3. Downloaded/generated asset content and actual receiving state.
4. Real destination-platform preview, cache behavior and native-device sharing.

Mark only observed layers verified. Include missing platform access, censored/truncated evidence and sampled-route limits in the release decision. Do not post a share or certify a social preview merely to turn an unverified row into a pass.

## Primary references

- [Open Graph protocol](https://ogp.me/): required properties, ordered arrays and image properties.
- [Google canonical guidance](https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls): canonical signals and consistency; an explicit canonical preference is not universally required.
- Consult the intended sharing platform's current documentation for card support, crawler behavior and image restrictions. Distinguish a documentation/access gap from an observed product failure.
