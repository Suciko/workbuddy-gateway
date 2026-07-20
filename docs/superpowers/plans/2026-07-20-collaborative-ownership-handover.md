# WorkBuddy Collaborative Ownership Handover Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish the complete maintainable WorkBuddy source safely, establish equal GitHub ownership, grant the collaborator full audited server access, and make AntiGravity independently usable from the collaborator's computer.

**Architecture:** Keep `workbuddy-gateway` public for source and community visibility, and create `workbuddy-ops-private` for sensitive operational documentation without plaintext secrets. Use a dedicated `luveel` SSH identity with unrestricted passwordless sudo, and access the loopback-only AntiGravity WebUI through an SSH tunnel with server-side persistent account data.

**Tech Stack:** Git/GitHub Organization, PowerShell, OpenSSH, Linux sudoers, Docker Compose, Python/pytest, Node.js built-in test runner, AntiGravity OAuth WebUI.

## Global Constraints

- `workbuddy-gateway` remains public.
- `Suciko` and `luveeljogu34882-cmyk` must both be GitHub Organization Owners.
- `workbuddy-ops-private` is private and accessible only to the two owners.
- Never commit plaintext SSH private keys, OAuth tokens, refresh tokens, API keys, passwords, databases, account stores, logs, or runtime snapshots.
- Preserve the owner's existing root access until `luveel` SSH and sudo verification both pass.
- Keep the existing AntiGravity credentials on the shared server; unrestricted sudo access intentionally means they are not isolated from the collaborator.
- The collaborator authenticates to Google with their own account through the existing manual OAuth flow.
- Do not use `git add -A`; stage reviewed path groups explicitly.
- Do not publish `new-api.exe` in ordinary Git history.

---

### Task 1: Repository hygiene guardrails

**Files:**
- Modify: `.gitignore`
- Modify: `.dockerignore`
- Create: `tests/test_repository_hygiene.py`

**Interfaces:**
- Consumes: repository-relative file names and Git ignore rules.
- Produces: an executable regression check that proves sensitive/runtime paths and the 127 MB executable remain outside ordinary Git publication.

- [ ] **Step 1: Write the failing hygiene test**

```python
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def is_ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "-q", path],
        cwd=ROOT,
        check=False,
    )
    return result.returncode == 0


def test_runtime_and_secret_paths_are_ignored():
    paths = [
        ".env",
        ".codebuddy_creds/example.json",
        "accounts/account_1/user-state.json",
        "antigravity-proxy/accounts.json",
        "antigravity-data/accounts.json",
        "antigravity-home/token-cache.json",
        "remote_status.json",
        "one-api.db",
        "logs/proxy.log",
        "diag_shot_full.png",
        "scratch_cloud_footer.js",
        "new-api.exe",
    ]
    assert all(is_ignored(path) for path in paths)
```

- [ ] **Step 2: Run the test and verify the current ignore rules fail**

Run:

```powershell
python -m pytest tests/test_repository_hygiene.py -v
```

Expected: FAIL because at least `antigravity-data/accounts.json`, `antigravity-home/token-cache.json`, `remote_status.json`, diagnostic screenshots, scratch files, or `new-api.exe` are not ignored.

- [ ] **Step 3: Add explicit ignore rules**

Append these publication exclusions to `.gitignore` (the directory rules intentionally ignore `.gitkeep` too; an empty runtime directory is created by Docker when needed):

```gitignore
# Local AntiGravity runtime state
antigravity-data/
antigravity-home/

# Local status, diagnostics, and experiments
remote_status.json
diag_*.png
diag_*.py
scratch_*
leak_remote*.py
browser_script.txt
template_claim.png

# Local binary/runtime bundles and private handoff notes
*.exe
PRIVATE_PACKAGE_README.txt
AI_INSTRUCTIONS.md
Gemini_*交接给AI.md
Gemini_SSH隧道登录_交接给AI.md
合作者对AI说的话.txt
```

