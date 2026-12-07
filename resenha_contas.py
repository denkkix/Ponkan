"""
Resenha <-> Ponkan: contas criadas pelo Discord.

Como funciona:
  /conta criar usuario:lyah   -> o Ponkan pede ao Resenha para criar a conta "lyah" ligada ao seu Discord
                                  e te entrega (só você vê) um CÓDIGO de uso único.
  No app do Resenha: Minha conta -> "Tenho um código" -> usuário + código + a senha que você escolher.
  /conta codigo                -> esqueci a senha / perdi o código: gera outro código (vale 1 hora).
  /conta insignias             -> atualiza suas insígnias conforme seus cargos do Discord (veja BADGE_ROLES).

Instalação: veja deploy/ponkan/LEIAME.md (são 2 linhas no seu bot.py e 3 variáveis no .env).
Só usa o que o discord.py já traz (aiohttp). O Resenha conversa com o Ponkan por uma porta que só o próprio
servidor enxerga (127.0.0.1), protegida por uma chave (RESENHA_BOT_KEY = BOT_KEY do servidor).
"""
import os

import aiohttp
import discord
from discord import app_commands

URL = os.environ.get("RESENHA_URL", "http://127.0.0.1:8788").rstrip("/")
KEY = os.environ.get("RESENHA_BOT_KEY", "")
APP_URL = os.environ.get("RESENHA_APP_URL", "")  # endereço do Resenha mostrado nas respostas (opcional)


def _ids(name):
    return {int(x) for x in os.environ.get(name, "").replace(" ", "").split(",") if x.isdigit()}


def _badge_roles():
    """BADGE_ROLES="ID_DO_CARGO:🏆:Fundador;ID_DO_CARGO:🎮:Gamer"  ->  [(id, emoji, nome), ...]"""
    out = []
    for item in os.environ.get("BADGE_ROLES", "").split(";"):
        parts = item.strip().split(":", 2)
        if len(parts) == 3 and parts[0].strip().isdigit() and parts[1].strip() and parts[2].strip():
            out.append((int(parts[0]), parts[1].strip(), parts[2].strip()))
    return out


ERROS = {
    "usuario-invalido": "O usuário precisa ter de 3 a 20 caracteres: letras minúsculas, números, ponto, traço ou _ (sem espaço).",
    "usuario-reservado": "Esse usuário não pode ser usado. Escolha outro.",
    "usuario-existe": "Esse usuário já existe. Escolha outro.",
    "nome-em-uso": "Esse nome já está em uso. Escolha outro.",
    "sem-conta": "Você ainda não tem conta. Use **/conta criar**.",
    "banida": "Essa conta está bloqueada. Fale com o administrador.",
}


async def _post(path, body):
    """Devolve (status, json). Nunca levanta erro: falha de rede vira (0, {})."""
    try:
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.post(URL + path, json=body, headers={"x-bot-key": KEY}) as r:
                try:
                    data = await r.json()
                except Exception:
                    data = {}
                return r.status, data
    except Exception:
        return 0, {}


def _falha(status, data):
    if status == 0:
        return "Não consegui falar com o Resenha agora. Veja se o servidor está ligado."
    if status == 401:
        return "O Ponkan não tem permissão no Resenha (confira RESENHA_BOT_KEY e BOT_KEY)."
    return ERROS.get(data.get("err"), "Não deu certo. Tente de novo.")


def _passos(user, code, ttl):
    onde = f"o app do **Resenha**" + (f" (`{APP_URL}`)" if APP_URL else "")
    return (
        f"Usuário: **{user}**\n"
        f"Código: **`{code}`** (vale por {ttl} min e só uma vez)\n\n"
        f"Agora abra {onde} → **Minha conta** → aba **Tenho um código** → "
        f"digite o usuário, o código e **escolha a sua senha**.\n"
        f"Perdeu o código ou ele venceu? Use **/conta codigo**."
    )


async def _sincronizar(member):
    """Dá/tira insígnias conforme os cargos. Só mexe nas insígnias citadas em BADGE_ROLES."""
    mapa = _badge_roles()
    if not mapa or member is None:
        return
    meus = {r.id for r in getattr(member, "roles", [])}
    dar = [{"e": e, "n": n} for rid, e, n in mapa if rid in meus]
    tirar = [n for rid, e, n in mapa if rid not in meus]
    await _post("/bot/insignias", {"discord_id": str(member.id), "dar": dar, "tirar": tirar})


def _permitido(interaction):
    cargos = _ids("CONTA_ROLE_IDS")  # vazio = qualquer pessoa do servidor
    if not cargos:
        return True
    return any(r.id in cargos for r in getattr(interaction.user, "roles", []))


def instalar(tree, guild=None):
    """Registra o grupo /conta na árvore de comandos do bot (chame antes do tree.sync)."""
    grupo = app_commands.Group(name="conta", description="Sua conta no Resenha")

    @grupo.command(name="criar", description="Cria sua conta no Resenha (você escolhe a senha no app)")
    @app_commands.describe(usuario="Seu usuário: 3 a 20 letras minúsculas, números, ponto, traço ou _")
    async def criar(interaction: discord.Interaction, usuario: str):
        if not _permitido(interaction):
            return await interaction.response.send_message("Você não tem permissão para criar conta.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        st, d = await _post("/bot/conta", {"discord_id": str(interaction.user.id), "user": usuario})
        if st == 200:
            await _sincronizar(interaction.user)
            return await interaction.followup.send("Conta criada! \n" + _passos(d["user"], d["code"], d["ttlMin"]), ephemeral=True)
        if d.get("err") == "ja-tem-conta":
            return await interaction.followup.send(f"Você já tem a conta **{d.get('user')}**. Esqueceu a senha? Use **/conta codigo**.", ephemeral=True)
        await interaction.followup.send(_falha(st, d), ephemeral=True)

    @grupo.command(name="codigo", description="Novo código para escolher a senha (primeira vez ou esqueci a senha)")
    async def codigo(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        st, d = await _post("/bot/codigo", {"discord_id": str(interaction.user.id)})
        if st == 200:
            extra = "Isso troca a sua senha e desconecta os outros aparelhos quando você usar o código.\n\n" if d.get("reset") else ""
            return await interaction.followup.send(extra + _passos(d["user"], d["code"], d["ttlMin"]), ephemeral=True)
        await interaction.followup.send(_falha(st, d), ephemeral=True)

    @grupo.command(name="insignias", description="Atualiza suas insígnias conforme seus cargos do Discord")
    async def insignias(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        st, d = await _post("/bot/quem", {"discord_id": str(interaction.user.id)})
        if st != 200:
            return await interaction.followup.send(_falha(st, d), ephemeral=True)
        await _sincronizar(interaction.user)
        await interaction.followup.send("Pronto! Suas insígnias foram atualizadas conforme os seus cargos.", ephemeral=True)

    tree.add_command(grupo, guild=guild)
    return grupo
