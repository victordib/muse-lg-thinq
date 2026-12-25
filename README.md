# muse-lg-thinq

Integração da **Sônia (Muse)** com o ar-condicionado LG do Victor pela API
oficial **LG ThinQ Connect** — a mesma nuvem do app LG ThinQ, autenticada com
um Personal Access Token (PAT) da conta dele.

Com isso a Sônia consegue, pelo WhatsApp: ver a temperatura do quarto, ligar e
desligar o ar, mudar temperatura alvo, modo (frio/seco/ventilador/aquecer),
velocidade do ventilador e o modo eco, e vigiar o tempo restante do filtro.

> Estado atual: código pronto e testado com mock, **sem token real ainda**.
> Falta o Victor criar o PAT e conectar pelo cofre do Muse (passos abaixo).
> Nenhum comando foi enviado ao aparelho real até lá.

## Como funciona

- Base da API (região Américas, conta BR): `https://api-aic.lgthinq.com`
- Endpoints usados:
  - `GET /devices` — lista os aparelhos da conta
  - `GET /devices/{id}/profile` — recursos/propriedades que o modelo expõe
  - `GET /devices/{id}/state` — estado atual
  - `POST /devices/{id}/control` — comando, corpo `{"<recurso>": {"<propriedade>": <valor>}}`
- Headers em toda requisição: `Authorization: Bearer <PAT>`, `x-country: BR`,
  `x-client-id` (UUID estável), `x-message-id` (novo a cada chamada),
  `x-api-key` (chave pública fixa documentada da ThinQ Connect — não é o PAT),
  `x-service-phase: OP` e, nos comandos, `x-conditional-control: true`.
- Redirect é recusado em requisição autenticada; erros da LG voltam
  estruturados (`codigo`, `mensagem`, `http_status`).
- É **nuvem LG**: sem internet ou com a LG fora do ar, não há controle.
  A LG não publica caminho de controle local para aparelhos ThinQ.

Payloads de controle do ar-condicionado:

| Ação | Payload |
| --- | --- |
| Ligar/desligar | `{"operation": {"airConOperationMode": "POWER_ON" \| "POWER_OFF"}}` |
| Modo | `{"airConJobMode": {"currentJobMode": "COOL" \| "AIR_DRY" \| "FAN" \| "HEAT" \| "AUTO" \| "AIR_CLEAN"}}` |
| Temperatura | `{"temperature": {"targetTemperature": 22, "unit": "C"}}` |
| Ventilador | `{"airFlow": {"windStrength": "AUTO" \| "SLOW" \| "LOW" \| "MID" \| "HIGH" \| "POWER"}}` |
| Eco | `{"powerSave": {"powerSaveEnabled": true \| false}}` |

Modos e velocidades aceitos variam por modelo — confira com o comando
`perfil` depois de conectar. Um modo que o aparelho não tem volta como erro
da API, não é ignorado.

## 1. Criar o PAT (Victor, ~2 minutos)

1. Acesse <https://connect-pat.lgthinq.com> e entre com a **mesma conta LG**
   do app ThinQ onde o ar está cadastrado.
2. Clique em **ADD NEW TOKEN** / **Create new token**.
3. Nomeie o token (ex.: `sonia-muse`).
4. Marque os escopos:
   - Permission to view all devices
   - Permission to view all device statuses
   - All device control rights
   - (opcionais) All device event subscription rights, All device push
     notification permissions, Permission to inquiry device energy consumption
5. Crie o token e copie. Ele é mostrado uma vez; se perder, crie outro.

Observação: token criado **antes** de um aparelho entrar na conta não enxerga
esse aparelho — se um dia trocar o ar, gere um token novo.

## 2. Conectar no Muse (cofre, nunca no chat)

O PAT **nunca** vai colado no chat, em arquivo ou neste repositório. Ele é
registrado na conexão customizada `custom.lg-thinq` do Muse pelo fluxo
seguro de API key:

- provider: `lg-thinq`
- auth scheme: `api_key`, placement: `bearer_header`
- api hosts: `api-aic.lgthinq.com`

Depois disso, o helper roda com `--auth muse` (padrão): ele recebe só um
surrogate via `dynamic_credentials` e o Muse troca pelo PAT real apenas em
requisição aprovada para `api-aic.lgthinq.com`.

Defina também um `LG_THINQ_CLIENT_ID` estável (um UUID qualquer, não é
segredo) para não criar um cliente novo a cada execução, e opcionalmente
`LG_THINQ_DEVICE_ID` com o id do ar depois do primeiro `dispositivos`.

## 3. Comandos

```bash
# listar aparelhos da conta (descobrir o device_id do ar)
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py dispositivos

# status resumido / perfil do modelo
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py status <device_id>
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py perfil <device_id>

# controle
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py ligar <device_id>
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py desligar <device_id>
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py temperatura <device_id> 22
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py modo <device_id> cool   # cool|dry|fan|heat|auto|air-clean
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py ventilador <device_id> high  # auto|quiet|low|medium|high|power
python3 ~/workspace/muse-lg-thinq/bin/lg_thinq.py eco <device_id> off
```

Saída sempre em JSON. Com `LG_THINQ_DEVICE_ID` definido, o `<device_id>`
pode ser omitido.

### Teste local fora do Muse (opcional)

Só para depurar na sua máquina, com o PAT em variável de ambiente da sessão
(nunca em arquivo versionado):

```bash
LG_THINQ_PAT=... LG_THINQ_CLIENT_ID=<uuid> \
  python3 bin/lg_thinq.py --auth env dispositivos
```

## Testes

Mock completo, sem rede e sem token:

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile bin/lg_thinq.py tests/test_lg_thinq.py
```

Cobrem montagem dos payloads, parsing do estado (incl. filtro restante),
headers, desembrulho da resposta, erro estruturado da LG e recusa de redirect.

## Limites e segurança

- **Nuvem apenas**: depende da internet e do serviço da LG; mudanças feitas no
  controle/app aparecem na próxima leitura de status (polling).
- **Rate limit**: a API limita chamadas; não fique consultando status em loop
  apertado.
- **Revogação**: apague o token em <https://connect-pat.lgthinq.com> e o
  acesso corta na hora, sem mexer na conta LG nem no app.
- O PAT dá controle sobre os aparelhos da conta — trate como senha: só no
  cofre do Muse (ou, em teste local, em variável de ambiente da sessão).
- A `x-api-key` no código é a chave pública fixa documentada da ThinQ Connect;
  ela sozinha não acessa conta nenhuma. Se a LG rotacionar, sobrescreva com
  `LG_THINQ_API_KEY`.

## Fontes

- LG ThinQ Connect (docs oficiais): <https://smartsolution.developer.lge.com/en/apiManage/thinq_connect>
- Portal do PAT: <https://connect-pat.lgthinq.com>
- SDK oficial Python (`thinqconnect`, propriedades do `DEVICE_AIR_CONDITIONER`): <https://pypi.org/project/thinqconnect/>
- Home Assistant — integração LG ThinQ (escopos do PAT): <https://www.home-assistant.io/integrations/lg_thinq>
- Harness GEM — driver LG ThinQ Connect (headers, endpoints, modos/velocidades): <https://docs.harnessautomation.com/gem/admin/drivers/lg_thinq>
