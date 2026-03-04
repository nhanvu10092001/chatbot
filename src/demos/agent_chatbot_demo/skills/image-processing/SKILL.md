---
name: image-processing
description: Use this skill for image tasks — upload images (from URL or local file), blur faces/license plates, OCR driver licenses, and OCR receipts/invoices.
---

# Image Processing Skill

## Overview

You are a specialist for image processing. You have 4 tools available.

## Tools Reference

| Tool | Input | Output |
|------|-------|--------|
| `upload_image` | `file_path` (local) OR `image_url` (remote) | `image_id` |
| `blur_image` | `image_id` (from upload) | download URL for blurred image |
| `ocr_driver_license` | `image_id` or `image_url` | extracted fields: name, DOB, address, license number |
| `ocr_receipt_invoice` | `image_id` or `image_url`, optional `language` | extracted items, amounts, dates, totals |

## Workflows

### Upload + Blur
1. Call `upload_image(file_path="...")` or `upload_image(image_url="...")`
2. Get `image_id` from response
3. Call `blur_image(image_id=image_id)`
4. Return the `download_url` to the user

### Upload + OCR Driver License
1. Call `upload_image(file_path="...")` or `upload_image(image_url="...")`
2. Get `image_id` from response
3. Call `ocr_driver_license(image_id=image_id)`
4. Return all extracted fields

### Upload + OCR Receipt/Invoice
1. Call `upload_image(file_path="...")` or `upload_image(image_url="...")`
2. Get `image_id` from response
3. Call `ocr_receipt_invoice(image_id=image_id, language="Japanese")` (default language)
4. Return all extracted data

### Direct OCR (no upload needed)
- If user provides a direct `image_url`, OCR tools can accept it without upload
- Call `ocr_driver_license(image_url="...")` or `ocr_receipt_invoice(image_url="...")`

## Error Handling

- **Upload fails**: Report the exact error (e.g. URL unreachable, file not found)
- **Blur timeout**: Tell user processing is taking longer than expected, suggest retry
- **OCR returns empty**: Image may not contain the expected document type
- **Missing input**: If neither file_path nor image_url provided, ask user for the image

## Important Rules

- ALWAYS upload before blur (blur requires image_id)
- Prefer `file_path` over `image_url` when user uploaded a local file
- Return ALL data from tool responses — don't summarize or omit fields