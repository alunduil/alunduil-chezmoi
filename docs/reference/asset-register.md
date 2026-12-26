# Asset register

Lists the workstation for threat modeling: zones, principals, trust
boundaries, assets, entry points, external dependencies, and
credentials. The workstation is A-06, `penguin`, in the
[infrastructure asset register](https://github.com/alunduil/alunduil-infrastructure/blob/main/docs/reference/asset-register.md),
which covers the rest of the estate.

Verified 2026-12-26.

## Scope

Follows the enumeration [OWASP's threat modeling
process](https://community.owasp.org/Threat_Modeling_Process) asks for.

Every ID defined here starts with `W`. An ID without it, such as T-3 or
D-09, belongs to the infrastructure register.

Out of scope:

- Anything the infrastructure register owns. This page cites its ID.
- Software this repository doesn't install, such as browsers and Podman.
- ChromeOS itself, beyond what it can reach in the container.
- Repositories cloned onto the host, and what their own tools fetch.
- Secret values and their storage paths.

An `Unverified` field was out of reach of both the repository and a
live query at the verification date.

## Zones

Network positions with a path to the host, beyond T-1 to T-3.

| ID | Name | Who is in it |
| --- | --- | --- |
| WT-1 | ChromeOS | The Chromebook that runs the container |
| WT-2 | Docker network | Containers that WA-15 runs |

T-3 reaches the host through WE-02, and through WE-01 if WA-14 stops blocking
inbound connections. Its policy lets every
device connect to every other (alunduil/alunduil-infrastructure#515), and two
people's accounts own devices in it.

No Transmission Control Protocol (TCP) port listens beyond loopback. WE-02
listens on every interface, including a public IPv6 address. `Unverified`:
whether ChromeOS lets T-1 or T-2 reach it.

## Principals

Identities that act on the host.

| ID | Name | Identity | Invoked from |
| --- | --- | --- | --- |
| WP-1 | Operator | P-1, as the user account | A terminal or desktop app |
| WP-2 | Claude session | The user account, driven by a model | WP-1, then WE-05 |
| WP-3 | User service | The user account, with nobody present | systemd user units |
| WP-4 | System service | root | systemd system units |
| WP-5 | Container session | The user of a development container | WA-06 |
| WP-6 | ChromeOS | The container's host | WT-1 |

WP-1, WP-2, and WP-3 are the same Linux user. A file or socket one can
open, all three can.

## Trust boundaries

Privilege changes inside the host.

| ID | Boundary | Separates |
| --- | --- | --- |
| WB-1 | Crostini container | The host from WT-1 |
| WB-2 | root | WP-4 from the user account |
| WB-3 | 1Password authorization | The vault in WA-02 from the user account |
| WB-4 | Development container | WP-5 from the user account |
| WB-5 | Claude Code permissions | WP-2 from the rest of the user account |

What each one enforces:

| ID | Enforced by | Crossed without a prompt by |
| --- | --- | --- |
| WB-1 | ChromeOS | WP-6, which controls the container |
| WB-2 | Nothing: `sudo` asks for no password | Any process of the user account |
| WB-3 | A dialog in WA-02 | A terminal session already authorized |
| WB-4 | Docker | Writes to the two mounts WA-06 lists |
| WB-5 | Permission rules and WE-04 | A command the rules allow |

- WB-2: the user account is also in the `docker` group, which grants root
  through WA-15.
- WB-3: 1Password authorizes a [terminal
  session](https://www.1password.dev/cli/app-integration-security/) and its
  child processes. The authorization expires after 10 idle minutes, and after
  12 hours at most.
- WB-5: there is no operating system sandbox, so a command that runs has the
  user account's full reach.

## Assets

What this repository installs or configures. `Runs as` names the
principal. `Exposed to` lists paths from outside the user account.

### WA-01: Home and system apply

- Description: `chezmoi apply`. Writes the home layer, reads secrets from WA-02, and runs the
  bootstrap passes. One pass runs an Ansible playbook as root
- Runs as: WP-1, and WP-4 for the playbook
- Exposed to: WE-06, WE-07

### WA-02: 1Password app

- Description: holds a local copy of the vault, and releases secrets to the
  `op` command-line tool across WB-3. `op` reaches every vault in the account,
  not only the one this repository names
- Runs as: WP-1, or WP-3 when its service starts it
- Exposed to: no path from outside

### WA-03: Signing agent

- Description: OpenSSH agent that holds WC-02 in memory for eight hours after `ssh-load` reads it
  from WA-02. Any process of the user account can sign with it until then
- Runs as: WP-3
- Exposed to: no path from outside

### WA-04: Claude Code

- Description: interactive sessions, with the hooks in WE-04, a status line,
  and the servers under [Model Context Protocol
  servers](#model-context-protocol-servers). Updates itself
- Runs as: WP-2
- Exposed to: WE-05 and WE-08. Each session also listens on a random loopback
  port. What that port accepts is `Unverified`

### WA-05: TrueNAS server for Claude Code

- Description: local process that each Claude Code session starts, which
  calls A-01's API through WA-14's proxy. It doesn't verify A-01's
  certificate (#1151)
- Runs as: WP-2
- Exposed to: no path from outside

### WA-06: Development container sessions

- Description: opt-in Claude Code sessions inside a repository's development
  container. The container mounts the worktree and its clone's Git directory,
  both writable. It receives WC-12 and no other credential from this host
- Runs as: WP-5
- Exposed to: WE-05

### WA-07: Zellij

- Description: terminal multiplexer. Its status bar plugin runs scripts that
  call GitHub every 60 seconds in each pair tab. A hook script picks the command
  to restore in each pane
- Runs as: WP-1
- Exposed to: no path from outside

### WA-08: Alloy

- Description: ships host metrics, the systemd journal, and Zellij logs to
  A-11. Its web interface listens on loopback port 12345 without a sign-in
- Runs as: WP-3
- Exposed to: no path from outside, unless WE-01 opens

### WA-09: Process count sampler

- Description: timer that writes the user slice's process count for WA-08
  every minute. It fails on this host (#1486)
- Runs as: WP-3
- Exposed to: no path from outside

### WA-10: Branch and worktree pruning

- Description: `git-worktree-poi` hourly and `git-poi-all` weekly. Both ask
  GitHub for pull request state, then delete branches, worktrees, and
  development containers. Untracked files from a deleted worktree, ignored ones
  included, stay in a trash directory for 14 days
- Runs as: WP-3
- Exposed to: no path from outside

### WA-11: Cache and temporary file cleanup

- Description: `dev-cache-gc` daily, and the systemd cleaners for the user's
  caches, downloads, and trash, and for `/tmp`
- Runs as: WP-3, and WP-4 for `/tmp`
- Exposed to: no path from outside

### WA-12: Home Assistant configuration mount

- Description: read-only SSH mount of A-02's configuration, started by hand
- Runs as: WP-3
- Exposed to: no path from outside

### WA-13: Shell and developer tools

- Description: interactive shells and the tools they start. Each interactive
  shell exports WC-04, WC-08, and WC-09, so everything started from it
  inherits all three
- Runs as: WP-1
- Exposed to: no path from outside

### WA-14: Tailscale

- Description: joins the host to T-3. It runs without a network device, so
  programs reach T-3 through its SOCKS proxy on loopback port 1055. The proxy
  also reaches T-2, through A-01's subnet route. Tailscale SSH and serve are
  off
- Runs as: WP-4
- Exposed to: T-3, via WE-02

### WA-15: Docker

- Description: runs development containers. A daily timer removes unused
  images and orphaned containers
- Runs as: WP-4
- Exposed to: WT-2

### WA-16: Unattended upgrades

- Description: installs package updates daily and restarts the affected
  services
- Runs as: WP-4
- Exposed to: WE-07

### WA-17: Activity recorder

- Description: sysstat samples system activity every minute and keeps 28 days
- Runs as: WP-4
- Exposed to: no path from outside

### WA-18: Desktop apps

- Description: VS Code, Signal Desktop, and Keybase, each with its own login
- Runs as: WP-1
- Exposed to: WE-09

### WA-19: Apply clone

- Description: the copy of this repository that WA-01 reads. Public,
  including WC-04 in encrypted form
- Exposed to: WE-06

### WA-20: Service token files

- Description: one file per service token that WA-01 deploys, unencrypted and
  readable by the user account
- Exposed to: no path from outside

### WA-21: Claude Code state

- Description: settings, hooks, skills, the server registry, logins,
  transcripts, and memory. The registry and logins are plain text,
  readable by the user account
- Exposed to: no path from outside

### WA-22: Clones and worktrees

- Description: every repository checked out on the host, including Git hooks
  and uncommitted work
- Exposed to: WE-05, and WP-5 for a worktree in WA-06

### WA-23: Keyring

- Description: the desktop Secret Service. Holds WC-06, and whatever WA-18
  stores there. Encrypted at rest. The strength of its password is
  `Unverified`
- Exposed to: no path from outside

### WA-24: Tool logins

- Description: files that `gcloud`, `gcx`, Keybase, and Signal Desktop write
  at login. Readable by the user account
- Exposed to: no path from outside

### WA-25: Local telemetry

- Description: the journal, Zellij logs, sysstat records, and WA-08's
  unsent data. The journal records which command asked for WC-02
- Exposed to: no path from outside

### WA-26: ChromeOS shares

- Description: folders ChromeOS mounts into the container. At the
  verification date that was the operator's Google Drive, writable by the
  user account. Beets expects a media share here too
- Exposed to: WE-10

## Entry points

Interfaces where data or code arrives.

| ID | Interface | Asset | Reachable from |
| --- | --- | --- | --- |
| WE-01 | Every loopback TCP port, forwarded by WA-14 | WA-04, WA-08, WA-14 | Closed. T-3 if WA-14's setting changes |
| WE-02 | WireGuard on 41641, and Tailscale's peer interface | WA-14 | T-3. T-1 and T-2 are `Unverified` |
| WE-03 | ChromeOS terminal, Files, and app launcher | The user account | WT-1 |
| WE-04 | Claude Code hooks | WA-04 | WP-2 |
| WE-05 | Content a Claude session reads | WA-04, WA-06 | T-1 |
| WE-06 | `main` of this repository | WA-01 | A-09 |
| WE-07 | Package updates and installers | WA-01, WA-16 | T-1 |
| WE-08 | Claude Code Remote Control | WA-04 | Holders of the claude.ai account |
| WE-09 | Messages, files, and editor extensions | WA-18 | T-1 |
| WE-10 | Files in shared folders | WA-26 | WT-1, D-02 |

### WE-01: Loopback ports

Without a network device, WA-14 forwards inbound T-3 connections to loopback,
so a program that listens only on `127.0.0.1` is reachable from T-3. The
`shields-up` setting blocks those connections, and `host-status` reports a
host without it.

On the verification date, A-02 could connect to WA-08's port and WA-14's
SOCKS proxy with the setting off, and to neither with it on. Tailscale's peer
interface in WE-02 still answered.

### WE-04: Claude Code hooks

Each hook reads the tool call as JSON, and runs as the user account.

| Hook | Runs | Effect |
| --- | --- | --- |
| `pr-draft-guard` | Before a pull request tool | Blocks a pull request that isn't a draft |
| `git-global-options-guard` | Before a `git` command | Applies the permission rules despite global options |
| `worktree-guard` | Before a shell command | Blocks `git worktree add` |
| `hook-edit-guard` | After a file edit | Runs the pre-commit hooks of the edited file's repository |

`hook-edit-guard` runs whatever that repository's hook configuration
names.

### WE-05: Content a session reads

Web pages, issues and pull requests, files in WA-22, and results from the
servers below. A third party can write to any of them, and WB-5 is what
limits a session that follows instructions it finds there.

### WE-06: This repository

WP-1 pulls and applies `main`. The apply runs the bootstrap passes, one as
root, so whoever can merge to `main` decides what they do.

### WE-07: Packages and installers

[Package sources](#package-sources) lists each one, and which install
with nobody present.

### WE-08: Remotely driven sessions

Claude Code's Remote Control lets the claude.ai site or mobile app drive a
session on this host. `Unverified`: whether sessions turn it on by default.

## External dependencies

Third parties the host relies on, and what leaves for each. An ID without
the `W` is the infrastructure register's entry for the same service.

| ID | Service | What leaves |
| --- | --- | --- |
| WD-01 | 1Password | Encrypted vault changes |
| WD-02 | Anthropic | Prompts, file contents, tool results, and usage metrics |
| WD-03 | Datadog | Claude Code's metrics and error reports |
| WD-04 | Context7 | Documentation queries |
| WD-05 | Codecov | Coverage queries |
| WD-06 | Signal | Messages |
| WD-07 | Keybase | Messages and files |
| WD-08 | Readwise | Queries from its command-line tool |
| WD-22 | MusicBrainz and the other services beets queries | Album and track lookups, audio fingerprints |
| WD-23 | Microsoft | VS Code's extension requests and telemetry (`Unverified`) |
| D-02 | Google Drive | Files written to WA-26 |
| D-04 | UptimeRobot | Monitor queries and changes |
| D-07 | Google Cloud | Terraform state and secret reads, run by hand |
| D-08 | Cloudflare | Analytics and documentation queries |
| D-09 | GitHub | Commits, pull requests, and queries |
| D-10 | Tailscale | Node key and addresses |
| D-11 | Grafana Cloud | WA-08's telemetry, and `gcx` queries |

WD-02 also receives the hostname of each page a session fetches. It relays
queries to the services connected to the claude.ai account, such as
Gmail, Google Drive, Notion, Todoist, and Readwise.

Claude Code's documentation describes [what reaches
WD-03](https://code.claude.com/docs/en/data-usage) and [its
hosts](https://code.claude.com/docs/en/network-config). Whether this account sends error reports is
`Unverified`.

### Model Context Protocol servers

The servers that WA-01 registers with WA-04.

| Server | Runs at | Credential |
| --- | --- | --- |
| `github` | D-09 | WC-05 |
| `truenas` | WA-05 | WC-07 |
| `uptimerobot` | D-04 | WC-08 |
| `cloudflare-dns-analytics`, `cloudflare-graphql` | D-08 | WC-13 |
| `cloudflare-docs` | D-08 | None |
| `context7` | WD-04 | None |

### Package sources

| ID | Source | Installs | Checked by | Unattended |
| --- | --- | --- | --- | --- |
| WD-09 | Debian | System packages | apt signature | Yes |
| WD-10 | GitHub, HashiCorp, Adoptium, Tailscale, Docker apt | One product each | apt signature | Yes |
| WD-11 | Signal and Microsoft apt | One product each | apt signature | Yes |
| WD-12 | Keybase apt, over plain HTTP | Keybase | apt signature | Yes |
| WD-13 | 1Password and Google Cloud apt | One product each | apt signature | No |
| WD-14 | ChromeOS apt | Guest tools | apt signature | No |
| WD-15 | GitHub, Node.js, and Haskell downloads | Pinned tools | Lockfile checksum | No |
| WD-16 | npm and PyPI | Pinned tools | Lockfile | No |
| WD-17 | crates.io, and the Rust and GHC toolchain hosts | Compilers and one crate | `Unverified` | No |
| WD-18 | Ansible Galaxy | The Docker role | Version pin | No |
| WD-19 | GitHub releases | The Zellij status bar plugin | Version pin | On first load |
| WD-20 | Anthropic's installer | Claude Code | `Unverified` | Yes |
| WD-21 | `mise.run` | The first mise on a new host | HTTPS alone | No |
| WD-24 | VS Code's extension marketplace | Editor extensions | `Unverified` | `Unverified` |

The first install of 1Password, VS Code, and Keybase downloads a
package file over HTTPS, before its apt source exists.

## Credentials

Every credential this repository deploys, or that a tool it installs holds.
Fields with a specific meaning:

- `Held in`: the asset that stores it on this host.
- `Unattended`: whether a process spends it with nobody present.
- `Source`: where it comes from. `1Password` means WA-01 reads it from the
  vault, and rotation is an edit there.

Nobody has compared this list with each provider's console, so a
credential issued to this host and missing here is possible.

### WC-01: 1Password account

- Kind: account password and Secret Key
- Scope: every vault in the account, so every credential whose source is
  1Password
- Held in: the password nowhere, the Secret Key in WA-02
- Consumer: WA-02
- Unattended: no
- Source: the operator. [Recovering access](../how-to/recover-access.md)
  covers its loss

### WC-02: Signing and login key

- Kind: SSH key pair, Ed25519
- Scope: pushes to every repository the GitHub account can write, commit and
  tag signatures, and a shell on A-02
- Held in: WA-02, and WA-03 in memory
- Consumer: Git, `ssh`, and WA-12
- Unattended: only while WA-03 holds it
- Source: 1Password

### WC-03: Decryption key for age

- Kind: age identity
- Scope: decrypts WC-04, whose encrypted form is public
- Held in: a file readable by the user account
- Consumer: WA-01
- Unattended: no
- Source: the operator, by hand on a new host

### WC-04: Cloudflare token

- Kind: Cloudflare API token
- Scope: `Unverified`
- Held in: WA-19 encrypted, WA-20
- Consumer: none in this repository. WA-13 exports it
- Unattended: no
- Source: the operator, encrypted with WC-03

### WC-05: GitHub token for Claude Code

- Kind: GitHub fine-grained personal access token
- Scope: the `alunduil` account's repositories, not its organizations'.
  Its permissions are `Unverified`
- Held in: WA-20, WA-21
- Consumer: WA-04
- Unattended: no
- Source: 1Password

### WC-06: GitHub command-line login

- Kind: GitHub OAuth token
- Scope: `repo`, `project`, `read:org`, and `gist`, on every repository the
  account can reach
- Held in: WA-23
- Consumer: `gh`, for WP-1 and WP-2, WA-07, and WA-10
- Unattended: yes, by WA-07 every minute and WA-10 every hour
- Source: `gh auth login`

### WC-07: TrueNAS key for Claude Code

- Kind: TrueNAS API key, separate from C-36
- Scope: its owner's privileges on A-01, which are `Unverified`
- Held in: WA-20, WA-21
- Consumer: WA-05
- Unattended: no
- Source: 1Password

### WC-08: UptimeRobot token

- Kind: UptimeRobot API key
- Scope: `Unverified`
- Held in: WA-20, WA-21
- Consumer: WA-04, and the `uptimerobot` tool in WA-13
- Unattended: no
- Source: 1Password

### WC-09: Codecov token

- Kind: Codecov API token, separate from C-33
- Scope: `Unverified`
- Held in: WA-20
- Consumer: `codecov-api` in WA-13
- Unattended: no
- Source: 1Password

### WC-10: Grafana Cloud push token

- Kind: Grafana Cloud access-policy token
- Scope: pushes metrics and logs to A-11. Any wider scope is `Unverified`
- Held in: WA-20
- Consumer: WA-08
- Unattended: yes
- Source: 1Password

### WC-11: Claude Code login

- Kind: OAuth access and refresh tokens
- Scope: the claude.ai subscription, and the services connected to that
  account
- Held in: WA-21
- Consumer: WA-04
- Unattended: no
- Source: `claude` login

### WC-12: Long-lived Claude token

- Kind: OAuth token that lasts one year
- Scope: the claude.ai subscription, without its connected services
- Held in: WA-20
- Consumer: WA-06
- Unattended: no
- Source: 1Password, from `claude setup-token`.
  [Rotating the Claude token](../how-to/rotate-the-claude-token.md)

### WC-13: Cloudflare server logins

- Kind: two OAuth grants, one per server
- Scope: `Unverified`
- Held in: WA-21
- Consumer: WA-04
- Unattended: no
- Source: a browser sign-in on first use

### WC-14: Tailscale node key

- Kind: WireGuard key, which expires on 2027-04-22
- Scope: the host's identity in T-3
- Held in: WA-14's state, readable by root
- Consumer: WA-14
- Unattended: yes
- Source: `tailscale up`

### WC-15: Grafana login

- Kind: OAuth grants for A-11, a second stack named `dungeonstudio`, and the
  Grafana Cloud account
- Scope: the account grant can create stacks and push metrics, logs, and
  traces. The stack grants act as the operator
- Held in: WA-24
- Consumer: `gcx`, for WP-1 and WP-2
- Unattended: no
- Source: `gcx login`

### WC-16: Google Cloud login

- Kind: user login and application default credentials
- Scope: the operator's access to A-07, including its Secret Manager secrets
- Held in: WA-24
- Consumer: `gcloud`, and Terraform run by hand for the infrastructure
  repository
- Unattended: no
- Source: `gcloud` login

### WC-17: Keybase device key

- Kind: device key pair
- Scope: the Keybase account
- Held in: WA-24
- Consumer: Keybase
- Unattended: no
- Source: `keybase login`

### WC-18: Signal device link

- Kind: linked device registration
- Scope: the Signal account's messages
- Held in: WA-24, with its database key possibly in WA-23 (`Unverified`)
- Consumer: Signal Desktop
- Unattended: no
- Source: linking from the operator's phone

### WC-19: Editor logins

- Kind: `Unverified`
- Scope: `Unverified`
- Held in: WA-23
- Consumer: VS Code
- Unattended: no
- Source: signing in from the editor

### WC-20: Readwise login

- Kind: Readwise access token
- Scope: the Readwise account
- Held in: nowhere at the verification date, because the tool wasn't logged in
- Consumer: `readwise`
- Unattended: no
- Source: `readwise login`

### WC-21: OpenPGP key

- Kind: 4096-bit RSA private key from 2021
- Scope: signatures and decryption as the operator
- Held in: the user account's GPG keyring, protected by a passphrase
- Consumer: none in this repository, which signs with WC-02
- Unattended: no
- Source: the operator

## Maintenance

Adding or removing an asset, entry point, dependency, or credential
updates this register in the same pull request, and the verification
date at the top changes with it. IDs aren't reused.
