# Publishing the project on GitHub

[Русский → GITHUB.md](GITHUB.md)

## What is already prepared
The folder contains everything needed: `.gitignore`, `LICENSE` (MIT), `requirements.txt`, `requirements-scanner.txt`, `.github/workflows/tests.yml` (automatic tests on GitHub), `README.md` (Russian) and `README.en.md` (English).
`LICENSE` already names ZadrotBot as the author, nothing to change.

## What will NOT be uploaded (by design)
- `icons/*.png` and `icons/*.gif` — icons cut from game screenshots are Digital Extremes' assets. They are in `.gitignore` and stay on your computer only.
- Your settings, pins and caches live in `C:\Users\YOUR_USER\.wfcompanion`, outside the project folder, so git never sees them.

## Option 1. No command line (easiest)
1. Sign up at https://github.com and click **New repository**.
2. Name it e.g. `wf-companion`. Visibility: **Private** if unsure (you can make it Public later in Settings). Do **not** tick "Add README / .gitignore / license".
3. Click **Create repository**, then the **uploading an existing file** link.
4. Select the whole content of the project folder (including the hidden `.gitignore` and `.github`) and drag it into the browser. The `.github` folder sometimes fails to upload this way: use option 2 or GitHub Desktop then.
5. Click **Commit changes** at the bottom.

## Option 2. GitHub Desktop
1. Download https://desktop.github.com and sign in.
2. **File → Add local repository…**, pick the project folder, accept **create a repository**.
3. Click **Commit to main**, then **Publish repository** (untick "Keep this code private" for a public repo).

## Option 3. Git on the command line
Install Git (https://git-scm.com/download/win). In the project folder:
```
git init -b main
git add .
git status
git commit -m "WF Companion: first version"
git remote add origin https://github.com/ZadrotBot/wf-companion.git
git push -u origin main
```
`git status` before the commit shows what will be uploaded: `icons/*.png` and `__pycache__` must not be in the list.

## Updating later
- GitHub Desktop: change files → **Commit** → **Push origin**.
- Command line: `git add .` → `git commit -m "what changed"` → `git push`.

## Release for download (optional)
On the repository page: **Releases → Create a new release** → tag `v1.0` → attach a zip of the project so friends can download it without git.

## Checking the automatic tests
After the first upload open the **Actions** tab: the `tests` run should be green. If it is red, open it and send the error text.

## Release with an installer (.exe)
The automatic build is defined in `.github/workflows/release.yml`.
1. **Trial build:** **Actions → release → Run workflow**. After 5-10 minutes the run has an artifact `WF-Companion-Windows` (installer and portable version). Download, install, check.
2. **Real release:** **Releases → Create a new release**, a new tag (e.g. `v1.1.0`) → **Publish release**. The workflow attaches `WF-Companion-Setup.exe` and `WF-Companion-portable.zip` to the release (after 5-10 minutes).
3. If the build is red, open it, expand the red step and send me the error text.