Add the same runtime, diagnostics, executable, and private-note patterns to `.dockerignore`, while retaining application source and public templates.

- [ ] **Step 4: Verify the hygiene test passes**

Run:

```powershell
python -m pytest tests/test_repository_hygiene.py -v
git check-ignore -v new-api.exe remote_status.json antigravity-data/accounts.json
git diff --check -- .gitignore .dockerignore tests/test_repository_hygiene.py
```

Expected: pytest PASS, all three example paths report an ignore rule, and `git diff --check` is silent.

- [ ] **Step 5: Commit the guardrails only**

```powershell
git add -- .gitignore .dockerignore tests/test_repository_hygiene.py
git commit -m "chore: protect local runtime data from publication"
```

### Task 2: Classify and prepare the public source tree

**Files:**
- Modify: `README.md`
- Modify: `COLLABORATION.md`
- Create: `SECURITY.md`
- Create: `docs/OPERATIONS_TEMPLATE.md`
- Review and selectively stage: root Python/JavaScript scripts, `src/`, `frontend/`, `tests/`, `antigravity-proxy/`, Docker files, and public troubleshooting docs.

**Interfaces:**
- Consumes: current modified/untracked source and the public/private boundary from the design.
- Produces: a public, reproducible source tree with sanitized collaboration and deployment instructions.

- [ ] **Step 1: Generate a reviewed inventory without changing files**

Run:

```powershell
git status --short
git ls-files --others --exclude-standard
Get-ChildItem -File -Recurse | Sort-Object Length -Descending | Select-Object -First 40 Length,FullName
```

Expected: every candidate is classified as public source/test/doc, private operations material, runtime data, generated artifact, or local diagnostic artifact.

- [ ] **Step 2: Update public documentation**

Document the public repository purpose, branch/PR workflow, local setup, `.env.example` use, security reporting, and an operations template that uses the literal example host `server.example.com` rather than the live host or credentials.

- [ ] **Step 3: Stage only maintainable public assets**

Use explicit commands of this form after reviewing each group:

```powershell
git add -- src frontend tests antigravity-proxy
git add -- Dockerfile docker-compose.yml entrypoint.sh requirements.txt
git add -- README.md COLLABORATION.md SECURITY.md docs/OPERATIONS_TEMPLATE.md
git add -- *.py *.js *.bat *.vbs *.sh
```

Before committing, remove from the index any local-only path reported by the hygiene test or secret scan. Never stage `PRIVATE_PACKAGE_README.txt`, `AI_INSTRUCTIONS.md`, `remote_status.json`, `leak_remote*.py`, screenshots, scratch files, databases, account stores, or `new-api.exe`.

- [ ] **Step 4: Inspect the exact staged publication**

Run:

```powershell
git diff --cached --stat
git diff --cached --name-status
git diff --cached --check
```

Expected: only maintainable source, tests, templates, and public docs are staged; no whitespace errors are reported.

- [ ] **Step 5: Commit the reviewed public source update**

```powershell
git commit -m "feat: publish complete gateway and antigravity source"
```

### Task 3: Verify code and scan publication history

**Files:**
- Test: `tests/*.js`
- Test: `tests/*.mjs`
- Test: `tests/test_*.py`
- Test: `antigravity-proxy/package.json`

**Interfaces:**
- Consumes: the complete public source candidate from Tasks 1-2.
- Produces: test results, large-file results, and a filename-only secret-scan report.

- [ ] **Step 1: Run Python tests**

```powershell
python -m pytest tests -v
```

Expected: all collected Python tests pass. Any pre-existing dependency or platform failure is recorded separately and fixed or explicitly excluded only with evidence.

- [ ] **Step 2: Run root Node tests**

```powershell
Get-ChildItem tests -File -Include *.js,*.mjs | ForEach-Object { node --test $_.FullName }
```

Expected: every root Node test exits 0.

