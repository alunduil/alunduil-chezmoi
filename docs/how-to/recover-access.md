# Recovering access

Every secret this repo deploys, apart from the age-encrypted Cloudflare
token, lives in the `chezmoi` 1Password vault. Recovering a host means
recovering 1Password first, in one of two cases: a lost device with the
account intact, or a lost account.

## Print the emergency kit

The 1Password Emergency Kit holds the sign-in address, email, and Secret
Key. Together with the account password, it signs in on a host with no
other 1Password device. Print it, store it in a physical safe, and print
a fresh copy whenever the Secret Key or password changes.

## Recover on a new host

1. Follow [the bootstrap](../tutorials/bootstrap.md). When it asks you
   to sign in to 1Password, use the Emergency Kit and the account
   password.
2. Remove the lost device from the account in 1Password, under
   **Settings → Devices** on the web.

The second apply restores every token, SSH access, and commit signing.

## Recover without the 1Password account

Without the account, nothing in this repo can restore the vault. Replace each credential at its source:

1. Create a new 1Password account, a vault named `chezmoi`, and an SSH
   key item in it. Register the public key in the Home Assistant SSH
   add-on, and on GitHub as both an authentication and a signing key.
2. Replace the `signingkey` public key in `dot_gitconfig`.
3. Issue a new token at Codecov, GitHub, Grafana Cloud, Home Assistant,
   TrueNAS, and UptimeRobot, and store each as an API Credential item with
   the token in its `credential` field. Home Assistant's item also holds
   the Remote UI hostname in its `hostname` field.
4. Replace each item ID in `.chezmoidata/onepassword.yaml`.
5. Revoke every old token at its service.
