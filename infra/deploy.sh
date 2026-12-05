#!/usr/bin/env bash
# Publishes the site to S3 and clears the CloudFront cache.
# Usage: BUCKET=your-bucket DISTRIBUTION_ID=E123ABC ./infra/deploy.sh
set -euo pipefail

: "${BUCKET:?Set BUCKET to the S3 bucket name}"
: "${DISTRIBUTION_ID:?Set DISTRIBUTION_ID to the CloudFront distribution ID}"

cd "$(dirname "$0")/.."

EXCLUDES=(--exclude ".git/*" --exclude "infra/*" --exclude "mail/*" --exclude ".DS_Store" --exclude "*/.DS_Store" --exclude "~\$*" --exclude "README.md" --exclude "apple-business-connect-checklist.txt" --exclude ".gitignore")

# 1. HTML, XML, and text: revalidated often so edits appear quickly
aws s3 sync . "s3://${BUCKET}" --delete "${EXCLUDES[@]}" \
  --exclude "*" --include "*.html" --include "*.xml" --include "*.txt" --include "*.webmanifest" \
  --cache-control "public, max-age=300, must-revalidate"

# 2. CSS and JS: not fingerprinted, so a short cache
aws s3 sync . "s3://${BUCKET}" "${EXCLUDES[@]}" \
  --exclude "*" --include "*.css" --include "*.js" \
  --cache-control "public, max-age=86400"

# 3. Fonts, images, and icons: long cache
aws s3 sync . "s3://${BUCKET}" "${EXCLUDES[@]}" \
  --exclude "*" --include "*.woff2" --include "*.svg" --include "*.png" --include "*.jpg" --include "*.ico" \
  --cache-control "public, max-age=2592000"

aws cloudfront create-invalidation --distribution-id "${DISTRIBUTION_ID}" --paths "/*"
echo "Deployed."
