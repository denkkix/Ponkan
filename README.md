# Bot do Discord: liga/desliga o PC do servidor de Minecraft

Comandos (slash commands):

| Comando | Quem pode | O que faz |
|---|---|---|
| `/status` | todos | Diz se o PC está ligado ou desligado |
| `/ligar` | só usuários/cargos autorizados | Liga o PC via Wake-on-LAN e avisa quando ele responder |
| `/desligar` | só usuários/cargos autorizados | (Opcional) para o Minecraft, depois desliga o PC via SSH |

## Como funciona

- **Ligar:** o bot manda um "pacote mágico" Wake-on-LAN (WoL) pela rede local. Por isso ele precisa rodar **numa máquina que fique sempre ligada e na mesma rede** do servidor (Raspberry Pi, PC velho, etc.). Ele não pode rodar no próprio PC do servidor (que está desligado) e, em geral, não funciona numa VPS, porque o WoL não atravessa a internet.
- **Desligar:** o bot entra por SSH no PC do servidor e roda o comando de desligamento.

## 1. Preparar o PC do servidor

### Wake-on-LAN
1. Ative **Wake on LAN** (ou "Power on by PCI-E") na BIOS/UEFI.
2. Use **cabo de rede** (WoL por Wi-Fi quase nunca funciona).
3. Anote o **IP** (de preferência fixo, reservado no roteador) e o **MAC** da placa de rede.
4. Linux: `sudo ethtool -s eth0 wol g` (troque `eth0` pelo nome da sua interface; para persistir, configure no NetworkManager/systemd-networkd).
   Windows: Gerenciador de Dispositivos > placa de rede > Avançado/Gerenciamento de energia > ative "Wake on Magic Packet" e desative a "Inicialização rápida" (Fast Startup).

### SSH (para desligar)
- **Linux:** instale o `openssh-server`. Para o usuário poder desligar sem senha, rode `sudo visudo -f /etc/sudoers.d/bot-shutdown` e coloque (confira o caminho com `which shutdown`):
  ```
  meuusuario ALL=(ALL) NOPASSWD: /usr/sbin/shutdown
  ```
- **Windows:** instale o "Servidor OpenSSH" em Configurações > Aplicativos > Recursos opcionais, inicie o serviço `sshd` e use `SHUTDOWN_COMMAND=shutdown /s /t 0`. Para usuário administrador, a chave pública vai em `C:\ProgramData\ssh\administrators_authorized_keys`.

Na máquina que vai rodar o bot, crie uma chave e copie para o servidor:
```bash
ssh-keygen -t ed25519
ssh-copy-id meuusuario@IP_DO_SERVIDOR   # no Windows, copie a chave .pub manualmente
ssh meuusuario@IP_DO_SERVIDOR            # teste: deve entrar sem pedir senha
```

### Parar o Minecraft antes de desligar (servidor dentro de uma `screen`)

O `parar-minecraft.sh` manda o `stop` pra sessão `screen` do servidor e só retorna sucesso quando o servidor fechou de verdade, com o mundo salvo. Se não conseguir, ele falha e o bot **não** desliga o PC.

1. Copie o script pro PC do Minecraft, a partir do notebook:
   ```bash
   scp parar-minecraft.sh meuusuario@IP_DO_PC:~/
   ```
2. No PC do Minecraft, veja o nome da sua sessão com `screen -ls`. Ela aparece como `1234.nome`, e o nome é a parte depois do ponto.
3. No `.env` do bot, coloque (se a sessão se chama `minecraft`, basta `bash ~/parar-minecraft.sh`):
   ```
   PRE_SHUTDOWN_COMMAND=MC_SCREEN_SESSION=nome_da_sessao bash ~/parar-minecraft.sh
   ```
4. Teste na mão, do notebook (**vai parar o servidor de verdade**, então faça com o pessoal fora):
   ```bash
   ssh meuusuario@IP_DO_PC "bash ~/parar-minecraft.sh"
   ```

Ajustes possíveis, passados na frente do comando como acima (ou editando o topo do script):

