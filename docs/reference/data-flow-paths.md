# Paths

Each sequence diagram orders one path across the [data
flow](data-flow.md#level-0) and shows the branches it can take. An `alt`
box runs exactly one of its branches, and an `opt` box runs only when
its condition holds.

## Read a secret at apply

`1.0` asks `2.0` for each secret in `.chezmoidata/onepassword.yaml`
that a deployed file embeds. The SSH key isn't one: `ssh-load` reads it
later.

```mermaid
sequenceDiagram
  participant Apply as chezmoi apply
  participant Op as op
  participant App as 1Password app
  participant Operator
  participant Tokens as D3 Service token files
  participant Register as registration script
  participant State as D4 Claude Code state

  alt CHEZMOI_NO_1PASSWORD set
    Note over Apply: renders the secret empty, so the file is removed or never written
  else
    Apply->>Op: secret reference
    Op->>App: secret request
    opt the terminal session is not authorized
      App->>Operator: authorization prompt, which also unlocks a locked app
      Operator-->>App: authorization
    end
    App-->>Op: secret value
    Op-->>Apply: secret value
    Apply->>Tokens: secret file
  end
  opt after every file, a script's hashed inputs changed or it never ran
    Apply->>Register: run the registration script
    Register->>Tokens: read token and address
    alt the token file is missing
      Note over Register: skips, leaving the registration unchanged
    else claude, mise, or the server binary is missing
      Note over Register: fails, leaving the registration unchanged
    else
      Register->>State: remove the server, then add it with the token
    end
  end
```

An authorization covers the terminal session and its child processes.
It lapses after 10 idle minutes in that session, and after 12 hours at
most.

A failed add leaves the server unregistered. The Home Assistant and
TrueNAS scripts also skip an empty file. TrueNAS reads its address from
a file in this repository.

## Call a tool

`4.0` follows this path for every tool call the model proposes.

```mermaid
sequenceDiagram
  participant Model as Anthropic
  participant Session as Claude Code
  participant Pre as PreToolUse hooks
  participant Operator
  participant Tool as MCP server, shell, or file edit
  participant Post as PostToolUse hooks
  participant Tree as D5 Clones and worktrees

  Model-->>Session: tool call
  Session->>Pre: proposed tool call
  alt a guard blocks the call, or can't parse it
    Pre-->>Session: rejection
    Session->>Model: rejection as the tool error
  else
    opt the permission rules ask
      Session->>Operator: permission prompt
      Operator-->>Session: decision
    end
    alt a deny rule matches, or the operator denies
      Session->>Model: denial as the tool error
    else
      Session->>Tool: allowed tool call
      alt the tool succeeds
        Tool-->>Session: tool result
        Session->>Post: tool result
        opt an edited file in a repository with a pre-commit configuration
          Post->>Tree: run prek on the file, applying its fixes
          opt prek fails
            Post-->>Session: lint findings
          end
        end
        Session->>Model: tool result and any lint findings
      else the tool fails
        Tool-->>Session: error
        Session->>Model: error
      end
    end
  end
```

The asset register's [WE-04](asset-register.md#we-04-claude-code-hooks)
lists the PreToolUse guards. The draft guard
covers creating and updating a pull request through the GitHub server.

## Sign a commit or connect to a remote host

`6.0` and `9.0` sign through `3.0`, which asks `2.0` for the key when
the agent holds none. `git` signs through `ssh-sign`, and `ssh` runs
`ssh-load` before each connection.

```mermaid
sequenceDiagram
  participant Client as git or ssh
  participant Load as ssh-load
  participant Agent as D8 Loaded SSH key
  participant App as 1Password app
  participant Operator
  participant Remote as GitHub or Home Assistant

  Client->>Load: load the key
  opt the agent holds no key
    alt no terminal is attached
      Load-->>Client: error
    else
      Load->>App: SSH key reference
      opt the terminal session is not authorized
        App->>Operator: authorization prompt, which also unlocks a locked app
        Operator-->>App: authorization
      end
      alt the read fails
        App-->>Load: error
        Load-->>Client: error
      else
        App-->>Load: SSH key
        Load->>Agent: SSH key, for eight hours
      end
    end
  end
  alt the agent holds a key
    Client->>Agent: signing request
    Agent-->>Client: SSH signature
    Client->>Remote: signed commit, or authenticated session
  else
    Note over Client: git stops, and ssh connects without the key and fails to authenticate
  end
```

Parallel callers wait on one lock, so the operator sees one dialog.
The journal records which command asked for the key. A mount under
`9.0` has no terminal, so it fails until `ssh`, `git`, or `ssh-load`
in a terminal loads the key.
