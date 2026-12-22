# Mapa local de serviços

Mostra, em camadas (máquina → redes Docker → containers → portas), o que está rodando e o que está parado na sua máquina Linux: containers Docker, serviços systemd e processos que escutam portas. Também desenha as conexões entre eles, mostra consumo (CPU, memória, volumes), alerta conflitos de porta e quedas, e guarda o histórico de subiu/caiu.

## Instalação

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m app
```

Abra `http://localhost:8765` (ou `http://IP-DA-MAQUINA:8765` de outro computador).

O usuário que roda o app precisa estar no grupo `docker` para ler o socket do Docker.

## Helper opcional via sudo (recomendado)

Sem root, o `ss` só mostra processos do seu usuário e o app **não enxerga o tráfego entre containers** (ele acontece dentro da rede de cada container). O helper `mapa-ss` resolve isso com uma regra de sudo restrita a um único script somente leitura:

```bash
sudo scripts/install-helper.sh SEU_USUARIO
```

O script instala `/usr/local/bin/mapa-ss` (dono root) e uma regra em `/etc/sudoers.d/mapa-local` que permite **apenas** esse comando, sem senha. Ele só executa `ss` (e `ss` dentro da rede de um container, via `nsenter`). O app detecta o helper sozinho; para desativar use `MAPA_USE_HELPER=0`.

## Configuração

Em `app/config.py` ou por variável de ambiente:

| Variável | Padrão | O que faz |
|---|---|---|
| `MAPA_HOST` / `MAPA_PORT` | `0.0.0.0` / `8765` | Onde o servidor escuta |
| `MAPA_TOKEN` | vazio | Se definido, a API exige o token (abra a página com `?token=...`) |
| `MAPA_COMPOSE_DIRS` | vazio | Pastas extras com `docker-compose.yml`, separadas por `:` (também em `EXTRA_COMPOSE_DIRS`) |
| `MAPA_DOWN_WINDOW_H` | `72` | Janela do alerta "caiu" |
| `MAPA_USE_HELPER` | `auto` | `0` desativa o helper sudo |

## Segurança

Escutar em `0.0.0.0` expõe a lista de serviços, portas, volumes e IPs a qualquer um na sua rede. Defina `MAPA_TOKEN` ou limite o acesso por firewall. Para usar só nesta máquina: `MAPA_HOST=127.0.0.1`.

## De onde vem cada informação

- **Containers e redes:** SDK do Docker (rodando e parados). CPU e memória vêm de `stats`, reaproveitadas por alguns segundos.
- **Processos e systemd:** portas em escuta (`ss`) ligadas ao dono pelo cgroup do processo. Só aparecem units e processos que escutam portas.
- **Cadastro:** `data/registry.json`. Cada serviço é gravado na primeira vez que fica online. Se depois parar, continua no mapa como offline (units systemd no grupo Host; o que sumiu de vez no grupo Cadastro).
- **Histórico:** `data/history.db` (SQLite), com um evento a cada mudança de estado.
- **Conexões:** TCP real (`ss`, mais o tráfego interno de cada container com o helper), `depends_on` dos arquivos compose (descobertos pelos labels dos containers e pelas pastas extras) e redes Docker em comum (desligado por padrão, pois liga todos com todos).

## Limitações

- A CPU de processos do host sai 0% na primeira leitura e passa a valer a partir da segunda.
- O alerta de porta cobre também containers parados cuja porta publicada está ocupada por outro serviço.
- Conexões TCP são um retrato do momento: conexões que abrem e fecham rápido podem não aparecer.

## Rodar como serviço (opcional)

```ini
# /etc/systemd/system/mapa-local.service
[Unit]
Description=Mapa local de serviços
After=docker.service

[Service]
User=SEU_USUARIO
WorkingDirectory=/caminho/para/mapa-local
ExecStart=/caminho/para/mapa-local/.venv/bin/python -m app
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

## API

`GET /api/snapshot` devolve o estado completo (serviços, grupos, conexões, alertas, histórico). A documentação interativa fica em `/docs`.
