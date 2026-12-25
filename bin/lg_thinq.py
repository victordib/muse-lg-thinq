#!/usr/bin/env python3
"""Helper LG ThinQ Connect para a Sônia (Muse).

Controla ar-condicionado LG pela API oficial ThinQ Connect (nuvem LG),
autenticado com Personal Access Token (PAT).

Autenticação:
  --auth muse  (padrão) O PAT vive no cofre do Muse, na conexão
               `custom.lg-thinq`. Este helper só recebe um surrogate via
               dynamic_credentials; o Muse troca pelo PAT real apenas em
               requisição aprovada para api-aic.lgthinq.com.
  --auth env   Lê LG_THINQ_PAT do ambiente. SOMENTE para teste local fora
               do Muse. Nunca commite, cole no chat ou grave o PAT em arquivo.

Somente biblioteca padrão do Python.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

API_HOST = "api-aic.lgthinq.com"  # região Américas (conta BR)
API_BASE = f"https://{API_HOST}"
CONNECTOR_ID = "custom.lg-thinq"

# Chave pública fixa documentada da ThinQ Connect (header x-api-key).
# Não é o PAT do usuário nem dá acesso à conta; quem autentica é o PAT.
# Pode ser sobrescrita com LG_THINQ_API_KEY se a LG rotacionar a chave.
PUBLIC_API_KEY = "v6GFvkweNo7DK7yD3ylIZ9w52aKBU0eJ7wLXkSR3"

MODES = {
    "cool": "COOL",
    "dry": "AIR_DRY",
    "air-dry": "AIR_DRY",
    "fan": "FAN",
    "heat": "HEAT",
    "auto": "AUTO",
    "air-clean": "AIR_CLEAN",
}

FAN_SPEEDS = {
    "auto": "AUTO",
    "quiet": "SLOW",
    "slow": "SLOW",
    "low": "LOW",
    "medium": "MID",
    "mid": "MID",
    "high": "HIGH",
    "power": "POWER",
    "max": "POWER",
}


class ThinQError(Exception):
    """Erro estruturado da API ThinQ ou do transporte."""

    def __init__(self, code: str, message: str, http_status: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status

    def as_dict(self) -> dict:
        return {
            "ok": False,
            "erro": {
                "codigo": self.code,
                "mensagem": self.message,
                "http_status": self.http_status,
            },
        }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Requisição autenticada nunca segue redirect."""

    def redirect_request(self, *args, **kwargs):
        raise ThinQError("REDIRECT_RECUSADO", "Redirect recusado em requisição autenticada.")


def _message_id() -> str:
    return base64.urlsafe_b64encode(uuid.uuid4().bytes).decode("ascii").rstrip("=")


# ---------------------------------------------------------------- payloads

def payload_power(on: bool) -> dict:
    return {"operation": {"airConOperationMode": "POWER_ON" if on else "POWER_OFF"}}


def payload_mode(mode: str) -> dict:
    try:
        value = MODES[mode.lower()]
    except KeyError:
        raise ThinQError("VALIDACAO", f"Modo inválido: {mode}. Use: {', '.join(sorted(set(MODES)))}.")
    return {"airConJobMode": {"currentJobMode": value}}


def payload_temperature(celsius: float) -> dict:
    if not 16 <= celsius <= 30:
        raise ThinQError("VALIDACAO", "Temperatura fora da faixa usual do AC (16–30 °C).")
    value = int(celsius) if float(celsius).is_integer() else celsius
    return {"temperature": {"targetTemperature": value, "unit": "C"}}


def payload_fan(speed: str) -> dict:
    try:
        value = FAN_SPEEDS[speed.lower()]
    except KeyError:
        raise ThinQError(
            "VALIDACAO", f"Ventilador inválido: {speed}. Use: {', '.join(sorted(set(FAN_SPEEDS)))}."
        )
    return {"airFlow": {"windStrength": value}}


def payload_eco(on: bool) -> dict:
    return {"powerSave": {"powerSaveEnabled": bool(on)}}


# ------------------------------------------------------------------- parse

