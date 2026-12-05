# SLS AI Catalogue Agent — V1 pilot

**Status:** manually triggered starter, not a live automation. No production deployment, no credentials, and no verified model mapping yet.

## Private configuration

1. Create a Google Cloud project with the Drive API enabled and a dedicated read-only identity (service account or OAuth ADC). Grant it access only to the approved model files and incoming product folders. For a service account, share those folders with its service account email as Viewer. Configure Application Default Credentials outside this repository.
2. Create a project API key with a spending limit/alerts in OpenAI Platform. Set OPENAI_API_KEY securely outside the repo; ChatGPT subscription does not include API usage.
3. Create a private JSON configuration file outside the repository with the following exact keys. Replace placeholders with the six **human-verified** Drive image IDs. Do not commit this file.

```json
{"models":{"M01-front":"ID","M01-back":"ID","M02-front":"ID","M02-back":"ID","M03-front":"ID","M03-back":"ID"}}
```

M01 = Fair, M02 = Dusky, M03 = Dark. Each must be a distinct, approved front/back reference. Use only images you have the right to use commercially.

## New product input

Make one private Drive folder per SKU. Upload:
- P01.jpg — sleeve/shoulder
- P02.jpg — back neckline
- P03.jpg — front neckline
- product.json — verified product details, e.g. **illustrative only**:

```json
{"id":"EL-004","category":"elegance","name":"Example name","color":"Example colour","material":"Aari blouse material","price":80,"stock":"Stock Available"}
```

Categories: EL/elegance, PE/premium, RB/bridal, RW/ready. Never infer prices or stock from pictures. Do not reuse a live SKU or accept orders for sample items.

## Pilot

Clone the repository, checkout sls-ai-agent-v1, use Python 3.11+ and Node.js 20+, and install dependencies in a virtual environment:

```sh
python -m pip install -r agent/requirements.txt
python agent/catalogue_agent.py generate --config /private/models.json --folder PRODUCT_FOLDER_ID --drafts /private/sls-drafts
```

The model is configurable through SLS_IMAGE_MODEL (default gpt-image-2.5-sunburst; check your API model access). Each run requests six image edits, which incur API charges. Input photographs are transmitted to the image API. Drafts stay outside the repository. It refuses duplicate drafts and never changes Drive. Failures may incur partial charges; successful slots are not resumed in V1.

Review review.jpg and each full-size image against the original physical material. AI cannot guarantee exact garment fidelity. Reject any identity, skin tone, embroidery, texture or color mismatch. Do not publish unapproved AI-generated previews; label them as styled model previews and retain original material photos for customers.

After approval, use a clean, dedicated review branch (not main):

```sh
python agent/catalogue_agent.py publish --draft /private/sls-drafts/EL-004 --repo . --approve
git status
git diff -- products.js
```

The publish command only prepares local changes: six WebP images plus a catalogue entry. Inspect them, commit only those files, push the review branch, and open a pull request. After merging an approved PR, the existing Pages deployment can publish the site. Check the deployed catalogue card, price, all six selectors, and mobile/desktop rendering. Existing product-image directories cannot be overwritten in this pilot.

## Later automation

After validating one product, add a scheduled worker or Drive-triggered service that watches the designated incoming folder, tracks source hashes/SKUs, persists drafts and retry state, and creates review PRs. Keep API credentials in secure runtime secrets; never in this public repository. Human merge approval should remain until garment fidelity and publishing reliability are established.
