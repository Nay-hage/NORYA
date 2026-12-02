# NORYA local HTTPS

NORYA uses Caddy as a local HTTPS reverse proxy. FastAPI listens only on
`127.0.0.1:8000`; Caddy is the LAN-facing entry point and exposes the same
dashboard, API, and WebRTC signaling routes over HTTPS on port 8443. Direct
connections to the Mac's private address on port 8000 must fail.

The persistent FastAPI user service is installed at
`~/Library/LaunchAgents/com.norya.backend.plist`. It starts at login and writes
logs under `~/Library/Logs/NORYA/`. Do not change its `--host 127.0.0.1`
argument to a LAN address.

## Homebrew service configuration

Determine the Mac local hostname and the active private address:

```sh
scutil --get LocalHostName
ipconfig getifaddr en0
```

Append `.local` to the local hostname. The reusable example intentionally uses
environment placeholders so it contains no personal network information. For
the Homebrew service, copy the example to `/opt/homebrew/etc/Caddyfile` and
replace the two placeholders in the site-address line with the current values.
Keep that machine-specific file outside Git.

Validate the installed configuration and start the persistent user service:

```sh
caddy validate --config /opt/homebrew/etc/Caddyfile --adapter caddyfile
HOMEBREW_NO_AUTO_UPDATE=1 brew services start caddy
```

Use `brew services restart caddy` after an installed configuration change.
The service starts at login and writes its log to
`/opt/homebrew/var/log/caddy.log`.

The two HTTPS addresses are then:

```text
https://YOUR-MAC-LOCAL-HOSTNAME.local:8443/
https://YOUR-CURRENT-PRIVATE-IP:8443/
```

All FastAPI paths are proxied unchanged, including `/dashboard`, `/ask`,
`/search`, `/api/v1/...`, and WebRTC signaling. WebRTC media remains a direct
encrypted peer connection; Caddy proxies signaling, not the media stream.

## Certificate authority files

The Homebrew service keeps its data directory outside the repository at:

```text
/opt/homebrew/var/lib/caddy/
```

The local CA is under:

```text
/opt/homebrew/var/lib/caddy/pki/authorities/local/
```

`root.crt` is the public CA certificate that may be installed on the iPhone.
`root.key` is the CA private key: never copy it to the iPhone, repository,
cloud storage, messages, or presentation media. Protect the entire Caddy data
directory as sensitive local state.

## Trust the CA on iPhone

1. On the Mac, locate `root.crt` in the CA directory above.
2. Transfer **only** `root.crt` to the iPhone, preferably with AirDrop.
3. Open the received certificate on the iPhone.
4. Open **Settings**. If **Profile Downloaded** appears, select it. Otherwise
   go to **General > VPN & Device Management** and select the downloaded
   profile.
5. Confirm the profile name and install it. Enter the iPhone passcode if asked.
6. Go to **Settings > General > About > Certificate Trust Settings**.
7. Under **Enable Full Trust for Root Certificates**, enable full trust for
   the Caddy local authority and confirm the warning.
8. Keep the iPhone and Mac on the same private network and ensure NORYA has
   Local Network permission under **Settings > Privacy & Security > Local
   Network**.

Installing a local root CA grants it authority on that device. Remove it when
the NORYA development environment is no longer needed, and protect `root.key`.

## Verify in Safari

Before changing Flutter, open this address in iPhone Safari:

```text
https://YOUR-MAC-LOCAL-HOSTNAME.local:8443/
```

The expected page is the FastAPI JSON health response. Then open:

```text
https://YOUR-MAC-LOCAL-HOSTNAME.local:8443/dashboard
```

Safari must show no certificate warning. If hostname resolution fails, use the
private-IP address shown in the Caddy configuration. If Safari shows a
certificate warning, stop and correct CA trust or the hostname/IP; do not
bypass or accept the warning.

## IP address changes

The `.local` hostname is the preferred address because it normally survives
DHCP address changes. If the network blocks local hostname resolution:

1. Obtain the new private IP with `ipconfig getifaddr en0`.
2. Replace only the old IP in `/opt/homebrew/etc/Caddyfile`; keep the stable
   `.local` hostname unchanged.
3. Validate the installed configuration.
4. Restart it with `HOMEBREW_NO_AUTO_UPDATE=1 brew services restart caddy`.
5. Caddy issues an IP-specific leaf certificate from the same local CA, so the
   already trusted CA normally does not need to be reinstalled.
6. Verify the new address in Safari before updating Flutter.

University Wi-Fi may isolate clients or block peer-to-peer UDP. A rehearsed
private network is more reliable for WebRTC demonstrations.

## Rollback

For a temporary backend restart, use:

```sh
launchctl kickstart -k gui/$(id -u)/com.norya.backend
```

To stop the persistent backend service deliberately:

```sh
launchctl bootout gui/$(id -u)/com.norya.backend
```

Stop only the Caddy proxy and its automatic login startup with:

```sh
HOMEBREW_NO_AUTO_UPDATE=1 brew services stop caddy
```

Stopping Caddy removes LAN access; FastAPI remains loopback-only if its user
service is running. To remove the optional Homebrew package later:

```sh
HOMEBREW_NO_AUTO_UPDATE=1 brew uninstall caddy
```

Do not delete the CA directory as part of routine rollback. Removing it makes
previously issued certificates unrecoverable. If NORYA local HTTPS is retired
permanently, remove the trusted Caddy root from the iPhone and Mac first, then
archive or deliberately delete the CA state.
