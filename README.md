# databench

A self-hosted research workbench: scrape sites with [Maxun](https://github.com/getmaxun/maxun), and work with the results in [Grist](https://github.com/gristlabs/grist-core). This repo installs both on one VM, syncs them on a schedule, and keeps them up to date.

```
Maxun robot (scheduled) → maxun2grist.py (hourly) → Grist table → your formulas and notes
                                  ↑
                      Sync table in Grist (settings)
```

## What you need

- A VM with Ubuntu LTS or Debian, used only for this. 4 cores, 8 GB RAM and 40 GB disk is a good start.
- A network you trust. **Grist has no password in this setup:** anyone who can reach the VM is signed in as you, and anyone can register in Maxun. Use it on your LAN or VPN only, and don't forward its ports from the internet.
- Free ports: 8484 (Grist), 5173 and 8080 (Maxun).

## Quickstart

**1. Clone and run the setup.**

```bash
sudo apt install -y git
git clone https://github.com/fonorobert/databench
cd databench
./databench setup
```

It asks for the VM's address and your email, then installs Docker, generates the secrets, and starts everything.

**2. Paste two API keys.** The setup waits for them and shows where to find each one:

| Key | Where |
|---|---|
| Grist | Open `http://<vm>:8484` → Sign in → profile menu → Profile Settings → API Key → Create |
| Maxun | Open `http://<vm>:5173` → register an account → API Key in the menu → generate |

It then creates the `Research hub` document with its `Sync` table, and turns on the hourly sync. To do this step later, press Enter at the prompt and run `databench connect` when you're ready.

**3. Start your first project** with the [playbook](docs/playbook.md).

## Commands

After the setup, `databench` works from any folder.

| Command | What it does |
|---|---|
| `databench status` | Shows services, versions and the last sync |
| `databench sync` | Syncs now. Takes the options of `maxun2grist.py`, e.g. `--only cars --dry-run`. `m2g` is a shortcut |
| `databench setup` | Applies changes to `.env`, and repairs whatever is missing |
| `databench connect` | Checks the API keys and asks for new ones if needed |
| `databench update` | Pulls this repo and applies it |
| `databench upgrade` | Backs up, then updates Grist and Maxun |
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
- **`databench upgrade`** brings new versions of Grist and Maxun. Maxun is an early 0.x version, so read its [release notes](https://github.com/getmaxun/maxun/releases) first.

To stay on one version, set its tag in `.env`, e.g. `GRIST_TAG=1.7.23`.

**If an upgrade goes wrong,** run the `databench restore` command it printed. This brings back the old data and the old versions, and pins those versions in `.env`. Remove the `*_TAG` lines there when you want to upgrade again.

A restore keeps the data it replaced in `/var/lib/databench/before-restore-<time>`. Delete that folder once you no longer need it.

## Backups and moving to a new VM

`databench backup` stops the services for a moment and writes a file to `/var/backups/databench`. The newest five are kept. They're on the same disk as the data, so copy them elsewhere too. **Each file contains your secrets and API keys.**

To move, run `./databench setup` on the new VM, press Enter at the API key prompt, then run `databench restore FILE`. The new VM keeps its own address.

## What's where

| Path | Contents |
|---|---|
| `databench` | The management script |
| `compose.yml` | Grist, Maxun, and Maxun's database, file storage and browser |
| `.env` | Your settings and secrets. Never committed |
| `scripts/maxun2grist.py` | The sync script. Installed to `/usr/local/bin` |
| `systemd/` | The sync's service and timer |
| `docs/playbook.md` | How to run a research project, and troubleshooting |
| `/var/lib/databench` | All data |
| `/var/backups/databench` | Backups |
