# CloudFront and S3 settings for SEO

These settings are applied in AWS, not in the site code. Do them in order.

## 1. Return a real 404 page for missing URLs
Today a missing URL returns S3's `AccessDenied` XML with status 403.

CloudFront distribution > **Error pages** > **Create custom error response**, twice:

| HTTP error code | Response page path | HTTP response code | Error caching minimum TTL |
|---|---|---|---|
| 403 | `/404.html` | 404 | 60 |
| 404 | `/404.html` | 404 | 60 |

`/404.html` carries `noindex`, so it will not be indexed.

## 2. Redirect www to the main domain and fix folder URLs
1. CloudFront > **Functions** > **Create function**, runtime `cloudfront-js-2.0`.
2. Paste `infra/cloudfront-viewer-request.js`, **Publish**.
3. Distribution > **Behaviors** > default behavior > **Function associations** > Viewer request = this function.
4. Make sure `www.nycconsult.com` is listed under **Alternate domain names** and covered by the certificate.

Result: `www.` redirects (301) to `nycconsult.com`, and `/insights/` redirects to `/insights/index.html`.

## 3. Turn on compression
Default behavior > **Cache policy**: use `CachingOptimized` (it enables gzip and Brotli), and set **Compress objects automatically** = Yes.
Check: `curl -sI -H 'Accept-Encoding: br' https://nycconsult.com/subpage.css` should show `content-encoding: br`.

## 4. Add security headers
Default behavior > **Response headers policy** > create a policy with:

| Header | Value |
|---|---|
| Strict-Transport-Security | `max-age=31536000; includeSubDomains` |
| X-Content-Type-Options | `nosniff` |
| Referrer-Policy | `strict-origin-when-cross-origin` |
| X-Frame-Options | `DENY` |
| Permissions-Policy | `camera=(), microphone=(), geolocation=()` |

Only add `includeSubDomains` if every subdomain serves HTTPS.

## 5. Cache headers and deploying
Run `BUCKET=... DISTRIBUTION_ID=... ./infra/deploy.sh`. It sets `Cache-Control` per file type
(HTML 5 minutes, CSS/JS 1 day, fonts and images 30 days) and invalidates CloudFront.
The `infra/`, `mail/`, and `README.md` files are not uploaded.

## 6. Optional: make S3 return 404 instead of 403
If the bucket is private behind an Origin Access Control, also grant that principal `s3:ListBucket`
on the bucket. Missing files then return 404. Step 1 already covers visitors either way.

## 7. After deploying
- Search Console: submit `https://nycconsult.com/sitemap.xml` and request indexing for the homepage.
- Bing Webmaster Tools: submit the same sitemap.
- GA4: mark `calendly_click`, `email_click`, and `generate_lead` as key events.