def parse_status(state: dict) -> dict:
    """Achata o documento de estado do AC nos campos que a Sônia usa.

    Tolera campos ausentes (variam por modelo) e devolve None no lugar.
    """
    if not isinstance(state, dict):
        raise ThinQError("RESPOSTA_INVALIDA", "Estado do dispositivo não é um objeto JSON.")

    def get(resource: str, prop: str):
        node = state.get(resource)
        return node.get(prop) if isinstance(node, dict) else None

    temperature = state.get("temperature") if isinstance(state.get("temperature"), dict) else {}
    current = temperature.get("currentTemperature")
    target = temperature.get("targetTemperature")
    unit = temperature.get("unit")
    if current is None or target is None:
        # Alguns modelos só reportam em temperatureInUnits (lista por unidade).
        entries = state.get("temperatureInUnits")
        if isinstance(entries, list):
            celsius = next(
                (e for e in entries if isinstance(e, dict) and e.get("unit") == "C"),
                entries[0] if entries and isinstance(entries[0], dict) else None,
            )
            if celsius:
                current = current if current is not None else celsius.get("currentTemperature")
                target = target if target is not None else celsius.get("targetTemperature")
                unit = unit or celsius.get("unit")

    operation = get("operation", "airConOperationMode")
    filter_info = state.get("filterInfo") if isinstance(state.get("filterInfo"), dict) else {}
    used = filter_info.get("usedTime")
    # No aparelho validado (RAC_056905_WW), filterLifetime é o restante em
    # horas, não a vida útil total: usedTime=628 e filterLifetime=92, com o
    # app exibindo ~95h restantes. Vida útil total = usado + restante.
    remaining = filter_info.get("filterLifetime")
    lifetime = None
    if isinstance(used, (int, float)) and isinstance(remaining, (int, float)):
        lifetime = used + remaining
    remain_percent = filter_info.get("filterRemainPercent")
    if remain_percent is None and lifetime:
        remain_percent = round(max(0.0, 100.0 * remaining / lifetime), 1)

    return {
        "ligado": (operation == "POWER_ON") if operation else None,
        "modo": get("airConJobMode", "currentJobMode"),
        "temperatura_atual": current,
        "temperatura_alvo": target,
        "unidade": unit,
        "ventilador": get("airFlow", "windStrength"),
        "eco": get("powerSave", "powerSaveEnabled"),
        "filtro_usado_h": used,
        "filtro_restante_h": remaining,
        "filtro_vida_util_h": lifetime,
        "filtro_restante_percent": remain_percent,
        "sleep_timer": get("sleepTimer", "relativeStopTimer"),
        "estado_bruto": state,
    }


def parse_devices(response) -> list[dict]:
    """Normaliza a lista de dispositivos (formato varia: lista ou objeto)."""
    items = response
    if isinstance(response, dict):
        items = response.get("devices") or response.get("items") or []
    if not isinstance(items, list):
        raise ThinQError("RESPOSTA_INVALIDA", "Lista de dispositivos em formato inesperado.")
    devices = []
    for item in items:
        if not isinstance(item, dict):
            continue
        devices.append(
            {
                "device_id": item.get("deviceId") or item.get("device_id") or item.get("id"),
                "tipo": item.get("deviceType") or item.get("device_type") or item.get("type"),
                "apelido": item.get("alias") or item.get("name"),
                "modelo": item.get("modelName") or item.get("model"),
                "bruto": item,
            }
        )
    return devices


# ------------------------------------------------------------------ client

class ThinQClient:
    """Cliente fino da ThinQ Connect.

    `sign_request(request)` injeta a autenticação (surrogate do Muse ou
    PAT de ambiente em teste local). `transport(request)` devolve
    (http_status, corpo_bytes) e é injetável para testes com mock.
    """

    def __init__(
        self,
        sign_request,
        country: str = "BR",
        client_id: str | None = None,
        api_key: str | None = None,
        transport=None,
        base_url: str = API_BASE,
    ):
        self.sign_request = sign_request
        self.country = country.upper()
        self.client_id = client_id or str(uuid.uuid4())
        self.api_key = api_key or os.environ.get("LG_THINQ_API_KEY") or PUBLIC_API_KEY
        self.transport = transport or self._urllib_transport
        self.base_url = base_url.rstrip("/")

    @staticmethod
    def _urllib_transport(request: urllib.request.Request):
        opener = urllib.request.build_opener(NoRedirect())
        try:
            with opener.open(request, timeout=30) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except urllib.error.URLError as exc:
            raise ThinQError("REDE", f"Falha de rede ao falar com a LG: {exc.reason}")

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        url = f"{self.base_url}/{path.lstrip('/')}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("x-country", self.country)
        request.add_header("x-client-id", self.client_id)
        request.add_header("x-message-id", _message_id())
        request.add_header("x-api-key", self.api_key)
        request.add_header("x-service-phase", "OP")
        request.add_header("Accept", "application/json")
        if data is not None:
            request.add_header("Content-Type", "application/json")
            request.add_header("x-conditional-control", "true")
        self.sign_request(request)

        status, raw = self.transport(request)
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except (ValueError, UnicodeDecodeError):
            raise ThinQError("RESPOSTA_INVALIDA", "Resposta da LG não é JSON.", status)

        if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
            error = payload["error"]
            raise ThinQError(
                str(error.get("code") or "ERRO_LG"),
                str(error.get("message") or "Erro retornado pela LG."),
                status,
            )
        if status >= 400:
            raise ThinQError(f"HTTP_{status}", "A LG recusou a requisição.", status)
        if isinstance(payload, dict) and "response" in payload:
            return payload["response"]
        return payload

    def list_devices(self) -> list[dict]:
        return parse_devices(self._request("GET", "devices"))

    def device_profile(self, device_id: str) -> dict:
        return self._request("GET", f"devices/{urllib.parse.quote(device_id, safe='')}/profile")

    def device_state(self, device_id: str) -> dict:
        return self._request("GET", f"devices/{urllib.parse.quote(device_id, safe='')}/state")

    def control(self, device_id: str, body: dict) -> dict:
        return self._request(
            "POST", f"devices/{urllib.parse.quote(device_id, safe='')}/control", body
        )


