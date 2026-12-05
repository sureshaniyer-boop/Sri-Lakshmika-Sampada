# SLS Digital Employee V2 — Setup and pilot

**Status:** development branch only; private queue and desktop console implemented, not yet deployed or tested with paid APIs. Do not store credentials, private images or real Drive IDs in this public repository.

## 1. One-time configuration (owner)

- Use a private, persistent desktop or cloud runtime. For a Windows desktop, install Python 3.11+, Git, Node.js 20+, GitHub CLI and Python Tkinter. Clone the repo and switch to `sls-ai-agent-v1`.
- Install dependencies: `python -m pip install -r agent/requirements.txt`.
- Create a private local state directory outside the Git repository (e.g. `C:\SLS-Private`). Limit filesystem access to the business owners.
- Enable Google Drive API in a dedicated Google Cloud project. Configure read-only Application Default Credentials for a dedicated identity, and share only the approved reference images and incoming folder with that identity. Do not commit the credential file. See V1 README for details.
- Copy `agent/config.example.json` into the private state directory as `models.json`. Fill the six confirmed Drive IDs and the ID of a new Incoming Materials folder. Do not use example placeholders.
- Set the OpenAI API key via a secure local runtime credential store or protected environment. Do not paste it into GitHub, the config, chat or command history. Use a dedicated API project, restricted permissions and billing alerts; image calls incur separate charges.
- Authenticate GitHub CLI to the business account and configure Git credential integration with `gh auth setup-git`. Ensure access is limited as much as possible to this repository. No credentials in source files.
- Approve use of the reference/source images with the API and confirm commercial-use rights. Review drafts privately; the website repository is public, including pushed review branches.

## 2. Your wife's everyday workflow

Under Incoming Materials create one folder per new unique SKU, e.g. EL-004. Upload P01.jpg (sleeve), P02.jpg (back neckline), P03.jpg (front neckline). Enter verified product details in product.json; upload it last as the ready signal. The folder name and product ID must match. The scanner uses direct child SKU folders, not category subfolders.

Start the local desktop review console:
```powershell
python agent/review_console.py --state-dir "C:\SLS-Private" --config "C:\SLS-Private\models.json"
```

Click Scan Drive. It processes at most one previously unseen complete SKU per scan, generating six photos. Review images opens the local contact sheet and full-resolution image folder. Check each image against the real material and fixed model. Approve or Reject. Submit to GitHub creates a dedicated public review branch and pull request with the six approved previews and catalogue entry. Open PR to review and merge manually, then verify the deployed site. Rejected drafts are never submitted. The UI requires a trusted desktop; phone approval is not implemented.

## 3. Automatic scanning (after one successful pilot)

On Windows, use Task Scheduler to run the following command with the same restricted runtime identity and credentials as the console. Select "Do not start a new instance" if a job is already running. Set the working directory to your cloned repository; start with hourly scans. On a private always-on host use the equivalent cron/service setup. Keep state and credentials persistent. Do not configure an automatic retry on error.

```powershell
python agent/queue_worker.py --state-dir "C:\SLS-Private" scan --config "C:\SLS-Private\models.json"
```

No schedule is enabled by this commit. The desktop must be on for local schedules to run; cloud hosting can be arranged later. The queue tracks SKU and folder ID; failed or interrupted generation requires manual review to prevent duplicate image charges. No automatic merge. A pushed review branch is public even before merge. A PR-open status does not prove the site is deployed; check GitHub Pages.

## 4. Acceptance checklist

- One previously unused SKU; three correct source photos and six verified master images.
- Incomplete folder skipped; repeated scan does not create new image charges for an existing queue entry.
- Check all six preview poses, skin tones, identities, silk lustre, embroidery, neckline and colour.
- Verified MYR price and stock; no accidental replacement of existing SKU.
- Reject path does not push. Approve path verifies manifest and image hashes. Final PR created only on explicit submit.
- Merge only after review; test desktop/mobile, card price, image links and all six selectors.
- Verify actual fabric photos remain available to customers and distinguish styled AI previews from physical-stock photos. Original photos are not automatically published in V2.
