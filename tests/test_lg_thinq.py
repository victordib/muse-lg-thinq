"""Testes com mock — nenhum token real, nenhuma rede."""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bin"))

import lg_thinq as lg


def fake_signer(request):
    request.add_header("Authorization", "Bearer token-de-teste")


class MockTransport:
    def __init__(self, status=200, payload=None):
        self.status = status
        self.payload = payload if payload is not None else {"response": {}}
        self.requests = []

    def __call__(self, request):
        body = request.data.decode("utf-8") if request.data else None
        self.requests.append(
            {
                "method": request.get_method(),
                "url": request.full_url,
                "headers": {k.lower(): v for k, v in request.header_items()},
                "body": json.loads(body) if body else None,
            }
        )
        return self.status, json.dumps(self.payload).encode("utf-8")


def make_client(transport):
    return lg.ThinQClient(
        sign_request=fake_signer,
        country="BR",
        client_id="00000000-0000-4000-8000-000000000001",
        transport=transport,
    )


class PayloadTests(unittest.TestCase):
    def test_power(self):
        self.assertEqual(
            lg.payload_power(True), {"operation": {"airConOperationMode": "POWER_ON"}}
        )
        self.assertEqual(
            lg.payload_power(False), {"operation": {"airConOperationMode": "POWER_OFF"}}
        )

    def test_mode(self):
        self.assertEqual(
            lg.payload_mode("cool"), {"airConJobMode": {"currentJobMode": "COOL"}}
        )
        self.assertEqual(
            lg.payload_mode("dry"), {"airConJobMode": {"currentJobMode": "AIR_DRY"}}
        )
        self.assertEqual(
            lg.payload_mode("heat"), {"airConJobMode": {"currentJobMode": "HEAT"}}
        )
        with self.assertRaises(lg.ThinQError):
            lg.payload_mode("turbo-inventado")

    def test_temperature(self):
        self.assertEqual(
            lg.payload_temperature(22),
            {"temperature": {"targetTemperature": 22, "unit": "C"}},
        )
        self.assertEqual(
            lg.payload_temperature(22.5)["temperature"]["targetTemperature"], 22.5
        )
        with self.assertRaises(lg.ThinQError):
            lg.payload_temperature(10)
        with self.assertRaises(lg.ThinQError):
            lg.payload_temperature(35)

    def test_fan_and_eco(self):
        self.assertEqual(
            lg.payload_fan("high"), {"airFlow": {"windStrength": "HIGH"}}
        )
        self.assertEqual(
            lg.payload_fan("auto"), {"airFlow": {"windStrength": "AUTO"}}
        )
        self.assertEqual(lg.payload_eco(True), {"powerSave": {"powerSaveEnabled": True}})
        self.assertEqual(lg.payload_eco(False), {"powerSave": {"powerSaveEnabled": False}})


class ParseTests(unittest.TestCase):
    # Formato real de estado reportado por integração ThinQ Connect.
    STATE = {
        "airConJobMode": {"currentJobMode": "COOL"},
        "airFlow": {"windStrength": "HIGH"},
        # filterLifetime = horas restantes (validado em aparelho real:
        # 628 usadas + 92 restantes = 720 de vida útil).
        "filterInfo": {"filterLifetime": 92, "usedTime": 628},
        "operation": {"airConOperationMode": "POWER_ON"},
        "powerSave": {"powerSaveEnabled": False},
        "sleepTimer": {"relativeStopTimer": "UNSET"},
        "temperature": {"currentTemperature": 23.5, "targetTemperature": 18, "unit": "C"},
        "temperatureInUnits": [
            {"currentTemperature": 23.5, "targetTemperature": 18, "unit": "C"},
            {"currentTemperature": 74, "targetTemperature": 64, "unit": "F"},
        ],
    }

    def test_parse_status(self):
        status = lg.parse_status(self.STATE)
        self.assertTrue(status["ligado"])
        self.assertEqual(status["modo"], "COOL")
        self.assertEqual(status["temperatura_atual"], 23.5)
        self.assertEqual(status["temperatura_alvo"], 18)
        self.assertEqual(status["ventilador"], "HIGH")
        self.assertFalse(status["eco"])
        self.assertEqual(status["filtro_usado_h"], 628)
        self.assertEqual(status["filtro_restante_h"], 92)
        self.assertEqual(status["filtro_vida_util_h"], 720)
        self.assertEqual(status["filtro_restante_percent"], 12.8)

    def test_parse_status_minimo(self):
        status = lg.parse_status({"operation": {"airConOperationMode": "POWER_OFF"}})
        self.assertFalse(status["ligado"])
        self.assertIsNone(status["temperatura_atual"])

    def test_parse_devices(self):
        devices = lg.parse_devices(
            [
                {
                    "deviceId": "abc123",
                    "deviceType": "DEVICE_AIR_CONDITIONER",
                    "alias": "Ar do quarto",
                    "modelName": "Dual Inverter",
                }
            ]
        )
        self.assertEqual(devices[0]["device_id"], "abc123")
        self.assertEqual(devices[0]["tipo"], "DEVICE_AIR_CONDITIONER")