def make_signer(auth: str):
    if auth == "muse":
        sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
        try:
            from dynamic_credentials import add_surrogate_to_request
        except ImportError:
            raise ThinQError(
                "SEM_COFRE",
                "dynamic_credentials não disponível fora do Muse. "
                "Conecte o PAT pelo cofre ou use --auth env em teste local.",
            )

        def sign(request):
            add_surrogate_to_request(request, CONNECTOR_ID, allowed_hosts=[API_HOST])

        return sign
    if auth == "env":
        pat = os.environ.get("LG_THINQ_PAT")
        if not pat:
            raise ThinQError("SEM_TOKEN", "LG_THINQ_PAT não definido no ambiente (teste local).")

        def sign(request):
            request.add_header("Authorization", f"Bearer {pat}")

        return sign
    raise ThinQError("VALIDACAO", f"Auth desconhecida: {auth}")


# --------------------------------------------------------------------- CLI

def _device_id(args) -> str:
    device_id = getattr(args, "device_id", None) or os.environ.get("LG_THINQ_DEVICE_ID")
    if not device_id:
        raise ThinQError(
            "VALIDACAO",
            "Informe o device_id (rode `dispositivos` antes) ou defina LG_THINQ_DEVICE_ID.",
        )
    return device_id


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Controle do ar LG via ThinQ Connect")
    parser.add_argument("--auth", choices=["muse", "env"], default="muse")
    parser.add_argument("--country", default=os.environ.get("LG_THINQ_COUNTRY", "BR"))
    parser.add_argument(
        "--client-id",
        default=os.environ.get("LG_THINQ_CLIENT_ID"),
        help="UUID estável do cliente (defina LG_THINQ_CLIENT_ID; sem isso gera um por execução)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("dispositivos", help="Lista dispositivos da conta LG")

    for name, help_text in [
        ("perfil", "Perfil/recursos do modelo"),
        ("status", "Status resumido do AC"),
        ("ligar", "Liga o AC"),
        ("desligar", "Desliga o AC"),
    ]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("device_id", nargs="?")

    cmd = sub.add_parser("temperatura", help="Define temperatura alvo em °C")
    cmd.add_argument("device_id", nargs="?")
    cmd.add_argument("celsius", type=float)

    cmd = sub.add_parser("modo", help="cool|dry|fan|heat|auto|air-clean")
    cmd.add_argument("device_id", nargs="?")
    cmd.add_argument("mode")

    cmd = sub.add_parser("ventilador", help="auto|quiet|low|medium|high|power")
    cmd.add_argument("device_id", nargs="?")
    cmd.add_argument("speed")

    cmd = sub.add_parser("eco", help="Liga/desliga economia de energia")
    cmd.add_argument("device_id", nargs="?")
    cmd.add_argument("state", choices=["on", "off", "ligar", "desligar"])

    cmd = sub.add_parser("bruto", help="Envia payload de controle JSON cru (uso avançado)")
    cmd.add_argument("device_id", nargs="?")
    cmd.add_argument("json_body")
    return parser


def run(args, client: ThinQClient) -> dict:
    command = args.command
    if command == "dispositivos":
        return {"ok": True, "dispositivos": client.list_devices()}
    device_id = _device_id(args)
    if command == "perfil":
        return {"ok": True, "perfil": client.device_profile(device_id)}
    if command == "status":
        return {"ok": True, "status": parse_status(client.device_state(device_id))}
    if command == "ligar":
        body = payload_power(True)
    elif command == "desligar":
        body = payload_power(False)
    elif command == "temperatura":
        body = payload_temperature(args.celsius)
    elif command == "modo":
        body = payload_mode(args.mode)
    elif command == "ventilador":
        body = payload_fan(args.speed)
    elif command == "eco":
        body = payload_eco(args.state in {"on", "ligar"})
    elif command == "bruto":
        try:
            body = json.loads(args.json_body)
        except ValueError:
            raise ThinQError("VALIDACAO", "JSON inválido no payload bruto.")
        if not isinstance(body, dict):
            raise ThinQError("VALIDACAO", "Payload bruto precisa ser um objeto JSON.")
    else:  # pragma: no cover - argparse garante
        raise ThinQError("VALIDACAO", f"Comando desconhecido: {command}")
    return {"ok": True, "enviado": body, "resposta": client.control(device_id, body)}


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        client = ThinQClient(
            sign_request=make_signer(args.auth),
            country=args.country,
            client_id=args.client_id,
        )
        result = run(args, client)
    except ThinQError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
