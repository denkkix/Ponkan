# Ponkan + Resenha (contas pelo Discord)

Tudo no **mesmo Ubuntu** do Resenha.

## 1. No servidor do Resenha
Gere uma chave e ponha no `/etc/resenha.env` (24+ caracteres; **só o servidor e o Ponkan sabem**):

```
BOT_KEY=cole-aqui-uma-chave-longa
```
Gerar uma: `openssl rand -base64 33`. Depois: `sudo systemctl restart resenha`.
(O Ponkan fala com o Resenha pela porta 8788, que só o próprio servidor enxerga — o Funnel não passa por ela.)

## 2. No Ponkan
1. Copie `resenha_contas.py` para a mesma pasta do `bot.py`.
2. No `bot.py`, logo depois de criar o bot (a linha `bot = Bot()` ou parecida), acrescente:

```python
import resenha_contas
resenha_contas.instalar(bot.tree, GUILD)   # GUILD = o mesmo que você já usa nos outros comandos
```
3. No `.env` do Ponkan:

```
RESENHA_BOT_KEY=a-mesma-chave-do-BOT_KEY
# opcionais:
RESENHA_URL=http://127.0.0.1:8788
RESENHA_APP_URL=https://SEU-ENDERECO.ts.net
CONTA_ROLE_IDS=              # vazio = qualquer pessoa do servidor pode criar conta
BADGE_ROLES=123456789012345678:🏆:Fundador;234567890123456789:🎮:Gamer
```
4. `sudo systemctl restart bot-servidor` (ou como você roda o Ponkan). Os comandos novos aparecem em segundos (são por servidor, como `/ligar`).

## Como as pessoas usam
- `/conta criar usuario:lyah` → o Ponkan responde **só para a pessoa** com um código.
- No Resenha: **Minha conta → Tenho um código** → usuário + código + a senha que ela escolher.
- Esqueceu a senha? `/conta codigo` (o código vale 1 hora e uma vez).
- `/conta insignias` → atualiza as insígnias pelos cargos (`BADGE_ROLES`). Só mexe nas insígnias listadas ali; as que você dá pelo painel ficam como estão.

Dica: se quiser que **só** o Ponkan crie contas, ponha `REGISTRO=fechado` no `/etc/resenha.env` do Resenha.
