# muse-lg-thinq

[English](README.md) · **Português (Brasil)**

Controle um **ar-condicionado LG** a partir do **Muse** (o agente pessoal
da Meta) pela API oficial **LG ThinQ Connect** — a mesma nuvem do app
LG ThinQ, autenticada com um Personal Access Token (PAT) da sua própria
conta LG.

Peça para o seu agente gelar o quarto e ele consegue ler a temperatura
atual, ligar e desligar o ar, mudar a temperatura alvo, o modo
(frio / seco / ventilador / aquecer / auto / purificar), a velocidade do
ventilador e o modo eco, e ainda vigiar o tempo restante do filtro.

> **Estado: validado em aparelho real.** Em 2026-12-25 este projeto rodou
> contra uma conta LG de verdade no Brasil, com um ar-condicionado LG
> (modelo `RAC_056905_WW`): descoberta do aparelho, leitura de status e
> mudança de temperatura alvo (21 °C → 18 °C, confirmada por leitura de
> status em seguida) funcionaram pela API oficial ThinQ Connect. Os outros
> comandos (ligar/desligar, modo, ventilador, eco) estão implementados e
> cobertos por testes com mock, mas ainda não foram exercitados em
> hardware físico, e outros modelos podem expor propriedades diferentes —
> confira com `perfil` no seu.

## Como funciona

```
Você ──chat──▶ agente Muse ──roda bin/lg_thinq.py──▶ nuvem LG ThinQ ──▶ seu ar
```

- O helper roda **na máquina do agente**. Não há nada para hospedar,
  publicar ou manter ligado: sem servidor, sem abrir porta, sem caixa
  sempre ligada. Quando o agente precisa agir, ele roda o script, o
  script chama a nuvem da LG por HTTPS e a LG repassa o comando para o
  seu ar — o mesmo caminho que o app LG ThinQ do celular usa.
- Seu ar só precisa já estar cadastrado e funcionando no app LG ThinQ.
  Este projeto não pareia aparelho nem conecta nada no Wi-Fi.
- É **só nuvem**: a LG não publica caminho de controle local para
  aparelhos ThinQ, então o controle depende da sua internet e do serviço
  da LG estarem no ar. Mudanças feitas no controle ou no app aparecem na
  próxima leitura de status (polling, sem push).

## Recursos

| Comando | O que faz |
| --- | --- |
| `dispositivos` | Lista os aparelhos da conta LG (descobre o `device_id` do ar) |
| `status <device_id>` | Ligado, modo, temperatura atual/alvo, ventilador, eco, filtro |
| `perfil <device_id>` | Recursos e propriedades que o seu modelo expõe |
| `ligar` / `desligar <device_id>` | Liga / desliga |
| `temperatura <device_id> 22` | Temperatura alvo em °C |
| `modo <device_id> cool` | `cool` · `dry` · `fan` · `heat` · `auto` · `air-clean` |
| `ventilador <device_id> high` | `auto` · `quiet` · `low` · `medium` · `high` · `power` |
| `eco <device_id> off` | Modo economia de energia liga/desliga |
| `bruto <device_id> '<json>'` | Payload de controle cru (uso avançado) |

A saída é sempre JSON, para o agente interpretar sem ambiguidade. Modos e
velocidades variam por modelo — confira com `perfil` depois de conectar;
pedir algo que o seu aparelho não tem volta como erro da API, não é
ignorado em silêncio.

## Pré-requisitos