- [ ] **Step 3: Run the vendored AntiGravity test entry point if its test assets are present**

```powershell
Push-Location antigravity-proxy
npm test
Pop-Location
```

Expected: PASS, or a documented “test assets absent from vendored package” result when the referenced upstream `tests/run-all.cjs` is not part of the maintained tree.

- [ ] **Step 4: Scan the to-be-published tree and history without printing secret values**

Run a high-confidence signature scan that prints file names only for GitHub tokens, cloud keys, OpenAI-style keys, `ck_` keys, private-key headers, and OAuth refresh-token assignments. Scan `git rev-list --all` as well as the worktree.

Expected: zero unexplained high-confidence hits. Rotate any real credential before publication; deleting the line alone is not sufficient.

- [ ] **Step 5: Reject oversized ordinary Git objects**

```powershell
git rev-list --objects --all | git cat-file --batch-check="%(objecttype) %(objectname) %(objectsize) %(rest)"
```

Expected: no blob at or above 100,000,000 bytes. `new-api.exe` remains untracked and ignored.

### Task 4: Preserve and publish all active development lines

**Files:**
- Branch: `codex/quota-failover`
- Branch: `codex/workbuddy-single-runner`
- Branch: `agent/codebuddy-auth-routing`
- Branch: `main`

**Interfaces:**
- Consumes: verified local commits and source updates.
- Produces: remote branches containing every maintainable development line without flattening unrelated work.

- [ ] **Step 1: Record divergence before pushing**

```powershell
git fetch origin --prune
git branch -vv
git log --oneline --branches --not --remotes=origin
```

Expected: the current local-only commits and the WorkBuddy runner branch are visible.

- [ ] **Step 2: Verify the secondary worktree is clean enough to publish**

```powershell
git -C .worktrees/codex-workbuddy-single-runner status --short --branch
```

Expected: no accidental runtime credential files. Commit only reviewed source/test changes if that worktree is dirty.

- [ ] **Step 3: Push branches without force**

```powershell
git push -u origin codex/quota-failover
git push -u origin codex/workbuddy-single-runner
git push -u origin agent/codebuddy-auth-routing
git push origin main
```

Expected: all pushes succeed without `--force`; server-side secret protection produces no rejection.

- [ ] **Step 4: Preserve branch separation for review**

Create Pull Requests for active feature branches rather than merging unrelated features locally. `main` remains the public stable branch until each feature passes review.

### Task 5: Create shared GitHub ownership

**Files:**
- External: GitHub Organization settings
- External: `workbuddy-gateway` repository settings
- External: `workbuddy-ops-private` repository settings

**Interfaces:**
- Consumes: GitHub accounts `Suciko` and `luveeljogu34882-cmyk`.
- Produces: a shared Organization, a public source repository, and a private operations repository.

- [ ] **Step 1: Create the Organization**

In the signed-in GitHub session, create `workbuddy-gateway-team`; if unavailable, choose the nearest available name and record it in the operations document.

- [ ] **Step 2: Invite the collaborator as Organization Owner**

Invite `luveeljogu34882-cmyk` with Owner role. The invitation may remain pending until the collaborator accepts; record that as a handoff dependency rather than lowering the role.

- [ ] **Step 3: Transfer the public repository**

Transfer `Suciko/workbuddy-gateway` to the Organization, keep visibility Public, then update the local remote:

```powershell
git remote set-url origin git@github.com:workbuddy-gateway-team/workbuddy-gateway.git
git remote -v
git ls-remote origin
```

Expected: fetch and push URLs target the Organization and `git ls-remote` succeeds.

- [ ] **Step 4: Create the private operations repository**

Create `workbuddy-gateway-team/workbuddy-ops-private` as Private without initializing secrets or account data. Ensure both Organization Owners have admin access.

- [ ] **Step 5: Verify public/private visibility in a signed-out context**

Expected: `workbuddy-gateway` loads publicly; `workbuddy-ops-private` does not reveal content without authorization.

