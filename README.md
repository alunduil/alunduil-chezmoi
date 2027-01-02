# alunduil-chezmoi

By [@alunduil](https://github.com/alunduil)

[![License: 0BSD](https://img.shields.io/github/license/alunduil/alunduil-chezmoi)](LICENSE)
[![Managed with chezmoi](https://img.shields.io/badge/managed%20with-chezmoi-blue)](https://chezmoi.io)
[![Platform: Debian / Crostini](https://img.shields.io/badge/platform-Debian%20%2F%20Crostini-A81D33?logo=debian&logoColor=white)](https://www.debian.org)
[![Claude plugins: alunduil/agent-plugins](https://img.shields.io/badge/Claude%20plugins-alunduil%2Fagent--plugins-262625?logo=claude&logoColor=D97757)](https://github.com/alunduil/agent-plugins)

Personal [chezmoi](https://chezmoi.io)-managed dotfiles. Run one command on a fresh Debian/Crostini host to go from bare OS to a fully configured development environment with AI pair programming, terminal multiplexing, and git integration—layouts, keybinds, and guardrails included. Source: <https://github.com/alunduil/alunduil-chezmoi>.

Personal config—no warranty, no support. [0BSD licensed](LICENSE).

## Documentation

Organised by [Diátaxis](https://diataxis.fr):

- Tutorials
  - [Bootstrap](docs/tutorials/bootstrap.md)—zero to working host.
- How-to
  - [Adding a secret](docs/how-to/add-a-secret.md): stored in 1Password, including rotation.
  - [Rotating the Claude token](docs/how-to/rotate-the-claude-token.md): when the long-lived sign-in token expires or leaks.
  - [Recovering access](docs/how-to/recover-access.md): the Emergency Kit, and rebuilding without the 1Password account.
  - [Testing a Claude correction](docs/how-to/test-a-claude-correction.md): turn a correction into a scenario and score how often Claude holds it.
- Reference
  - [Bootstrap rules](docs/reference/bootstrap-reference.md)—script prefixes, phases, install sources, secrets.
  - [Asset register](docs/reference/asset-register.md)—the workstation's assets, trust boundaries, entry points, external dependencies, and credentials.
  - [Data flow](docs/reference/data-flow.md)—the data the workstation's processes, stores, and outside services exchange, and the trust boundaries that data crosses, keyed to asset register IDs. alunduil/alunduil-infrastructure#143 tracks cloud and home-network internals.
- Explanation
  - [Architecture](docs/explanation/architecture.md)—how a change travels from an edit to a configured host.

## Contributing

Personal configuration—pull requests aren't accepted. Fork under [0BSD](LICENSE).
