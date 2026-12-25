# muse-lg-thinq

**English** · [Português (Brasil)](README.pt-BR.md)

Control an **LG air conditioner** from **Muse** (Meta's personal AI agent)
through the official **LG ThinQ Connect** API — the same cloud behind the
LG ThinQ app, authenticated with a Personal Access Token (PAT) from your
own LG account.

Ask your agent to cool the room, and it can read the current temperature,
turn the AC on or off, change the target temperature, mode
(cool / dry / fan / heat / auto / air-clean), fan speed and eco mode, and
keep an eye on the filter's remaining life.

> **Status: validated on real hardware.** On 2026-12-25 this project was
> run against a real LG account in Brazil with an LG air conditioner
> (model `RAC_056905_WW`): device discovery, status reading and a target
> temperature change (21 °C → 18 °C, confirmed by a follow-up status read)
> all worked through the official ThinQ Connect API. Other commands
> (power, mode, fan, eco) are implemented and mock-tested but have not yet
> been exercised on physical hardware, and other models may expose
> different properties — check `perfil` for yours.

## How it works

```
You ──chat──▶ Muse agent ──runs bin/lg_thinq.py──▶ LG ThinQ cloud ──▶ your AC
```

- The helper runs **on the agent's machine**. There is nothing to host,
  deploy or keep running: no server, no port forwarding, no always-on box.
  When the agent needs to act, it runs the script, the script calls LG's
  cloud over HTTPS, and LG relays the command to your AC — the same path
  the LG ThinQ phone app uses.
- Your AC only needs to already be registered and working in the LG ThinQ
  app. This project does not pair hardware or join anything to Wi-Fi.
- It is **cloud-only**: LG publishes no local control path for ThinQ
  appliances, so control depends on your internet connection and LG's
  service being up. Changes made with the remote or the app show up on the
  next status read (polling, no push).

## Features

| Command | What it does |
| --- | --- |
| `dispositivos` | List the devices on your LG account (find your AC's `device_id`) |
| `status <device_id>` | Power, mode, current/target temperature, fan, eco, filter life |
| `perfil <device_id>` | Resources and properties your exact model exposes |
| `ligar` / `desligar <device_id>` | Power on / off |
| `temperatura <device_id> 22` | Target temperature in °C |
| `modo <device_id> cool` | `cool` · `dry` · `fan` · `heat` · `auto` · `air-clean` |
| `ventilador <device_id> high` | `auto` · `quiet` · `low` · `medium` · `high` · `power` |
| `eco <device_id> off` | Energy-saving mode on/off |
| `bruto <device_id> '<json>'` | Raw control payload (advanced) |

Output is always JSON, so an agent can parse it reliably. Modes and fan
speeds vary by model — check `perfil` after connecting; asking for
something your unit doesn't have returns an API error instead of being
silently ignored.

## Requirements

- An LG air conditioner registered and working in the **LG ThinQ app**
  (this project was built for a Brazilian account; see
  [Other countries](#other-countries)).
- A **Muse** agent with custom-connector support, to hold the token in its
  secure vault. (The script can also run standalone for local debugging —
  see [Standalone use](#standalone-use-outside-muse).)
- Python 3.10+ — standard library only, no dependencies to install.

## Setup

### 1. Create a Personal Access Token (~2 minutes)

1. Go to <https://connect-pat.lgthinq.com> and sign in with the **same LG
   account** used in the ThinQ app where your AC is registered.
2. Click **ADD NEW TOKEN** / **Create new token**.
3. Give it a name (e.g. `muse-lg-thinq`).
4. Tick these scopes:
   - Permission to view all devices
   - Permission to view all device statuses
   - All device control rights
   - *(optional)* All device event subscription rights, All device push
     notification permissions, Permission to inquiry device energy
     consumption
5. Create the token and copy it. It is shown once; if you lose it, just
   create another.

> A token created **before** a device was added to the account cannot see
> that device. If you ever replace the AC, generate a fresh token.

### 2. Connect it to Muse (secure vault, never in chat)

The PAT must **never** be pasted into a chat, a file, or this repository.
Register it as a Muse custom connection through the secure API-key flow:

- provider: `lg-thinq`
- auth scheme: `api_key`, placement: `bearer_header`
- api hosts: `api-aic.lgthinq.com`

After that, the helper runs with `--auth muse` (the default): it only ever
receives a surrogate credential, and Muse swaps in the real PAT solely on
an approved request to `api-aic.lgthinq.com`.

Also set two non-secret values in the agent's environment:

- `LG_THINQ_CLIENT_ID` — any stable UUID you generate once (identifies
  this client to LG; not a secret)
- `LG_THINQ_DEVICE_ID` — your AC's id, after the first `dispositivos`
  listing (optional; lets you omit `<device_id>` from commands)

### 3. First run

```bash
# 1. list your devices and find the AC's device_id (harmless read)
python3 bin/lg_thinq.py dispositivos

# 2. read its current state
python3 bin/lg_thinq.py status <device_id>

# 3. only then, send a command
python3 bin/lg_thinq.py temperatura <device_id> 22
```

From then on, just ask your agent in plain language — *"cool the bedroom
to 21"* — and it runs the helper for you.

## Usage examples

```bash
python3 bin/lg_thinq.py ligar <device_id>
python3 bin/lg_thinq.py desligar <device_id>
python3 bin/lg_thinq.py temperatura <device_id> 22
python3 bin/lg_thinq.py modo <device_id> cool        # cool|dry|fan|heat|auto|air-clean
python3 bin/lg_thinq.py ventilador <device_id> high  # auto|quiet|low|medium|high|power
python3 bin/lg_thinq.py eco <device_id> off          # on|off
python3 bin/lg_thinq.py perfil <device_id>           # what your model supports
```

With `LG_THINQ_DEVICE_ID` set, `<device_id>` can be omitted everywhere.

### Standalone use (outside Muse)

For local debugging on your own machine, pass the PAT through an
environment variable in your shell session only — never in a versioned
file:

```bash
LG_THINQ_PAT=... LG_THINQ_CLIENT_ID=<uuid> \
  python3 bin/lg_thinq.py --auth env dispositivos
```

## Other countries

The defaults target a Brazilian LG account: country `BR`, Americas region
endpoint `https://api-aic.lgthinq.com`. LG hosts accounts regionally, and
the country must match the one your LG account was created in. Use
`--country XX` (or `LG_THINQ_COUNTRY`) for another country in the Americas;
other regions use a different API host (`api-eic` / `api-kic`), which also
means registering that host in the Muse connection. This path is
untested — reports welcome.

## Security

- The PAT grants control over the devices on your LG account. Treat it
  like a password: it belongs in Muse's secure vault (or, for local
  debugging, in a shell environment variable) — never in chat, code, or
  git history.
- **Revoking is instant**: delete the token at
  <https://connect-pat.lgthinq.com> and access is cut immediately,
  without touching your LG account or the app.
- Authenticated requests refuse redirects, and LG errors come back
  structured (`codigo`, `mensagem`, `http_status`).
- The `x-api-key` value in the code is LG's fixed, publicly documented
  ThinQ Connect client key — on its own it accesses no account. If LG
  ever rotates it, override with `LG_THINQ_API_KEY`.

## Limits

- **Cloud only**, as described above; no local/LAN control exists.
- **Model variance**: available modes, fan speeds and properties differ
  per model and firmware. `perfil` tells you what yours exposes.
- **Rate limits**: the API meters calls. Don't poll status in a tight
  loop, and read the current state before retrying a control command.
- **Validated on one model so far** (see Status): discovery, status and
  temperature control on an `RAC_056905_WW` in Brazil. Power, mode, fan
  and eco commands follow LG's official docs and SDK and are mock-tested,
  but are not yet hardware-tested; other models may surface quirks.
- **Filter fields**: in the validated unit's state, `filterInfo` reported
  `usedTime` (hours used) and `filterLifetime` as *remaining* hours
  (628 used + 92 remaining), matching the app's remaining-hours display.
  The helper therefore reports remaining hours and derives total life and
  remaining percent from those two numbers. If your model reports these
  fields differently, the raw state is always included in `status` output.

## Tests

Full mock suite — no network, no token:

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile bin/lg_thinq.py tests/test_lg_thinq.py
```

They cover control-payload building, state parsing (including filter
life), headers, response unwrapping, structured LG errors and redirect
refusal.

## API notes

- Base (Americas): `https://api-aic.lgthinq.com`
- Endpoints: `GET /devices`, `GET /devices/{id}/profile`,
  `GET /devices/{id}/state`, `POST /devices/{id}/control` with body
  `{"<resource>": {"<property>": <value>}}`
- Headers on every request: `Authorization: Bearer <PAT>`,
  `x-country: BR`, `x-client-id` (stable UUID), `x-message-id` (fresh per
  call), `x-api-key` (public client key), `x-service-phase: OP`, and
  `x-conditional-control: true` on control calls.

| Action | Payload |
| --- | --- |
| Power | `{"operation": {"airConOperationMode": "POWER_ON" \| "POWER_OFF"}}` |
| Mode | `{"airConJobMode": {"currentJobMode": "COOL" \| "AIR_DRY" \| "FAN" \| "HEAT" \| "AUTO" \| "AIR_CLEAN"}}` |
| Temperature | `{"temperature": {"targetTemperature": 22, "unit": "C"}}` |
| Fan | `{"airFlow": {"windStrength": "AUTO" \| "SLOW" \| "LOW" \| "MID" \| "HIGH" \| "POWER"}}` |
| Eco | `{"powerSave": {"powerSaveEnabled": true \| false}}` |

## Contributing

Issues and pull requests are welcome — especially reports from other AC
models and other countries, since that's exactly what hasn't been tested
yet. If something fails, include the command you ran and the structured
error JSON (**never** your PAT or device id).

## Sources

- LG ThinQ Connect official docs: <https://smartsolution.developer.lge.com/en/apiManage/thinq_connect>
- PAT portal: <https://connect-pat.lgthinq.com>
- Official Python SDK (`thinqconnect`): <https://pypi.org/project/thinqconnect/>
- Home Assistant LG ThinQ integration (PAT scopes): <https://www.home-assistant.io/integrations/lg_thinq>

## License

[MIT](LICENSE)