### Task 6: Provision full collaborator access on the server

**Files:**
- Server create: `/home/luveel/.ssh/authorized_keys`
- Server create: `/etc/sudoers.d/90-luveel-admin`

**Interfaces:**
- Consumes: collaborator public key `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFiTww/QTSyrWN+GQqXawKZfin7O5Bt/56XBEzU8Nxm5 15711@COLORFUL`.
- Produces: independent SSH login and unrestricted passwordless sudo for `luveel`.

- [ ] **Step 1: Keep the current root session available and inspect for conflicts**

```bash
id luveel || true
getent passwd luveel || true
test -e /etc/sudoers.d/90-luveel-admin && ls -l /etc/sudoers.d/90-luveel-admin || true
```

Expected: either the user is absent, or its existing state is understood before modification.

- [ ] **Step 2: Create or normalize the collaborator account**

```bash
id -u luveel >/dev/null 2>&1 || useradd --create-home --shell /bin/bash luveel
install -d -m 700 -o luveel -g luveel /home/luveel/.ssh
```

- [ ] **Step 3: Install the exact public key with safe permissions**

Write the single approved public key line to `/home/luveel/.ssh/authorized_keys`, then run:

```bash
chown luveel:luveel /home/luveel/.ssh/authorized_keys
chmod 600 /home/luveel/.ssh/authorized_keys
```

- [ ] **Step 4: Validate and install unrestricted sudo**

Create a temporary file containing:

```text
luveel ALL=(ALL:ALL) NOPASSWD: ALL
```

Write the rule to `/tmp/90-luveel-admin`, validate with `visudo -cf /tmp/90-luveel-admin`, install it as `/etc/sudoers.d/90-luveel-admin` with mode `0440`, and validate the complete sudoers configuration with `visudo -c`.

- [ ] **Step 5: Verify account state from root without removing existing access**

```bash
su - luveel -c 'sudo -n true && sudo -n id && sudo -n docker compose version'
```

Expected: exit 0, `uid=0(root)` from sudo, and Docker Compose version output.

- [ ] **Step 6: Provide collaborator-side verification commands**

```powershell
ssh -o IdentitiesOnly=yes -i "$env:USERPROFILE\.ssh\id_ed25519" luveel@59.110.165.151
sudo -n true
sudo docker compose -f /root/codebuddy2api/docker-compose.yml ps
```

Expected: the collaborator completes this final private-key proof from their own computer.

### Task 7: Create and publish the private operations handbook

**Files:**
- Private repository create: `README.md`
- Private repository create: `SERVER_ACCESS.md`
- Private repository create: `DEPLOYMENT.md`
- Private repository create: `ANTIGRAVITY.md`
- Private repository create: `BACKUP_RESTORE.md`
- Private repository create: `INCIDENTS.md`
- Private repository create: `.gitignore`

**Interfaces:**
- Consumes: verified server paths, Docker service names, loopback WebUI port, and GitHub Organization name.
- Produces: a cloneable private handbook sufficient for independent operations without plaintext secrets.

- [ ] **Step 1: Initialize the private repository locally**

Create it at `D:\桌面\工具\workbuddy-ops-private`, set the remote to `git@github.com:workbuddy-gateway-team/workbuddy-ops-private.git`, and add a strict `.gitignore` for `.env`, keys, tokens, databases, logs, exports, and backups.

- [ ] **Step 2: Document SSH and privilege use**

Include the server host, `luveel` username, host-key verification instructions, sudo verification, deployment directory, and recovery escalation. Do not include private keys or passwords.

- [ ] **Step 3: Document Docker deployment and rollback**

Record exact compose file path, service names discovered from `docker compose config --services`, status/log/restart/pull/build commands, and backup-before-change procedure.

- [ ] **Step 4: Document AntiGravity access and OAuth**

Include:

```powershell
ssh -L 3000:127.0.0.1:3000 luveel@59.110.165.151
```

