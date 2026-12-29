# Data flow

A host with the `workstation` role moves data between its processes, its stores, and
the services outside it, including each Model Context Protocol (MCP)
server a Claude Code session calls. Out of scope:

- Cloud and home-network internals, which
  alunduil/alunduil-infrastructure#143 tracks. GitHub, Cloudflare, and the
  home network stay external entities here.
- Hosts with the `ha-terminal` role, which receive only the Claude Code
  configuration and a `.vimrc`.
- `gcx` and `gcloud`, which keep their own logins (WC-15, WC-16) in
  WA-24, including when a Claude Code session (`4.0`) runs `gcx`.
- `readwise` and its login (WC-20).
- beets and the services it queries (WD-22).
- The desktop apps (WA-18) and the ChromeOS shares (WA-26).
- Cleanup and activity recording: WA-11, WA-15's prune timer, and WA-17.
- Package registries and container images reached during development
  work.
- The skills the apply (`1.0`) installs with `gcx agent skills install`.
- Tailscale's tunnel encryption and relaying. The diagrams draw the flows
  a tunnel carries.
- Installed software as a store. The diagrams show only where it comes
  from.

Element IDs starting with `W` refer to the [asset
register](asset-register.md). The others, such as D-09 and T-3, refer to
the infrastructure register it links. The register's
[Credentials](asset-register.md#credentials) gives each credential's
scope, holder, and consumer. [Architecture](../explanation/architecture.md)
explains why the host has this shape.

## Context

These external entities exchange data with the workstation. Each arrow
carries every flow between one entity and the workstation in one
direction.

<!-- data-flow: context -->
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
  peers[Peers on the tailnet]
  system(0 Workstation)
  github -->|"chezmoi source<br>health status<br>repository data<br>gh OAuth token<br>pull request state<br>rate limit"| system
  system -->|"package request<br>update check<br>plugin request"| packages
  packages -->|"package, pinned tool, and installer<br>Claude Code release<br>skills and hooks<br>status bar plugin<br>package"| system
  system -->|"health request<br>authenticated repository query<br>repository write<br>authorization request<br>signed commit<br>authenticated pull request query"| github
  system -->|"health request<br>authorization request<br>analytics query<br>documentation query"| cloudflare
  cloudflare -->|"health status<br>OAuth grant<br>analytics<br>documentation"| system
  system -->|"health request<br>documentation query"| context7
  context7 -->|"health status<br>library documentation"| system
  system -->|"health request<br>authenticated monitor query"| uptimerobot
  uptimerobot -->|"health status<br>monitor and incident data"| system
  system -->|"health request<br>authenticated Home Assistant tool call"| nabucasa
  nabucasa -->|"health status<br>Home Assistant tool result"| system
  user -->|"account password<br>prompt<br>shell command<br>login command<br>decryption key"| system
  onepassword -->|"vault change"| system
  system -->|"vault change"| onepassword
  system -->|"session output<br>status line<br>command output<br>status bar"| user
  system -->|"authorization request<br>prompt, file content, and tool result<br>connector query<br>fetched page's hostname<br>usage metrics"| anthropic
  anthropic -->|"Claude login<br>completion and tool call<br>Remote Control prompt<br>connector result"| system
  system -->|"metrics and error reports"| datadog
  system -->|"web request"| web
  web -->|"web page"| system
  system -->|"authenticated coverage query"| codecov
  codecov -->|"coverage and test result data"| system
  system -->|"remote command<br>file request"| homeassistant
  homeassistant -->|"remote output<br>Home Assistant file"| system
  system -->|"remote command to a tailnet host<br>forwarded response"| peers
  peers -->|"remote output<br>forwarded request"| system
  system -->|"authenticated metrics and logs"| grafana
  system -->|"node public key and address"| tailscale
  tailscale -->|"peer keys and addresses"| system
  system -->|"authenticated storage query"| truenas
  truenas -->|"pool, app, and alert data"| system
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
| Package sources | WD-09 to WD-21, WD-24, and WD-25 |
| Web hosts | T-1, whose content arrives through WE-05 |
| Tailscale | D-10 |
| TrueNAS | A-01 |
| Home Assistant | A-02 |
| Peers on the tailnet | T-3 |

## Trust boundaries

The workstation's processes and data stores sit inside these trust
boundaries, and the external entities outside them. The register's [trust
boundaries](asset-register.md#trust-boundaries) give what enforces each one
and what crosses it without a prompt.

- The Crostini container, WB-1, which ChromeOS controls.
- The user account, which the operator controls. Every process except
  the development container session (`5.0`) and the two root services
  (`11.0`, `12.0`) runs as one Linux user, so the apply (`1.0`) and a
  Claude Code session (`4.0`) reach the same stores.
- root, WB-2. `sudo` asks for no password, so it stops nothing that holds
  the user account. The apply (`1.0`) crosses it to run its Ansible
  playbook as root. The root view draws that crossing as the `tailscaled
  settings` flow.
- 1Password authorization, WB-3, which the operator controls. The
  1Password app (`2.0`) releases a secret only to a terminal session the
  operator has authorized.
- Claude Code permissions, WB-5, around the Claude Code session (`4.0`).
  The operator writes the rules. A command the rules allow runs with the
  user account's full reach.
- The development container, WB-4, which Docker controls, around the
  development container session (`5.0`). The container mounts the
  worktree and its clone's Git directory, and receives one credential,
  the long-lived Claude token (WC-12).
- The home network, T-2, which the operator controls. It holds TrueNAS
  and Home Assistant.
- The tailnet, T-3, which lets every device connect to every other
  (alunduil/alunduil-infrastructure#515). The tailnet service (`11.0`)
  forwards a peer's connection to the host's loopback ports (WE-01), where
  the Claude Code session (`4.0`) and Alloy (`10.0`) listen. Tailscale's
  `shields-up` setting refuses those incoming connections.

Each view draws one boundary and every flow that crosses it.

### Root, WB-2

<!-- data-flow: boundary rootside -->
```mermaid
flowchart LR
  apply(1.0 Apply the home and system layer)
  tools(6.0 Run shell and developer tools)
  mounts(9.0 Mount Home Assistant directories)
  ship(10.0 Ship host telemetry)
  session(4.0 Run a Claude Code session)
  packages[Package sources]
  tailscale[Tailscale]
  truenas[TrueNAS]
  homeassistant[Home Assistant]
  peers[Peers on the tailnet]
  subgraph rootside[root: the user account, through sudo]
    tailnetd(11.0 Serve the tailnet)
    upgrade(12.0 Install package updates)
  end
  apply -->|"tailscaled settings"| tailnetd
  session -->|"authenticated storage query<br>forwarded response"| tailnetd
  tailnetd -->|"pool, app, and alert data<br>forwarded request"| session
  tools -->|"tailnet login request<br>remote command to a tailnet host"| tailnetd
  tailnetd -->|"remote output"| tools
  tailnetd -->|"remote command to a tailnet host<br>forwarded response"| peers
  peers -->|"remote output<br>forwarded request"| tailnetd
  mounts -->|"file request"| tailnetd
  tailnetd -->|"Home Assistant file"| mounts
  tailnetd -->|"forwarded request"| ship
  ship -->|"forwarded response"| tailnetd
  tailnetd -->|"node public key and address"| tailscale
  tailscale -->|"peer keys and addresses"| tailnetd
  tailnetd -->|"authenticated storage query"| truenas
  truenas -->|"pool, app, and alert data"| tailnetd
  tailnetd -->|"file request"| homeassistant
  homeassistant -->|"Home Assistant file"| tailnetd
  packages -->|"package"| upgrade
  upgrade -->|"package request"| packages
```

### 1Password authorization, WB-3

<!-- data-flow: boundary opapp -->
```mermaid
flowchart LR
  user[Operator]
  apply(1.0 Apply the home and system layer)
  signer(3.0 Load and use the SSH key)
  tools(6.0 Run shell and developer tools)
  onepassword[1Password]
  subgraph opapp[1Password authorization: the operator]
    broker(2.0 Release 1Password secrets)
  end
  apply -->|"secret reference"| broker
  broker -->|"secret value"| apply
  user -->|"account password"| broker
  onepassword -->|"vault change"| broker
  broker -->|"vault change"| onepassword
  signer -->|"SSH key reference"| broker
  broker -->|"SSH key"| signer
  tools -->|"secret reference"| broker
  broker -->|"secret value"| tools
```

### Development container, WB-4

<!-- data-flow: boundary container -->
```mermaid
flowchart LR
  user[Operator]
  tokens[(D3 Service token files)]
  worktrees[(D5 Clones and worktrees)]
  anthropic[Anthropic]
  subgraph container[Development container: Docker]
    devSession(5.0 Run a development container session)
  end
  user -->|"prompt"| devSession
  devSession -->|"session output"| user
  tokens -->|"long-lived Claude token"| devSession
  worktrees -->|"file content"| devSession
  devSession -->|"edited file and commit"| worktrees
  devSession -->|"prompt, file content, and tool result"| anthropic
  anthropic -->|"completion and tool call"| devSession
```

### Claude Code permissions, WB-5

<!-- data-flow: boundary perms -->
```mermaid
flowchart LR
  user[Operator]
  tools(6.0 Run shell and developer tools)
  claudeState[(D4 Claude Code state)]
  worktrees[(D5 Clones and worktrees)]
  tailnetd(11.0 Serve the tailnet)
  github[GitHub]
  anthropic[Anthropic]
  datadog[Datadog]
  cloudflare[Cloudflare]
  context7[Context7]
  uptimerobot[UptimeRobot]
  nabucasa[Nabu Casa]
  packages[Package sources]
  web[Web hosts]
  subgraph perms[Claude Code permissions: the operator's rules]
    session(4.0 Run a Claude Code session)
  end
  user -->|"prompt"| session
  session -->|"session output<br>status line"| user
  claudeState -->|"settings, server registry, login, and memory"| session
  session -->|"transcript, memory, and refreshed login"| claudeState
  worktrees -->|"file content"| session
  session -->|"edited file"| worktrees
  session -->|"shell command"| tools
  tools -->|"command output<br>Codecov, UptimeRobot, and Cloudflare tokens"| session
  session -->|"authorization request<br>prompt, file content, and tool result<br>connector query<br>fetched page's hostname<br>usage metrics"| anthropic
  anthropic -->|"Claude login<br>completion and tool call<br>Remote Control prompt<br>connector result"| session
  session -->|"metrics and error reports"| datadog
  session -->|"web request"| web
  web -->|"web page"| session
  session -->|"update check<br>plugin request"| packages
  packages -->|"Claude Code release<br>skills and hooks"| session
  session -->|"authenticated repository query<br>repository write"| github
  github -->|"repository data"| session
  session -->|"authorization request<br>analytics query<br>documentation query"| cloudflare
  cloudflare -->|"OAuth grant<br>analytics<br>documentation"| session
  session -->|"documentation query"| context7
  context7 -->|"library documentation"| session
  session -->|"authenticated monitor query"| uptimerobot
  uptimerobot -->|"monitor and incident data"| session
  session -->|"authenticated Home Assistant tool call"| nabucasa
  nabucasa -->|"Home Assistant tool result"| session
  session -->|"authenticated storage query<br>forwarded response"| tailnetd
  tailnetd -->|"pool, app, and alert data<br>forwarded request"| session
```

## Level 0

These processes and data stores make up the workstation.

| Process | Register ID |
| --- | --- |
| 1.0 Apply the home and system layer | WA-01 |
| 2.0 Release 1Password secrets | WA-02 |
| 3.0 Load and use the SSH key | WA-03, loaded by `ssh-load`, which every `ssh` connection runs |
| 4.0 Run a Claude Code session | WA-04, with WA-05, WE-08, and the hooks in WE-04 |
| 5.0 Run a development container session | WA-06, in WA-15 |
| 6.0 Run shell and developer tools | WA-13 |
| 7.0 Run Zellij and its status bar | WA-07 |
| 8.0 Prune branches and worktrees | WA-10 |
| 9.0 Mount Home Assistant directories | WA-12 |
| 10.0 Ship host telemetry | WA-08, WA-09 |
| 11.0 Serve the tailnet | WA-14 |
| 12.0 Install package updates | WA-16 |

The shell (`6.0`) that starts a Claude Code session (`4.0`) passes it the
Codecov, UptimeRobot, and Cloudflare tokens in its environment.

The TrueNAS MCP server (WA-05) that the Claude Code session (`4.0`)
starts sends the authenticated storage query without verifying TrueNAS's
certificate (#1151).

| Store | Register ID | Holds | At rest |
| --- | --- | --- | --- |
| D1 Apply clone | WA-19 | The chezmoi source, cloned from GitHub | Unencrypted, apart from WC-04 |
| D2 Decryption key | WC-03 | The age identity, placed by hand on a new host | Unencrypted, readable by the user account |
| D3 Service token files | WA-20 | WC-04, WC-05, WC-07 to WC-10, WC-12, and WC-22 | Unencrypted, readable by the user account |
| D4 Claude Code state | WA-21 | Settings, installed plugins, the server registry with its tokens, WC-11, WC-13, transcripts, and memory | Unencrypted, readable by the user account |
| D5 Clones and worktrees | WA-22 | Repositories, their Git hooks, uncommitted work, and the trash of pruned worktrees | Unencrypted, readable by the user account |
| D6 Keyring | WA-23 | WC-06 | Encrypted |
| D7 Local telemetry | WA-25 | The journal, Zellij logs, the process count, and Alloy's unsent data | Unencrypted, readable by the user account |
| D8 Loaded SSH key | WC-02, in WA-03 | The signing key, for eight hours after `ssh-load` runs | In memory |
| D9 Vault copy | In WA-02 | The vault from WD-01, including WC-02 | Encrypted by 1Password |
| D10 Tailscale state | WC-14 | The node key and preferences | Readable by root |

<details>
<summary>The Level 0 diagram, every flow at once</summary>

<!-- data-flow: level-0 -->
```mermaid
flowchart TB
  user[Operator]

  subgraph ws[Crostini container: ChromeOS]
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

  subgraph tailnet[The tailnet: two people's accounts]
    peers[Peers on the tailnet]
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
  apply -->|health request| github
  github -->|health status| apply
  apply -->|health request| cloudflare
  cloudflare -->|health status| apply
  apply -->|health request| context7
  context7 -->|health status| apply
  apply -->|health request| uptimerobot
  uptimerobot -->|health status| apply
  apply -->|health request| nabucasa
  nabucasa -->|health status| apply

  user -->|account password| broker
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
  session -->|session output| user
  session -->|status line| user
  claudeState -->|settings, server registry, login, and memory| session
  session -->|transcript, memory, and refreshed login| claudeState
  worktrees -->|file content| session
  session -->|edited file| worktrees
  session -->|shell command| tools
  tools -->|command output| session
  session -->|authorization request| anthropic
  anthropic -->|Claude login| session
  anthropic -->|completion and tool call| session
  anthropic -->|Remote Control prompt| session
  session -->|prompt, file content, and tool result| anthropic
  session -->|connector query| anthropic
  session -->|fetched page's hostname| anthropic
  session -->|usage metrics| anthropic
  anthropic -->|connector result| session
  session -->|metrics and error reports| datadog
  session -->|web request| web
  web -->|web page| session
  session -->|update check| packages
  packages -->|Claude Code release| session
  session -->|plugin request| packages
  packages -->|skills and hooks| session
  session -->|authenticated repository query| github
  session -->|repository write| github
  github -->|repository data| session
  session -->|authorization request| cloudflare
  cloudflare -->|OAuth grant| session
  session -->|analytics query| cloudflare
  session -->|documentation query| cloudflare
  cloudflare -->|analytics| session
  cloudflare -->|documentation| session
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

  user -->|shell command| tools
  user -->|login command| tools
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
  tools -->|signed commit| github
  tools -->|authenticated repository query| github
  github -->|repository data| tools
  tools -->|authenticated coverage query| codecov
  codecov -->|coverage and test result data| tools
  tools -->|authenticated monitor query| uptimerobot
  uptimerobot -->|monitor and incident data| tools
  tools -->|remote command| homeassistant
  homeassistant -->|remote output| tools
  tools -->|tailnet login request| tailnetd
  mounts -->|Home Assistant file| tools
  tools -->|Codecov, UptimeRobot, and Cloudflare tokens| session
  tools -->|remote command to a tailnet host| tailnetd
  tailnetd -->|remote output| tools
  tailnetd -->|remote command to a tailnet host| peers
  peers -->|remote output| tailnetd

  keyring -->|gh OAuth token| zellij
  worktrees -->|branch state| zellij
  zellij -->|authenticated pull request query| github
  github -->|pull request state| zellij
  github -->|rate limit| zellij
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

</details>
