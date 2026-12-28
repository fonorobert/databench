# databench

A self-hosted research workbench: scrape sites with [Maxun](https://github.com/getmaxun/maxun), and work with the results in [Grist](https://github.com/gristlabs/grist-core). This repo installs both on one VM, puts a login in front of both so you can use them from anywhere and share Grist with friends, syncs them on a schedule, and keeps them up to date.

```
Maxun robot (scheduled) → maxun2grist.py (hourly) → Grist table → your formulas and notes
                                  ↑
                      Sync table in Grist (settings)

Browser → your reverse proxy or Cloudflare Tunnel → login (Authelia) → Grist, Maxun
```

## What you need

- A VM with Ubuntu LTS or Debian, used only for this. 4 cores, 8 GB RAM and 40 GB disk is a good start.
- Two domains, e.g. `grist.example.com` and `maxun.example.com`, with HTTPS from either your own reverse proxy or a Cloudflare Tunnel. Both tools only work through their domain, also at home.
- Free ports: 8484–8487.

## Quickstart

**1. Clone and run the setup.**

```bash
sudo apt install -y git
git clone https://github.com/fonorobert/databench
cd databench
./databench setup
```

It asks for the VM's address, the two domains, your email, and a few choices such as two-step login and where to keep data. Then it installs Docker if needed, generates the secrets, and starts everything. You can type your own password or let it generate one. **Save a generated password:** it appears only once.

**2. Point your domains at it,** in one of the two ways under [Making it reachable](#making-it-reachable).

**3. Paste two API keys.** The setup waits for them and shows where to find each one:

| Key | Where |
|---|---|
| Grist | Open Grist's domain → sign in → profile menu → Profile Settings → API Key → Create |
| Maxun | Open Maxun's domain → sign in → register an account in Maxun → API Key in the menu → generate |

It then creates the `Research hub` document with its `Sync` table, and turns on the hourly sync. To do this step later, press Enter at the prompt and run `databench connect` when you're ready.

**4. Set up your first sync,** as described next.

## Syncing something new

Keep `Research hub` for the `Sync` table, and make a separate Grist document for each project. Data you want to link with formulas has to be in the same document, so put several robots into one document if they belong together, each with its own table.

1. **In Maxun,** create a robot that captures a list, including each item's link as `url`. The recorder opens in a new tab, so allow pop-ups for Maxun's domain in your browser first. Run the robot once, then schedule it.
2. **In Grist,** create a document for the project and copy its document ID from the document's settings.
3. **On the VM,** run `databench sync --robots` to see your robots' IDs.
4. **In `Research hub`,** add a row to `Sync`:

   | Column | What to enter | Example |
   |---|---|---|
   | `name` | Any label | `cars` |
   | `robot_id` | The robot's ID from step 3 | |
   | `target_doc` | The document's ID from step 2 | |
   | `target_table` | The table to fill, starting with a capital. Created if missing | `Listings_raw` |
   | `match_on` | The field that identifies an item, so later runs update its row instead of adding another. Separate several with commas | `url` |
   | `history` | Tick to log every changed value. Best done before the first sync | ✓ |
   | `enabled` | Tick to include it in the hourly sync | ✓ |

   Leave `list_name` and `mapping` empty unless the robot captures several lists, or you want to rename or drop fields. The sync fills in the remaining columns.
5. **On the VM,** preview it, then sync:

   ```bash
   databench sync --only cars --dry-run
   databench sync --only cars
   ```

From then on, each new run is picked up within the hour. The `status` column shows how the last sync went. To pause a sync, untick `enabled`.

In the new table, don't edit the scraped columns, as the next sync overwrites them. Columns you add yourself are left alone.

The [playbook](docs/playbook.md) goes through a whole project: cleaning up values, linking other sources, using the history, and what to do when a sync fails.

## Making it reachable

| Site | Port on the VM |
|---|---|
| Grist | 8484 |
| Maxun | 8486 |

Every request to these ports has to pass the login first. The other two ports only answer on the VM itself.

**With your own reverse proxy:** send each domain to its port, with websockets on. For example:

```
# Caddy
grist.example.com {
	reverse_proxy 192.168.1.50:8484
}
maxun.example.com {
	reverse_proxy 192.168.1.50:8486
}
```

```nginx
# nginx, inside the server block that has your certificate. Use 8486 for Maxun
location / {
    proxy_pass http://192.168.1.50:8484;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header X-Forwarded-For $remote_addr;
    client_max_body_size 100m;
}
```

**With a Cloudflare Tunnel:** create a tunnel in Cloudflare's Zero Trust dashboard and copy its token. Add your domains to it as public hostnames, with the services `http://gateway:8484` for Grist and `http://gateway:8486` for Maxun. The setup asks for the token; to add it later, put it in `.env` as `CLOUDFLARE_TUNNEL_TOKEN` and run `databench setup`. To stop using the tunnel, remove the token and run the setup again.

**To keep Maxun at home,** leave it out of the tunnel, or have your proxy accept it only from your own network. It then still needs its domain and HTTPS there.

Between your proxy and the VM, traffic is plain HTTP. If you don't trust that part of the network, only let the proxy reach ports 8484 and 8486.

`databench connect` tells you whether both domains work.

## Sharing Grist with friends

```bash
databench user add friend@example.com Their Name
```

It asks for a password, or generates one if you press Enter. Pass it on, then share a document or workspace with the same email address in Grist. Friends see only what you share with them, and can create documents of their own. They can't open Maxun, which only lets in the email you gave at setup.

| Command | What it does |
|---|---|
| `databench user list` | Shows who can sign in |
| `databench user password EMAIL` | Sets a new password |
| `databench user remove EMAIL` | Blocks someone at once. Their documents stay |
| `databench user code` | Shows the last login code, if you haven't set up email |

- **Two-step login:** the setup asks for this. To change it later, set `LOGIN_POLICY` to `two_factor` or `one_factor` in `.env` and run `databench setup`. Everyone adds an authenticator app at their next sign-in, which needs a one-time code.
- **Email:** with the `SMTP_*` settings in `.env`, those codes go out by email and people can reset their own password. Without them, you read out the code from `databench user code`.
- After an update of the login, a restart of the VM, or a new password, everyone has to sign in again.
- The APIs aren't reachable from outside, as every request needs a signed-in browser. On the VM itself they're at `http://localhost:8485` for Grist and `http://localhost:8487` for Maxun.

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

Restarting services interrupts running robots, so run `setup`, `update`, `upgrade` and `backup` between scrapes. The nightly backup waits for running robots, for up to an hour.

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

A backup runs every night at 03:40, and whenever you run `databench backup`. It stops Grist and Maxun for a moment and writes a file to the backup folder, by default `/var/backups/databench`. The newest seven are kept. To change this, set `BACKUP_SCHEDULE` and `BACKUP_KEEP` in `.env`. If that's on the same disk as the data, copy them elsewhere too. **Each file contains your secrets and API keys.**

To move, run `./databench setup` on the new VM, press Enter at the API key prompt, then run `databench restore FILE`. The new VM keeps its own address and domains.

## What's where

| Path | Contents |
|---|---|
| `databench` | The management script. If you move the cloned folder, run `./databench setup` again |
| `compose.yml` | All services: Grist, Maxun, the login and the tunnel |
| `gateway/` | Settings of the login (Authelia) and the gateway that enforces it (Caddy) |
| `.env` | Your settings and secrets. Never committed |
| `scripts/maxun2grist.py` | The sync script. Installed to `/usr/local/bin` |
| `systemd/` | Services and timers for the sync and the nightly backup |
| `docs/playbook.md` | How to run a research project, and troubleshooting |
| `/var/lib/databench` | All data, unless you chose another folder |
| `/var/backups/databench` | Backups, unless you chose another folder |
