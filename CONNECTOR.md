# LG ThinQ (custom.lg-thinq)

- `custom.lg-thinq` conecta o Muse ao ar-condicionado LG do usuário pela API
  oficial ThinQ Connect (nuvem LG, região Américas). Autentica com o Personal
  Access Token (PAT) da conta LG do usuário, registrado no cofre do Muse como
  `api_key` em `Authorization: Bearer`, somente para `api-aic.lgthinq.com`.
- Helper: `bin/lg_thinq.py` neste repositório (cópia de trabalho em
  `~/workspace/muse-lg-thinq/bin/lg_thinq.py`). Somente biblioteca padrão.
- Estado: código pronto e testado com mock; **PAT ainda não criado/conectado**
  (2026-12-25). Nenhuma operação foi executada contra a conta real — todas
  estão marcadas como não testadas até a primeira leitura com o token.

## Connect

Registro da conexão customizada (fluxo seguro, nunca pedir o PAT no chat):

```json
{
  "provider": "lg-thinq",
  "auth_scheme": "api_key",
  "placement": "bearer_header",
  "api_hosts": ["api-aic.lgthinq.com"]
}
```

O usuário cria o PAT em https://connect-pat.lgthinq.com com a conta LG do app
ThinQ, escopos: view all devices, view all device statuses, all device
control rights (event/push/energy opcionais). Passo a passo no README.

Variáveis não secretas: `LG_THINQ_CLIENT_ID` (UUID estável do cliente),
`LG_THINQ_COUNTRY=BR`, `LG_THINQ_DEVICE_ID` (id do ar, após a primeira
listagem). `--auth env` + `LG_THINQ_PAT` é só para teste local fora do Muse.

## Credentials

- A credencial vive na conexão registrada `custom.lg-thinq`, nunca em arquivo.
  O helper importa `/opt/muse/skills/custom-connector-setup/bin/dynamic_credentials.py`
  e usa `add_surrogate_to_request(request, "custom.lg-thinq", allowed_hosts=["api-aic.lgthinq.com"])`.
- Nunca colocar PAT em doc, helper, argumento, variável de ambiente (fora do
  teste local explícito) ou log. Nunca pedir o PAT no chat.
- Redirect desligado em requisição autenticada.
- Revogação: apagar o token em https://connect-pat.lgthinq.com corta o acesso.

## Operations

Todas **não testadas** contra a conta real até o PAT ser conectado; testadas
com mock em `tests/test_lg_thinq.py`.

```text
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py dispositivos
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py status <device_id>
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py perfil <device_id>
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py ligar|desligar <device_id>
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py temperatura <device_id> <celsius 16-30>
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py modo <device_id> cool|dry|fan|heat|auto|air-clean
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py ventilador <device_id> auto|quiet|low|medium|high|power
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py eco <device_id> on|off
```

- Saída JSON; `status` devolve ligado, modo, temperatura atual/alvo,
  ventilador, eco, filtro (usado/restante h/vida útil derivada/restante %; filterLifetime é o restante em horas no modelo validado) e o estado bruto.
- Primeira chamada após conectar: `dispositivos` (leitura inofensiva) e
  conferir o `device_id` do ar; só depois comandos de controle.
- Modos/velocidades variam por modelo; conferir em `perfil`. Comando para
  recurso que o modelo não tem volta erro da API.

## Errors

Erros estruturados: `{"ok": false, "erro": {"codigo", "mensagem", "http_status"}}`.

- `401/403` da LG: PAT inválido/revogado ou sem escopo para o aparelho.
  Conferir escopos e se o token foi criado depois de o ar entrar na conta;
  regenerar o PAT e reconectar pelo cofre só se a requisição com credencial
  continuar recusada.
- Lista de dispositivos vazia com token válido: país/região divergente da
  conta (esperado BR/aic) ou aparelho cadastrado depois do token.
- `VALIDACAO`: modo/ventilador/temperatura fora do aceito pelo helper.
- `REDE` / `REDIRECT_RECUSADO` / `RESPOSTA_INVALIDA`: transporte.
- Rate limit da LG: espaçar leituras de status; não repetir comando de
  controle sem antes ler o estado atual.