class ClientTests(unittest.TestCase):
    def test_headers_e_desembrulho(self):
        transport = MockTransport(payload={"messageId": "x", "response": [{"deviceId": "d1"}]})
        devices = make_client(transport).list_devices()
        self.assertEqual(devices[0]["device_id"], "d1")
        request = transport.requests[0]
        self.assertEqual(request["method"], "GET")
        self.assertEqual(request["url"], "https://api-aic.lgthinq.com/devices")
        headers = request["headers"]
        self.assertEqual(headers["authorization"], "Bearer token-de-teste")
        self.assertEqual(headers["x-country"], "BR")
        self.assertEqual(headers["x-client-id"], "00000000-0000-4000-8000-000000000001")
        self.assertIn("x-message-id", headers)
        self.assertIn("x-api-key", headers)
        self.assertEqual(headers["x-service-phase"], "OP")
        self.assertNotIn("x-conditional-control", headers)

    def test_control_envia_payload_e_conditional(self):
        transport = MockTransport(payload={"response": {"result": "ok"}})
        result = make_client(transport).control("dev/1", lg.payload_temperature(21))
        self.assertEqual(result, {"result": "ok"})
        request = transport.requests[0]
        self.assertEqual(request["method"], "POST")
        self.assertEqual(request["url"], "https://api-aic.lgthinq.com/devices/dev%2F1/control")
        self.assertEqual(
            request["body"], {"temperature": {"targetTemperature": 21, "unit": "C"}}
        )
        self.assertEqual(request["headers"]["x-conditional-control"], "true")

    def test_erro_estruturado_da_lg(self):
        transport = MockTransport(
            status=401,
            payload={"error": {"code": "UNAUTHORIZED", "message": "token inválido"}},
        )
        with self.assertRaises(lg.ThinQError) as ctx:
            make_client(transport).list_devices()
        self.assertEqual(ctx.exception.code, "UNAUTHORIZED")
        self.assertEqual(ctx.exception.http_status, 401)

    def test_erro_http_sem_corpo_estruturado(self):
        transport = MockTransport(status=500, payload={})
        with self.assertRaises(lg.ThinQError) as ctx:
            make_client(transport).device_state("d1")
        self.assertEqual(ctx.exception.code, "HTTP_500")

    def test_redirect_recusado(self):
        handler = lg.NoRedirect()
        with self.assertRaises(lg.ThinQError):
            handler.redirect_request(None, None, 302, "Found", {}, "https://exemplo.invalid/")


class CliRunTests(unittest.TestCase):
    def _args(self, argv):
        return lg.build_parser().parse_args(argv)

    def test_run_status(self):
        transport = MockTransport(payload={"response": ParseTests.STATE})
        result = lg.run(self._args(["status", "d1"]), make_client(transport))
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"]["temperatura_atual"], 23.5)

    def test_run_eco_off(self):
        transport = MockTransport(payload={"response": {}})
        result = lg.run(self._args(["eco", "d1", "off"]), make_client(transport))
        self.assertEqual(result["enviado"], {"powerSave": {"powerSaveEnabled": False}})

    def test_run_sem_device_id(self):
        os.environ.pop("LG_THINQ_DEVICE_ID", None)
        with self.assertRaises(lg.ThinQError):
            lg.run(self._args(["ligar"]), make_client(MockTransport()))


if __name__ == "__main__":
    unittest.main()