| Variável | Padrão | Pra que serve |
|---|---|---|
| `MC_SCREEN_SESSION` | `minecraft` | Nome da sessão screen |
| `MC_SCREEN_USER` | vazio | Dono da sessão, se não for o usuário do SSH (ex.: o servidor sobe no boot como `root`). Precisa liberar no sudoers: `meuusuario ALL=(root) NOPASSWD: /usr/bin/screen` |
| `MC_STOP_COMMAND` | `stop` | Comando do console que para o servidor |
| `MC_PROCESS_PATTERN` | `java` | Trecho da linha de comando do processo do servidor. É assim que o script sabe se o servidor está rodando e quando fechou. Se tiver outro programa Java no PC, use algo único, como `server.jar` |
| `MC_STOP_TIMEOUT` | `90` | Segundos esperando o servidor fechar. O bot espera no máximo 120 s por esse script (`timeout=120` no `bot.py`), então aumente os dois juntos se o seu mundo for grande |

Como o servidor sobe sozinho com o PC dentro da `screen`, depois do `/ligar` não precisa fazer mais nada.

## 2. Criar o bot no Discord

1. Acesse <https://discord.com/developers/applications> > **New Application**.
2. Aba **Bot** > **Reset Token** e copie o token (vai no `.env`).
3. Aba **OAuth2 > URL Generator**: marque os escopos `bot` e `applications.commands`, abra a URL gerada e adicione o bot ao seu servidor.
4. No Discord, ative o **Modo desenvolvedor** (Configurações > Avançado) e, com o botão direito, copie o **ID do servidor** (`GUILD_ID`) e o **seu ID de usuário** (`ALLOWED_USER_IDS`).

## 3. Rodar o bot

Na máquina que fica sempre ligada (Python 3.10+):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # edite o .env com seus dados
python bot.py
```

Se der tudo certo, aparece `Logado como ...` e os comandos `/ligar`, `/desligar` e `/status` surgem no seu servidor.

### Deixar rodando sempre (systemd, no Linux)

Crie `/etc/systemd/system/bot-servidor.service` (ajuste usuário e caminhos):

```ini
[Unit]
Description=Bot Discord - liga/desliga servidor de Minecraft
After=network-online.target
Wants=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/bot-servidor
ExecStart=/home/pi/bot-servidor/.venv/bin/python bot.py
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now bot-servidor
journalctl -u bot-servidor -f    # ver os logs
```

## Segurança

- Se `ALLOWED_USER_IDS` e `ALLOWED_ROLE_IDS` ficarem vazios, **ninguém** consegue ligar/desligar (por segurança).
- Não publique o `.env` nem o token. Se vazar, gere um novo em "Reset Token".
- Use uma chave SSH dedicada ao bot e um usuário que só tenha permissão pra desligar.

## Problemas comuns

- **Liga pelo comando mas não liga o PC:** WoL desativado na BIOS/placa, cabo Wi-Fi em vez de rede, ou `BROADCAST_IP` errado (para a rede `192.168.0.x`, use `192.168.0.255`). Teste antes com `wakeonlan AA:BB:CC:DD:EE:FF` ou um app de WoL.
- **`/ligar` diz que não respondeu em 3 minutos:** o PC pode ter ligado, mas o SSH não sobe (`CHECK_PORT` aponta pra uma porta fechada). Troque por outra porta que fique aberta, como a do Minecraft (`25565`), se o servidor iniciar sozinho no boot.
- **`/desligar` diz "Falhou ao parar o Minecraft":** a mensagem mostra o que o script respondeu. Se for "não achei a sessão screen", confira o nome com `screen -ls` (`MC_SCREEN_SESSION`) e, se a sessão for de outro usuário, use `MC_SCREEN_USER`. Se for "não fechou em Ns", o servidor demorou pra salvar; aumente `MC_STOP_TIMEOUT`.
- **`/desligar` falha no desligamento em si:** teste o comando na mão pela máquina do bot: `ssh -i ~/.ssh/id_ed25519 meuusuario@IP "sudo shutdown -h now"`. Se pedir senha, falta o `NOPASSWD` no sudoers.
- **Comandos não aparecem no Discord:** confira o `GUILD_ID` e se o bot foi convidado com o escopo `applications.commands`.
