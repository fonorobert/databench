# databench

A self-hosted research workbench: scrape websites with a browser that runs on your own server, and work with the results in [Grist](https://github.com/gristlabs/grist-core). This repo installs both on one VM, puts a login in front of them so you can use them from any device, including an iPad, and share Grist with friends. It also loads what you scrape into Grist, and keeps everything up to date.

```
Web browser with Web Scraper → CSV → scrape2grist.py (every 5 minutes) → Grist table → your formulas and notes
                                              ↑
                                  Sync table in Grist (settings)

Your device → your reverse proxy or Cloudflare Tunnel → login (Authelia) → Grist, web browser
```

The web browser is [Chromium in a container](https://docs.linuxserver.io/images/docker-chromium/), shown as a web page, with the free [Web Scraper](https://webscraper.io/web-scraper-extension) extension already installed. Scrapes keep running on the VM after you close the page.

## What you need

- A VM with Ubuntu LTS or Debian, used only for this. 2 cores, 4 GB RAM and 30 GB disk is a good start.
- Two domains, e.g. `grist.example.com` and `browser.example.com`, with HTTPS from either your own reverse proxy or a Cloudflare Tunnel. Both only work through their domain, also at home.
- Free ports: 8484–8486.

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

**3. Paste your Grist API key.** The setup waits for it. To get it, open Grist's domain and sign in, then go to profile menu → Profile Settings → API Key → Create.

It then creates the `Research hub` document with its `Sync` table, and turns on the sync. To do this step later, press Enter at the prompt and run `databench connect` when you're ready.

**4. Scrape something,** as described next.

## Scraping something new

Keep `Research hub` for the `Sync` table, and make a separate Grist document for each project. Data you want to link with formulas has to be in the same document, each source in its own table.

1. **Open the browser's domain** and go to the site you want to scrape. Check that its terms allow scraping.
2. **Tap the Web Scraper icon** at the top right, then **Advanced** → **Create**. Ignore the AI Wizard, even if it shows an error. Give the sitemap a short name such as `cars`, as this also names the file. A "sitemap" is Web Scraper's word for a scraping project.
3. **Choose what to follow and what to collect:**
   - To go through pages, tap the link button, tap two of the links so it finds the rest, then **Done selecting**. Tap the number next to the new link to go one level deeper.
   - To collect a value, tap the text button, tap the value, then **Done selecting**. Rename it to something simple such as `price`.
4. **Tap Scrape → Start scraping.** You can close the page and come back later.
5. **Tap CSV** when it's done. The file stays on the VM, where the sync finds it.
6. **In Grist,** create a document for the project and copy its document ID from the document's settings. Then add a row to `Sync` in `Research hub`:

   | Column | What to enter | Example |
   |---|---|---|
   | `name` | Any label | `cars` |
   | `sitemap` | The sitemap's name in Web Scraper | `cars` |
   | `target_doc` | The document's ID | |
   | `target_table` | The table to fill, starting with a capital. Created if missing | `Listings_raw` |
   | `match_on` | The field that identifies an item, so later scrapes update its row instead of adding another. The item's link is best: for a link named `model`, that's `model-href`. Separate several with commas | `model-href` |
   | `history` | Tick to log every changed value. Best done before the first sync | ✓ |
   | `enabled` | Tick to turn it on | ✓ |

   Leave `mapping` empty unless you want to rename or drop fields. The sync fills in the remaining columns.

The rows appear in Grist within five minutes, and `status` shows how it went. To get newer data, scrape again and tap **CSV** again.

In the new table, don't edit the scraped columns, as the next sync overwrites them. Columns you add yourself are left alone.

The [playbook](docs/playbook.md) goes through a whole project: following links several levels deep, cleaning up values, linking other sources, using the history, and what to do when something fails.

### Using it from an iPad or iPhone

- **The tab on the left edge** opens a panel with extra keys, the clipboard, and **Files**, where you can download your CSV files to the device.
- **The button at the bottom right** opens the on-screen keyboard.
- The picture is sent as images, as an iPad got stuck on video. This can use over 1 MB a second while the page changes, so mind mobile data.
- On an iPhone, hold it sideways. It's fine for starting or checking a scrape, but tight for setting one up.

## Coming from the version with Maxun

Earlier versions scraped with Maxun. `databench update` replaces it: the web browser takes over Maxun's domain and port, so your proxy or tunnel can stay as it is. Your Grist documents, accounts and tables stay too.

- Robots can't be converted. Build a sitemap for each, then fill in the new `sitemap` column of its `Sync` row. Until then, untick `enabled`.
- Maxun's data stays on disk in the `postgres` and `minio` folders, but not in new backups. Delete them once you're sure you don't need them.

## Making it reachable

| Site | Port on the VM |
|---|---|
| Grist | 8484 |
| Web browser | 8486 |

Every request to these ports has to pass the login first. Port 8485 only answers on the VM itself.

**With your own reverse proxy:** send each domain to its port, with websockets on. For example:

```
# Caddy
grist.example.com {
	reverse_proxy 192.168.1.50:8484
}
browser.example.com {
	reverse_proxy 192.168.1.50:8486
}
```

```nginx
# nginx, inside the server block that has your certificate. Use 8486 for the browser
location / {
    proxy_pass http://192.168.1.50:8484;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_set_header X-Forwarded-For $remote_addr;
    client_max_body_size 100m;
}
```

**With a Cloudflare Tunnel:** create a tunnel in Cloudflare's Zero Trust dashboard and copy its token. Add your domains to it as public hostnames, with the services `http://gateway:8484` for Grist and `http://gateway:8486` for the browser. The setup asks for the token; to add it later, put it in `.env` as `CLOUDFLARE_TUNNEL_TOKEN` and run `databench setup`. To stop using the tunnel, remove the token and run the setup again.

**To keep the web browser at home,** leave it out of the tunnel, or have your proxy accept it only from your own network. It then still needs its domain and HTTPS there.

Between your proxy and the VM, traffic is plain HTTP. If you don't trust that part of the network, only let the proxy reach ports 8484 and 8486.

`databench connect` tells you whether both domains work.

## Staying safe

- **Anyone who can open the web browser can use it as you,** including sites you're signed in to there. That's why only your account can open it. Turn on two-step login if it's reachable from the internet.
- **It can reach your home network,** like any device there, but not Grist's data or the login. Its own protection against malicious pages is weaker than on a normal computer, so only open sites you'd scrape, and don't use it for banking or email.
- **Web Scraper's AI Wizard starts by itself when you open the extension,** and tries to read the page you're on. It's an online service, so expect that page to go to Web Scraper's makers. Don't open the extension on a page with private information. The steps in this guide use the Advanced tab instead.

## Sharing Grist with friends

```bash
databench user add friend@example.com Their Name
```

It asks for a password, or generates one if you press Enter. Pass it on, then share a document or workspace with the same email address in Grist. Friends see only what you share with them, and can create documents of their own. They can't open the web browser, which only lets in the email you gave at setup.

| Command | What it does |
|---|---|
| `databench user list` | Shows who can sign in |
| `databench user password EMAIL` | Sets a new password |
| `databench user remove EMAIL` | Blocks someone at once. Their documents stay |
| `databench user code` | Shows the last login code, if you haven't set up email |

- **Two-step login:** the setup asks for this. To change it later, set `LOGIN_POLICY` to `two_factor` or `one_factor` in `.env` and run `databench setup`. Everyone adds an authenticator app at their next sign-in, which needs a one-time code.
- **Email:** with the `SMTP_*` settings in `.env`, those codes go out by email and people can reset their own password. Without them, you read out the code from `databench user code`.
- After an update of the login, a restart of the VM, or a new password, everyone has to sign in again.
- Grist's API isn't reachable from outside, as every request needs a signed-in browser. On the VM itself it's at `http://localhost:8485`.

## Commands

After the setup, `databench` works from any folder.

| Command | What it does |
|---|---|
| `databench status` | Shows services, versions and the last sync |
| `databench sync` | Syncs now. Takes the options of `scrape2grist.py`: `--only cars --dry-run` previews one, `--files` lists the downloaded files |
| `databench setup` | Applies changes to `.env`, and repairs whatever is missing |
| `databench connect` | Checks the API key and asks for a new one if needed |
| `databench stop [part]` | Stops everything, or only `grist` or `scraper` |
| `databench start [part]` | Starts it again, or brings back a part you uninstalled |
| `databench uninstall [part]` | Removes everything, or one part, see [below](#stopping-and-uninstalling) |
| `databench user ...` | Manages who can sign in to Grist, see above |
| `databench update` | Pulls this repo and applies it |
| `databench upgrade` | Backs up, then updates Grist, the browser and the login |
| `databench backup` | Saves all data, settings and secrets to one file |
| `databench restore FILE` | Puts a backup back |
| `databench logs [service]` | Follows the logs. `databench logs sync` shows the sync's |
| `databench compose ...` | Runs any `docker compose` command on this setup |

Restarting the browser stops a running scrape, so run `stop`, `update`, `upgrade` and `restore` between scrapes. A backup only pauses it for a moment.

## Stopping and uninstalling

Both work for the whole setup, or for one part: `grist`, or `scraper` for the web browser.

```bash
databench stop scraper        # the web browser stops, Grist keeps running
databench start scraper
databench uninstall scraper
```

**What you stop stays stopped** until you start it, also after an update or a restart of the VM. While Grist is stopped, nothing is synced. While everything is stopped, there are no nightly backups either.

**Uninstalling asks first, and keeps your data unless you type `delete`.** `databench start scraper` installs that part again and finds the data you kept.

| | One part | Everything |
|---|---|---|
| Program and its download | Removed | Removed |
| Login | Stays for the other part | Removed |
| Sync and nightly backup | Sync is turned off | Removed |
| Data | Your choice | Your choice |
| Backups, `.env`, this folder, Docker | Stay | Stay |

To install everything again, run `./databench setup` in this folder. If you kept the data, keep `.env` too, as it has the secrets that belong to it.

In a script, add `--yes` to skip the questions. This keeps the data, unless you also add `--delete-data`.

## Changing settings

Edit `.env` in the repo folder, then run `databench setup`. [`.env.example`](.env.example) describes every setting, including the sync and backup schedules.

For anything `.env` doesn't cover, create a `compose.override.yml`. It's loaded automatically, and git ignores it.

## Updating

There are two separate updates:

- **`databench update`** brings improvements from this repo: scripts, timers, default settings. Your `.env` stays, and settings added since then are filled in. Grist and the browser keep their versions.
- **`databench upgrade`** brings new versions of Grist, the web browser and the login. Run it about once a month, as an outdated browser is less safe. The Web Scraper extension updates by itself.

To stay on one version, set its tag in `.env`, e.g. `GRIST_TAG=1.7.23`.

**If an upgrade goes wrong,** run the `databench restore` command it printed. This brings back the old data and the old versions, and pins those versions in `.env`. Remove the `*_TAG` lines there when you want to upgrade again.

A restore keeps the data it replaced in a `before-restore-<time>` folder inside the data folder. Delete that folder once you no longer need it.

## Backups and moving to a new VM

A backup runs every night at 03:40, and whenever you run `databench backup`. It stops Grist and pauses the browser for a moment and writes a file to the backup folder, by default `/var/backups/databench`. The newest seven are kept. To change this, set `BACKUP_SCHEDULE` and `BACKUP_KEEP` in `.env`. If that's on the same disk as the data, copy them elsewhere too. **Each file contains your secrets and API keys.**

To move, run `./databench setup` on the new VM, press Enter at the API key prompt, then run `databench restore FILE`. The new VM keeps its own address and domains.

## What's where

| Path | Contents |
|---|---|
| `databench` | The management script. If you move the cloned folder, run `./databench setup` again |
| `compose.yml` | All services: Grist, the web browser, the login and the tunnel |
| `gateway/` | Settings of the login (Authelia) and the gateway that enforces it (Caddy) |
| `.env` | Your settings and secrets. Never committed |
| `web-browser/` | Settings of the web browser, including the extension it installs |
| `scripts/scrape2grist.py` | The sync script. Installed to `/usr/local/bin` |
| `systemd/` | Services and timers for the sync and the nightly backup |
| `docs/playbook.md` | How to run a research project, and troubleshooting |
| `/var/lib/databench` | All data, unless you chose another folder |
| `/var/backups/databench` | Backups, unless you chose another folder |