- Um ar-condicionado LG cadastrado e funcionando no **app LG ThinQ**
  (este projeto nasceu para uma conta brasileira; veja
  [Outros países](#outros-países)).
- Um agente **Muse** com suporte a conector customizado, para guardar o
  token no cofre seguro. (O script também roda sozinho para depuração
  local — veja [Uso fora do Muse](#uso-fora-do-muse).)
- Python 3.10+ — somente biblioteca padrão, sem dependências.

## Instalação

### 1. Criar o Personal Access Token (~2 minutos)

1. Acesse <https://connect-pat.lgthinq.com> e entre com a **mesma conta
   LG** do app ThinQ onde o ar está cadastrado.
2. Clique em **ADD NEW TOKEN** / **Create new token**.
3. Dê um nome ao token (ex.: `muse-lg-thinq`).
4. Marque os escopos:
   - Permission to view all devices
   - Permission to view all device statuses
   - All device control rights
   - *(opcionais)* All device event subscription rights, All device push
     notification permissions, Permission to inquiry device energy
     consumption
5. Crie o token e copie. Ele é mostrado uma vez; se perder, crie outro.

> Token criado **antes** de um aparelho entrar na conta não enxerga esse
> aparelho. Se um dia trocar o ar, gere um token novo.

### 2. Conectar no Muse (cofre seguro, nunca no chat)

O PAT **nunca** vai colado no chat, em arquivo ou neste repositório.
Registre-o como conexão customizada do Muse pelo fluxo seguro de API key:

- provider: `lg-thinq`
- auth scheme: `api_key`, placement: `bearer_header`
- api hosts: `api-aic.lgthinq.com`

Depois disso, o helper roda com `--auth muse` (o padrão): ele recebe só
uma credencial surrogate, e o Muse troca pelo PAT real apenas em
requisição aprovada para `api-aic.lgthinq.com`.

Defina também dois valores não secretos no ambiente do agente:

- `LG_THINQ_CLIENT_ID` — um UUID estável qualquer, gerado uma vez
  (identifica este cliente para a LG; não é segredo)
- `LG_THINQ_DEVICE_ID` — o id do seu ar, depois do primeiro
  `dispositivos` (opcional; permite omitir `<device_id>` nos comandos)

### 3. Primeira execução

```bash
# 1. liste os aparelhos e ache o device_id do ar (leitura inofensiva)
python3 bin/lg_thinq.py dispositivos

# 2. leia o estado atual
python3 bin/lg_thinq.py status <device_id>

# 3. só depois envie um comando
python3 bin/lg_thinq.py temperatura <device_id> 22
```

Daí em diante, é só pedir em linguagem natural — *"gela o quarto a
21"* — que o agente roda o helper por você.

## Exemplos de uso

```bash
python3 bin/lg_thinq.py ligar <device_id>
python3 bin/lg_thinq.py desligar <device_id>
python3 bin/lg_thinq.py temperatura <device_id> 22
python3 bin/lg_thinq.py modo <device_id> cool        # cool|dry|fan|heat|auto|air-clean
python3 bin/lg_thinq.py ventilador <device_id> high  # auto|quiet|low|medium|high|power
python3 bin/lg_thinq.py eco <device_id> off          # on|off
python3 bin/lg_thinq.py perfil <device_id>           # o que o seu modelo suporta
```

Com `LG_THINQ_DEVICE_ID` definido, o `<device_id>` pode ser omitido em
todos os comandos.

### Uso fora do Muse

Para depurar na sua máquina, passe o PAT por variável de ambiente só na
sessão do terminal — nunca em arquivo versionado:

```bash
LG_THINQ_PAT=... LG_THINQ_CLIENT_ID=<uuid> \
  python3 bin/lg_thinq.py --auth env dispositivos
```

## Outros países

Os padrões são para conta LG brasileira: país `BR`, endpoint da região
Américas `https://api-aic.lgthinq.com`. A LG hospeda as contas por
região, e o país precisa ser o mesmo em que a sua conta LG foi criada.
Use `--country XX` (ou `LG_THINQ_COUNTRY`) para outro país das Américas;
outras regiões usam outro host da API (`api-eic` / `api-kic`), o que
também exige registrar esse host na conexão do Muse. Esse caminho não
foi testado — relatos são bem-vindos.

## Segurança

- O PAT dá controle sobre os aparelhos da sua conta LG. Trate como senha:
  lugar dele é no cofre seguro do Muse (ou, em depuração local, em
  variável de ambiente da sessão) — nunca no chat, no código ou no
  histórico do git.
- **Revogar é imediato**: apague o token em
  <https://connect-pat.lgthinq.com> e o acesso corta na hora, sem mexer
  na conta LG nem no app.
- Requisições autenticadas recusam redirect, e os erros da LG voltam
  estruturados (`codigo`, `mensagem`, `http_status`).
- O valor de `x-api-key` no código é a chave pública fixa e documentada
  da ThinQ Connect — sozinha, ela não acessa conta nenhuma. Se a LG
  rotacionar um dia, sobrescreva com `LG_THINQ_API_KEY`.

## Limites

- **Só nuvem**, como descrito acima; não existe controle local/LAN.
- **Variação por modelo**: modos, velocidades e propriedades disponíveis
  mudam conforme modelo e firmware. O `perfil` mostra o que o seu expõe.
- **Rate limit**: a API limita as chamadas. Não fique consultando status
  em loop apertado e leia o estado atual antes de repetir um comando.
- **Validado em um modelo até agora** (veja Estado): descoberta, status e
  controle de temperatura num `RAC_056905_WW` no Brasil. Os comandos de
  ligar/desligar, modo, ventilador e eco seguem a documentação e o SDK
  oficiais da LG e têm testes com mock, mas ainda não foram testados em
  hardware; outros modelos podem revelar particularidades.
- **Campos do filtro**: no estado do aparelho validado, `filterInfo`
  reportou `usedTime` (horas usadas) e `filterLifetime` como horas
  *restantes* (628 usadas + 92 restantes), batendo com o restante exibido
  no app. O helper, portanto, reporta as horas restantes e deriva a vida
  útil total e o percentual restante desses dois números. Se o seu modelo
  reportar esses campos de outro jeito, o estado bruto sempre acompanha a
  saída do `status`.

## Testes

Suíte completa com mock — sem rede e sem token:

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile bin/lg_thinq.py tests/test_lg_thinq.py
```

Cobrem montagem dos payloads de controle, parsing do estado (incluindo
vida do filtro), headers, desembrulho da resposta, erro estruturado da
LG e recusa de redirect.

## Notas da API

- Base (Américas): `https://api-aic.lgthinq.com`
- Endpoints: `GET /devices`, `GET /devices/{id}/profile`,
  `GET /devices/{id}/state`, `POST /devices/{id}/control` com corpo
  `{"<recurso>": {"<propriedade>": <valor>}}`
- Headers em toda requisição: `Authorization: Bearer <PAT>`,
  `x-country: BR`, `x-client-id` (UUID estável), `x-message-id` (novo a
  cada chamada), `x-api-key` (chave pública do cliente),
  `x-service-phase: OP` e, nos comandos, `x-conditional-control: true`.

| Ação | Payload |
| --- | --- |
| Ligar/desligar | `{"operation": {"airConOperationMode": "POWER_ON" \| "POWER_OFF"}}` |
| Modo | `{"airConJobMode": {"currentJobMode": "COOL" \| "AIR_DRY" \| "FAN" \| "HEAT" \| "AUTO" \| "AIR_CLEAN"}}` |
| Temperatura | `{"temperature": {"targetTemperature": 22, "unit": "C"}}` |
| Ventilador | `{"airFlow": {"windStrength": "AUTO" \| "SLOW" \| "LOW" \| "MID" \| "HIGH" \| "POWER"}}` |
| Eco | `{"powerSave": {"powerSaveEnabled": true \| false}}` |

## Contribuir

Issues e pull requests são bem-vindos — especialmente relatos de outros
modelos de ar e de outros países, que é exatamente o que ainda não foi
testado. Se algo falhar, inclua o comando executado e o JSON de erro
estruturado (**nunca** o seu PAT ou o id do aparelho).

## Fontes

- Documentação oficial da LG ThinQ Connect: <https://smartsolution.developer.lge.com/en/apiManage/thinq_connect>
- Portal do PAT: <https://connect-pat.lgthinq.com>
- SDK oficial em Python (`thinqconnect`): <https://pypi.org/project/thinqconnect/>
- Integração LG ThinQ do Home Assistant (escopos do PAT): <https://www.home-assistant.io/integrations/lg_thinq>

## Licença

[MIT](LICENSE)