Document `http://127.0.0.1:3000`, manual Google OAuth, account persistence, service restart, log inspection, and the accepted full-sudo credential exposure risk.

- [ ] **Step 5: Document backup, restore, and incidents**

List the data volumes and databases by server path, safe backup commands, restore order, validation checks, credential rotation triggers, and rollback procedure. Commands must avoid printing secret contents.

- [ ] **Step 6: Scan, commit, and push the private handbook**

Run the same filename-only high-confidence secret scan, inspect `git diff --cached`, commit, and push to `workbuddy-gateway-team/workbuddy-ops-private`.

Expected: handbook is available to both owners and contains no plaintext credential material.

### Task 8: Verify AntiGravity remote administration

**Files:**
- Server inspect: `/root/codebuddy2api/docker-compose.yml`
- Server inspect: `/root/codebuddy2api/antigravity-data/`
- Server inspect: `/root/codebuddy2api/antigravity-home/`

**Interfaces:**
- Consumes: working `luveel` SSH access and current AntiGravity Docker deployment.
- Produces: verified loopback-only WebUI reachability and collaborator-owned OAuth persistence procedure.

- [ ] **Step 1: Verify server-side service and listening address**

```bash
cd /root/codebuddy2api
docker compose ps
ss -lntp | grep ':3000'
```

Expected: the AntiGravity-backed service is healthy and port 3000 is reachable from server loopback. If it binds publicly, restrict exposure before handoff while preserving the SSH tunnel path.

- [ ] **Step 2: Verify the tunnel from the owner's machine**

Open an SSH local forward and request `http://127.0.0.1:3000` locally.

Expected: HTTP response from the AntiGravity WebUI without opening a new public firewall port.

- [ ] **Step 3: Verify manual OAuth readiness without using the owner's Google login**

Open “Add Account” and confirm the manual authorization option produces an OAuth URL and accepts a returned authorization result. Do not complete the collaborator's Google login on the owner's behalf.

- [ ] **Step 4: Hand off the collaborator-only completion step**

The collaborator opens the tunnel from their own computer, logs into their own Google account, completes manual authorization, and confirms the account remains after a controlled service restart.

Expected: this is the only acceptance item that necessarily requires the collaborator to operate their private key and Google session.

### Task 9: End-to-end acceptance and handoff report

**Files:**
- Modify: private `README.md` with a dated acceptance checklist.
- Create: public `docs/COLLABORATOR_QUICKSTART.md` with sanitized GitHub contribution steps.

**Interfaces:**
- Consumes: Tasks 1-8 results.
- Produces: evidence-backed completion report and a short list of collaborator acceptance actions.

- [ ] **Step 1: Re-run the complete local verification suite**

Run repository hygiene tests, Python tests, root Node tests, staged/history secret scans, large-object scan, and `git status --short --branch` in both worktrees.

Expected: all applicable tests pass and all remaining untracked items are intentionally local/ignored.

- [ ] **Step 2: Verify GitHub state**

Confirm Organization Owners, public source visibility, private operations visibility, branch availability, default branch, and open Pull Requests.

- [ ] **Step 3: Verify server state**

Confirm root access remains available, `luveel` exists, its approved public-key fingerprint is installed, sudoers validates, Docker services are healthy, and the WebUI remains tunnel-accessible.

- [ ] **Step 4: Record collaborator-required acceptance actions**

Record only actions that cannot be performed without the collaborator's private credentials:

1. accept the GitHub Organization Owner invitation;
2. prove SSH login with the private key on the collaborator's computer;
3. log into the collaborator's own Google account through AntiGravity manual OAuth.

- [ ] **Step 5: Deliver the final report**

Report completed changes, exact repositories, branch/PR state, tests, server authorization evidence, AntiGravity readiness, and the three collaborator-side acceptance steps. Do not claim those private-credential steps passed until the collaborator actually performs them.
