# databench

A self-hosted research workbench: scrape sites with [Maxun](https://github.com/getmaxun/maxun), and work with the results in [Grist](https://github.com/gristlabs/grist-core). This repo installs both on one VM, puts a login in front of Grist so you can use it from anywhere with friends, syncs them on a schedule, and keeps them up to date.

```
Maxun robot (scheduled) → maxun2grist.py (hourly) → Grist table → your formulas and notes
                                  ↑
                      Sync table in Grist (settings)

Internet → your reverse proxy or Cloudflare Tunnel → login (Authelia) → Grist
Your own network → Maxun
```

## What you need

- A VM with Ubuntu LTS or Debian, used only for this. 4 cores, 8 GB RAM and 40 GB disk is a good start.
- A domain for Grist, e.g. `grist.example.com`, with HTTPS from either your own reverse proxy or a Cloudflare Tunnel. Grist only works through this domain, also at home.
- Free ports: 8484 (Grist's login), 5173 and 8080 (Maxun).

**Keep Maxun on your own network.** Anyone who can open it can register, so never forward ports 5173 and 8080 or add them to your proxy.

## Quickstart

**1. Clone and run the setup.**

```bash
sudo apt install -y git
git clone https://github.com/fonorobert/databench
cd databench
./databench setup
```

It asks for the VM's address, Grist's domain, your email, and where to keep data and backups. Then it installs Docker if needed, generates the secrets, and starts everything. **Save the Grist password it shows:** it appears only once.

**2. Point your domain at it,** in one of the two ways under [Making Grist reachable](#making-grist-reachable).

**3. Paste two API keys.** The setup waits for them and shows where to find each one:

| Key | Where |
|---|---|
| Grist | Open `https://<your domain>` → sign in → profile menu → Profile Settings → API Key → Create |
| Maxun | Open `http://<vm>:5173` → register an account → API Key in the menu → generate |

It then creates the `Research hub` document with its `Sync` table, and turns on the hourly sync. To do this step later, press Enter at the prompt and run `databench connect` when you're ready.

**4. Start your first project** with the [playbook](docs/playbook.md).

## Making Grist reachable

**With your own reverse proxy:** send the domain to `http://<vm>:8484`, with websockets on. That's all it needs. For example:

```
# Caddy
grist.example.com {
	reverse_proxy 192.168.1.50:8484
}
```

```nginx
# nginx, inside the server block that has your certificate
location / {
    proxy_pass http://192.168.1.50:8484;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header X-Forwarded-For $remote_addr;
    client_max_body_size 100m;
}
```

**With a Cloudflare Tunnel:** create a tunnel in Cloudflare's Zero Trust dashboard and copy its token. Add your domain to it as a public hostname with the service `http://gateway:8484`. Then put the token in `.env` as `CLOUDFLARE_TUNNEL_TOKEN` and run `databench setup`. To stop using it, remove the token and run the setup again.

`databench connect` tells you whether the domain works.

## Sharing Grist with friends

```bash
databench user add friend@example.com Their Name
```

This prints a password to pass on. Then share a document or workspace with the same email address in Grist. Friends see only what you share with them, and can create documents of their own.

| Command | What it does |
|---|---|
| `databench user list` | Shows who can sign in |
| `databench user password EMAIL` | Sets a new password |
| `databench user remove EMAIL` | Blocks someone at once. Their documents stay |
| `databench user code` | Shows the last login code, if you haven't set up email |

- **Two-step login:** set `LOGIN_POLICY=two_factor` in `.env` and run `databench setup`. Everyone then adds an authenticator app or passkey at their next sign-in, which needs a one-time code.
- **Email:** with the `SMTP_*` settings in `.env`, those codes go out by email and people can reset their own password. Without them, you read out the code from `databench user code`.
- After a restart or a new password, everyone has to sign in again.
- Grist's API isn't reachable from outside, as every request needs a signed-in browser. On the VM itself it's at `http://localhost:8485`.

## Commands

After the setup, `databench` works from any folder.

| Command | What it does |
|---|---|
| `databench status` | Shows services, versions and the last sync |
| `databench sync` | Syncs now. Takes the options of `maxun2grist.py`, e.g. `--only cars --dry-run`. `m2g` is a shortcut |
| `databench setup` | Applies changes to `.env`, and repairs whatever is missing |
| `databench connect` | Checks the API keys and asks for new ones if needed |
| `databench user ...` | Manages who can sign in to Grist, see above |
| `databench update` | Pulls this repo and applies it |
| `databench upgrade` | Backs up, then updates Grist, Maxun and the login |
| `databench backup` | Saves all data, settings and secrets to one file |
| `databench restore FILE` | Puts a backup back |
| `databench logs [service]` | Follows the logs. `databench logs sync` shows the sync's |
| `databench compose ...` | Runs any `docker compose` command on this setup |

Restarting services interrupts running robots, so run `setup`, `update`, `upgrade` and `backup` between scrapes.

## Changing settings

Edit `.env` in the repo folder, then run `databench setup`. [`.env.example`](.env.example) describes every setting, including the sync schedule and how many Maxun jobs may run at once.

For anything `.env` doesn't cover, create a `compose.override.yml`. It's loaded automatically, and git ignores it.

## Updating

There are two separate updates:

- **`databench update`** brings improvements from this repo: scripts, timers, default settings. Your `.env` stays, and settings added since then are filled in. Grist and Maxun keep their versions.
- **`databench upgrade`** brings new versions of Grist, Maxun and the login. Maxun is an early 0.x version, so read its [release notes](https://github.com/getmaxun/maxun/releases) first.

To stay on one version, set its tag in `.env`, e.g. `GRIST_TAG=1.7.23`.

**If an upgrade goes wrong,** run the `databench restore` command it printed. This brings back the old data and the old versions, and pins those versions in `.env`. Remove the `*_TAG` lines there when you want to upgrade again.

A restore keeps the data it replaced in a `before-restore-<time>` folder inside the data folder. Delete that folder once you no longer need it.

## Backups and moving to a new VM

`databench backup` stops the services for a moment and writes a file to the backup folder, by default `/var/backups/databench`. The newest five are kept. If that's on the same disk as the data, copy them elsewhere too. **Each file contains your secrets and API keys.**

To move, run `./databench setup` on the new VM, press Enter at the API key prompt, then run `databench restore FILE`. The new VM keeps its own address and domain.

## What's where

| Path | Contents |
|---|---|
| `databench` | The management script |
| `compose.yml` | All services: Grist, Maxun, the login and the tunnel |
| `gateway/` | Settings of the login (Authelia) and the gateway that enforces it (Caddy) |
| `.env` | Your settings and secrets. Never committed |
| `scripts/maxun2grist.py` | The sync script. Installed to `/usr/local/bin` |
| `systemd/` | The sync's service and timer |
| `docs/playbook.md` | How to run a research project, and troubleshooting |
| `/var/lib/databench` | All data, unless you chose another folder |
| `/var/backups/databench` | Backups, unless you chose another folder |
