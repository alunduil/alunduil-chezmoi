# Data flow

A `workstation` host's processes and stores, every flow between them and the
outside, including each Model Context Protocol (MCP) server a Claude Code
session calls, and the trust boundaries those flows cross. Out of scope:

- Cloud and home-network internals, which
  alunduil/alunduil-infrastructure#143 tracks. GitHub, Cloudflare, and the
  home network stay external entities here.
- The `ha-terminal` role, which deploys only the Claude Code
  configuration and a `.vimrc`.
- Command-line tools that keep their own login, and its store, WA-24:
  `gcx` (WC-15), `gcloud` (WC-16), and `readwise` (WC-20). Sessions under
  `4.0` also run `gcx`.
- beets and the services it queries, WD-22.
- The desktop apps, WA-18, and the ChromeOS shares, WA-26.
- Cleanup and activity recording: WA-11, WA-15's prune timer, and WA-17.
- Package registries and container images reached during development
  work.
- `gcx agent skills install` during apply.
- What crosses a tailnet tunnel.
- Installed software as a store. The diagrams show only where it comes
  from.

The tables under each level give every element's ID in the [asset
register](asset-register.md). The order of a secret read, a tool call, and a signature, and the
branches each can take, is in [Paths](data-flow-paths.md). Each
credential's scope, holder, and consumer is in the asset register's
[Credentials](asset-register.md#credentials).
[Architecture](../explanation/architecture.md) explains why the host has
this shape.

---

## Context

Seventeen external entities exchange data with the workstation.

```mermaid
flowchart LR
  user[Operator]
  onepassword[1Password]
  github[GitHub]
  anthropic[Anthropic]
  datadog[Datadog]
  cloudflare[Cloudflare]
  context7[Context7]
  uptimerobot[UptimeRobot]
  codecov[Codecov]
  grafana[Grafana Cloud]
  nabucasa[Nabu Casa]
  packages[Package sources]
  web[Web hosts]
  tailscale[Tailscale]
  truenas[TrueNAS]
  homeassistant[Home Assistant]
  peers[Tailnet peers]

  system(0 Workstation)

  user -->|account password and authorization| system
  user -->|prompt| system
  system -->|session output and status line| user
  system -->|session output| user
  user -->|shell command and login command| system
  system -->|command output| user
  user -->|decryption key| system
  system -->|status bar| user
  onepassword -->|vault change| system
  system -->|vault change| onepassword
  github -->|chezmoi source| system
  system -->|MCP health check| github
  github -->|health status| system
  system -->|authenticated repository query and write| github
  github -->|repository data| system
  system -->|authorization request| github
  github -->|gh OAuth token| system
  system -->|signed commit and authenticated query| github
  system -->|authenticated pull request query| github
  github -->|pull request state and rate limit| system
  github -->|pull request state| system
  system -->|authorization request| anthropic
  anthropic -->|Claude login| system
  anthropic -->|completion, tool call, and remote prompt| system
  system -->|prompt, file content, and tool result| anthropic
  system -->|connector query and fetched hostname| anthropic
  anthropic -->|connector result| system
  anthropic -->|completion and tool call| system
  system -->|metrics and error reports| datadog
  system -->|MCP health check| cloudflare
  cloudflare -->|health status| system
  system -->|authorization request| cloudflare
  cloudflare -->|OAuth grant| system
  system -->|analytics and documentation query| cloudflare
  cloudflare -->|analytics and documentation| system
  system -->|MCP health check| context7
  context7 -->|health status| system
  system -->|documentation query| context7
  context7 -->|library documentation| system
  system -->|MCP health check| uptimerobot
  uptimerobot -->|health status| system
  system -->|authenticated monitor query| uptimerobot
  uptimerobot -->|monitor and incident data| system
  system -->|authenticated coverage query| codecov
  codecov -->|coverage and test result data| system
  system -->|authenticated metrics and logs| grafana
  system -->|MCP health check| nabucasa
  nabucasa -->|health status| system
  system -->|authenticated Home Assistant tool call| nabucasa
  nabucasa -->|Home Assistant tool result| system
  system -->|package request| packages
  packages -->|package, pinned tool, and installer| system
  system -->|update check| packages
  packages -->|Claude Code release| system
  system -->|plugin request| packages
  packages -->|status bar plugin| system
  packages -->|package| system
  system -->|web request| web
  web -->|web page| system
  system -->|node public key and address| tailscale
  tailscale -->|peer keys and addresses| system
  system -->|authenticated storage query| truenas
  truenas -->|pool, app, and alert data| system
  system -->|remote command| homeassistant
  homeassistant -->|remote output| system
  system -->|file request| homeassistant
  homeassistant -->|Home Assistant file| system
  system -->|remote command to a tailnet host| peers
  peers -->|remote output| system
  peers -->|forwarded request| system
  system -->|forwarded response| peers
```

| Entity | Register ID |
| --- | --- |
| Operator | WP-1 |
| 1Password | WD-01 |
| GitHub | D-09 |
| Anthropic | WD-02 |
| Datadog | WD-03 |
| Cloudflare | D-08 |
| Context7 | WD-04 |
| UptimeRobot | D-04 |
| Codecov | WD-05 |
| Grafana Cloud | D-11 |
| Nabu Casa | D-01 |
| Package sources | WD-09 to WD-21 |
| Web hosts | Reached through WE-05 |
| Tailscale | D-10 |
| TrueNAS | A-01 |
| Home Assistant | A-02 |
| Peers on the tailnet | T-3 |

---

## Level 0

The workstation runs twelve processes over ten data stores, across these
trust boundaries:

- The workstation container, WB-1, which ChromeOS controls.
- The user account, which the operator controls. Processes `1.0` to
  `4.0` and `6.0` to `10.0` run as one Linux user, so a bootstrap pass and
  a model-driven session reach the same stores.
- root, WB-2. `sudo` asks for no password, so the user account controls
  it. `1.0` runs its Ansible playbook as root.
- 1Password authorization, WB-3, which the operator controls. `2.0` releases a secret only to a
  terminal session the operator has authorized.
- Claude Code permissions, WB-5, around `4.0`. The operator writes the
  rules. A command they allow runs with the user account's full reach.
- The development container, WB-4, around `5.0`, which Docker enforces.
  It mounts the worktree and receives one credential.
- Each external entity is its own boundary. The home network, T-2, holds
  TrueNAS and Home Assistant. The tailnet, T-3, lets every device connect
  to every other (alunduil/alunduil-infrastructure#515).

```mermaid
flowchart TB
  user[Operator]

  subgraph ws[Workstation container: ChromeOS]
    subgraph acct[User account: the operator]
      apply(1.0 Apply the home and system layer)
      signer(3.0 Load and use the SSH key)
      tools(6.0 Run shell and developer tools)
      zellij(7.0 Run Zellij and its status bar)
      prune(8.0 Prune branches and worktrees)
      mounts(9.0 Mount Home Assistant directories)
      ship(10.0 Ship host telemetry)

      clone[(D1 Apply clone)]
      ageKey[(D2 Decryption key)]
      tokens[(D3 Service token files)]
      claudeState[(D4 Claude Code state)]
      worktrees[(D5 Clones and worktrees)]
      keyring[(D6 Keyring)]
      telemetry[(D7 Local telemetry)]
      agentKey[(D8 Loaded SSH key)]

      subgraph opapp[1Password authorization: the operator]
        broker(2.0 Release 1Password secrets)
        vault[(D9 Vault copy)]
      end

      subgraph perms[Claude Code permissions: the operator's rules]
        session(4.0 Run a Claude Code session)
      end
    end

    subgraph container[Development container: Docker]
      devSession(5.0 Run a development container session)
    end

    subgraph rootside[root: the user account, through sudo]
      tailnetd(11.0 Serve the tailnet)
      upgrade(12.0 Install package updates)
      nodeState[(D10 Tailscale state)]
    end
  end

  onepassword[1Password]
  github[GitHub]
  anthropic[Anthropic]
  datadog[Datadog]
  cloudflare[Cloudflare]
  context7[Context7]
  uptimerobot[UptimeRobot]
  codecov[Codecov]
  grafana[Grafana Cloud]
  nabucasa[Nabu Casa]
  packages[Package sources]
  web[Web hosts]
  tailscale[Tailscale]

  subgraph home[Home network: the operator]
    truenas[TrueNAS]
    homeassistant[Home Assistant]
  end

  subgraph tailnet[Tailnet: two people's accounts]
    peers[Tailnet peers]
  end

  github -->|chezmoi source| apply
  apply -->|chezmoi source| clone
  clone -->|source template and encrypted token| apply
  ageKey -->|decryption key| apply
  apply -->|secret reference| broker
  broker -->|secret value| apply
  apply -->|service token| tokens
  tokens -->|service token| apply
  claudeState -->|current settings| apply
  apply -->|settings and server registration with tokens| claudeState
  apply -->|tailscaled settings| tailnetd
  apply -->|package request| packages
  packages -->|package, pinned tool, and installer| apply
  apply -->|MCP health check| github
  github -->|health status| apply
  apply -->|MCP health check| cloudflare
  cloudflare -->|health status| apply
  apply -->|MCP health check| context7
  context7 -->|health status| apply
  apply -->|MCP health check| uptimerobot
  uptimerobot -->|health status| apply
  apply -->|MCP health check| nabucasa
  nabucasa -->|health status| apply

  user -->|account password and authorization| broker
  onepassword -->|vault change| broker
  broker -->|vault change| onepassword
  broker -->|vault item| vault
  vault -->|vault item| broker

  signer -->|SSH key reference| broker
  broker -->|SSH key| signer
  signer -->|SSH key| agentKey
  agentKey -->|SSH key| signer
  signer -->|key request record| telemetry

  user -->|prompt| session
  session -->|session output and status line| user
  claudeState -->|settings, server registry, login, and memory| session
  session -->|transcript, memory, and refreshed login| claudeState
  worktrees -->|file content| session
  session -->|edited file| worktrees
  session -->|shell command| tools
  tools -->|command output| session
  session -->|authorization request| anthropic
  anthropic -->|Claude login| session
  anthropic -->|completion, tool call, and remote prompt| session
  session -->|prompt, file content, and tool result| anthropic
  session -->|connector query and fetched hostname| anthropic
  anthropic -->|connector result| session
  session -->|metrics and error reports| datadog
  session -->|web request| web
  web -->|web page| session
  session -->|update check| packages
  packages -->|Claude Code release| session
  session -->|authenticated repository query and write| github
  github -->|repository data| session
  session -->|authorization request| cloudflare
  cloudflare -->|OAuth grant| session
  session -->|analytics and documentation query| cloudflare
  cloudflare -->|analytics and documentation| session
  session -->|documentation query| context7
  context7 -->|library documentation| session
  session -->|authenticated monitor query| uptimerobot
  uptimerobot -->|monitor and incident data| session
  session -->|authenticated Home Assistant tool call| nabucasa
  nabucasa -->|Home Assistant tool result| session
  session -->|authenticated storage query| tailnetd
  tailnetd -->|pool, app, and alert data| session

  user -->|prompt| devSession
  devSession -->|session output| user
  tokens -->|long-lived Claude token| devSession
  worktrees -->|file content| devSession
  devSession -->|edited file and commit| worktrees
  devSession -->|prompt, file content, and tool result| anthropic
  anthropic -->|completion and tool call| devSession

  user -->|shell command and login command| tools
  tools -->|command output| user
  user -->|decryption key| tools
  tools -->|decryption key| ageKey
  tools -->|secret reference| broker
  broker -->|secret value| tools
  tokens -->|Codecov, UptimeRobot, and Cloudflare tokens| tools
  keyring -->|gh OAuth token| tools
  tools -->|gh OAuth token| keyring
  tools -->|authorization request| github
  github -->|gh OAuth token| tools
  worktrees -->|file content| tools
  tools -->|checked-out file| worktrees
  tools -->|signing request| signer
  signer -->|SSH signature| tools
  tools -->|signed commit and authenticated query| github
  github -->|repository data| tools
  tools -->|authenticated coverage query| codecov
  codecov -->|coverage and test result data| tools
  tools -->|authenticated monitor query| uptimerobot
  uptimerobot -->|monitor and incident data| tools
  tools -->|remote command| homeassistant
  homeassistant -->|remote output| tools
  tools -->|tailnet login request| tailnetd
  mounts -->|Home Assistant file| tools
  tools -->|exported Codecov, UptimeRobot, and Cloudflare tokens| session
  tools -->|remote command to a tailnet host| tailnetd
  tailnetd -->|remote output| tools
  tailnetd -->|remote command to a tailnet host| peers
  peers -->|remote output| tailnetd

  keyring -->|gh OAuth token| zellij
  worktrees -->|branch state| zellij
  zellij -->|authenticated pull request query| github
  github -->|pull request state and rate limit| zellij
  zellij -->|plugin request| packages
  packages -->|status bar plugin| zellij
  zellij -->|status bar| user
  zellij -->|Zellij log| telemetry

  keyring -->|gh OAuth token| prune
  worktrees -->|branch and worktree state| prune
  prune -->|authenticated pull request query| github
  github -->|pull request state| prune
  prune -->|pruned branch and worktree| worktrees

  mounts -->|signing request| signer
  signer -->|SSH signature| mounts
  mounts -->|file request| tailnetd
  tailnetd -->|Home Assistant file| mounts

  telemetry -->|journal entry, Zellij log, and process count| ship
  ship -->|process count and unsent telemetry| telemetry
  tokens -->|Grafana Cloud token| ship
  ship -->|authenticated metrics and logs| grafana
  tailnetd -->|forwarded request| ship
  ship -->|forwarded response| tailnetd

  tailnetd -->|node key| nodeState
  nodeState -->|node key| tailnetd
  tailnetd -->|node public key and address| tailscale
  tailscale -->|peer keys and addresses| tailnetd
  peers -->|forwarded request| tailnetd
  tailnetd -->|forwarded response| peers
  tailnetd -->|forwarded request| session
  session -->|forwarded response| tailnetd
  tailnetd -->|authenticated storage query| truenas
  truenas -->|pool, app, and alert data| tailnetd
  tailnetd -->|file request| homeassistant
  homeassistant -->|Home Assistant file| tailnetd

  packages -->|package| upgrade
  upgrade -->|package request| packages
```

| Process | Register ID | Runs as |
| --- | --- | --- |
| 1.0 Apply the home and system layer | WA-01 | WP-1, and WP-4 for the playbook |
| 2.0 Release 1Password secrets | WA-02 | WP-1 or WP-3 |
| 3.0 Load and use the SSH key | WA-03, and `ssh-load` | WP-1 to load, WP-3 to sign |
| 4.0 Run a Claude Code session | WA-04, with WA-05 and the hooks in WE-04 | WP-2 |
| 5.0 Run a development container session | WA-06, in WA-15 | WP-5 |
| 6.0 Run shell and developer tools | WA-13 | WP-1, or WP-2 through `4.0` |
| 7.0 Run Zellij and its status bar | WA-07 | WP-1 |
| 8.0 Prune branches and worktrees | WA-10 | WP-3 |
| 9.0 Mount Home Assistant directories | WA-12 | WP-3 |
| 10.0 Ship host telemetry | WA-08, WA-09 | WP-3 |
| 11.0 Serve the tailnet | WA-14 | WP-4 |
| 12.0 Install package updates | WA-16 | WP-4 |

| Store | Register ID | Holds | At rest |
| --- | --- | --- | --- |
| D1 Apply clone | WA-19 | The chezmoi source, cloned from GitHub | Plaintext, apart from WC-04 |
| D2 Decryption key | WC-03 | The age identity, placed by hand on a new host | Unencrypted, readable by the user account |
| D3 Service token files | WA-20 | WC-04, WC-05, WC-07 to WC-10, WC-12, and WC-22 | Unencrypted, readable by the user account |
| D4 Claude Code state | WA-21 | Settings, hooks, skills, the server registry with its tokens, WC-11, WC-13, transcripts, and memory | Plaintext |
| D5 Clones and worktrees | WA-22 | Repositories, their Git hooks, uncommitted work, and the trash of pruned worktrees | Plaintext |
| D6 Keyring | WA-23 | WC-06 | Encrypted |
| D7 Local telemetry | WA-25 | The journal, Zellij logs, the process count, and Alloy's unsent data | Unencrypted |
| D8 Loaded SSH key | WC-02, in WA-03 | The signing key, for eight hours after `ssh-load` | In memory |
| D9 Vault copy | WD-01's copy in WA-02 | A local copy of the vault, including WC-02 | Encrypted by 1Password |
| D10 Tailscale state | WC-14 | The node key and preferences | Readable by root |

Five control signals carry no data:

- A change to a token, address, or user a registration script hashes, seen on
  the next apply, re-registers that MCP server. A change to the Grafana
  Cloud token restarts Alloy.
- systemd timers start `8.0`, `10.0`'s process count, and `12.0`.
  `homeassistant.target` starts `9.0` at login, and each mount retries
  every 30 seconds until D8 holds the key.
- The status bar under `7.0` reruns its commands every 30 to 60 seconds.
- `8.0` stops and removes the development containers of the worktrees it
  deletes.
- The operator's authorization in the 1Password app gates each `secret
  reference` and `SSH key reference`.

`4.0` calls TrueNAS through `11.0` without verifying its certificate
(#1151).
