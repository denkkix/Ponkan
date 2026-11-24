"""Bot do Discord para ligar/desligar o PC do servidor de Minecraft.

Ligar    -> Wake-on-LAN (pacote mágico enviado na rede local)
Desligar -> SSH no PC executando o comando de desligamento
Status   -> tenta conectar na porta configurada (CHECK_PORT)

Requer Python 3.10+.
"""
import asyncio
import os
import socket

import discord
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()


def _ids(value: str) -> set[int]:
    return {int(v) for v in value.replace(" ", "").split(",") if v}


# ---------- Configuração (vem do arquivo .env) ----------
TOKEN = os.environ["DISCORD_TOKEN"]
GUILD = discord.Object(id=int(os.environ["GUILD_ID"]))
ALLOWED_USER_IDS = _ids(os.getenv("ALLOWED_USER_IDS", ""))
ALLOWED_ROLE_IDS = _ids(os.getenv("ALLOWED_ROLE_IDS", ""))

PC_MAC = os.environ["PC_MAC"]
PC_IP = os.environ["PC_IP"]
BROADCAST_IP = os.getenv("BROADCAST_IP", "255.255.255.255")
CHECK_PORT = int(os.getenv("CHECK_PORT", "22"))

SSH_USER = os.environ["SSH_USER"]
SSH_PORT = os.getenv("SSH_PORT", "22")
SSH_KEY = os.path.expanduser(os.getenv("SSH_KEY", "~/.ssh/id_ed25519"))
SHUTDOWN_COMMAND = os.getenv("SHUTDOWN_COMMAND", "sudo shutdown -h now")
PRE_SHUTDOWN_COMMAND = os.getenv("PRE_SHUTDOWN_COMMAND", "")

BOOT_TIMEOUT = 180      # segundos esperando o PC ligar
SHUTDOWN_TIMEOUT = 90   # segundos esperando o PC desligar

# Evita dois comandos de ligar/desligar ao mesmo tempo
lock = asyncio.Lock()


# ---------- Funções auxiliares ----------
def authorized(interaction: discord.Interaction) -> bool:
    """Só quem está em ALLOWED_USER_IDS ou tem um cargo de ALLOWED_ROLE_IDS."""
    if interaction.user.id in ALLOWED_USER_IDS:
        return True
    roles = getattr(interaction.user, "roles", [])
    return any(role.id in ALLOWED_ROLE_IDS for role in roles)


def send_magic_packet() -> None:
    mac = PC_MAC.replace(":", "").replace("-", "")
    if len(mac) != 12:
        raise ValueError("PC_MAC inválido (use o formato AA:BB:CC:DD:EE:FF)")
    packet = bytes.fromhex("FF" * 6 + mac * 16)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for _ in range(3):
            sock.sendto(packet, (BROADCAST_IP, 9))


async def is_online(timeout: float = 2.0) -> bool:
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(PC_IP, CHECK_PORT), timeout
        )
        writer.close()
        await writer.wait_closed()
        return True
    except (OSError, asyncio.TimeoutError):
        return False


async def wait_for_state(online: bool, timeout: int, interval: int = 3) -> bool:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if await is_online() == online:
            return True
        await asyncio.sleep(interval)
    return False


async def ssh_run(command: str, timeout: int = 20) -> tuple[int, str]:
    args = [
        "ssh",
        "-i", SSH_KEY,
        "-p", SSH_PORT,
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=8",
        "-o", "StrictHostKeyChecking=accept-new",
        f"{SSH_USER}@{PC_IP}",
        command,
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except OSError as e:
        return 127, f"não consegui executar o ssh: {e}"
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, "tempo esgotado"
    return proc.returncode or 0, out.decode(errors="replace").strip()


def code_block(text: str) -> str:
    return f"\n```\n{text[-1500:]}\n```" if text else ""


# ---------- Bot ----------
class Bot(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        # Sincroniza só no seu servidor: os comandos aparecem na hora
        await self.tree.sync(guild=GUILD)

    async def on_ready(self) -> None:
        print(f"Logado como {self.user} (id {self.user.id})")


bot = Bot()


@bot.tree.command(name="status", description="Mostra se o PC do servidor está ligado", guild=GUILD)
async def status(interaction: discord.Interaction) -> None:
    await interaction.response.defer(thinking=True)
    if await is_online():
        await interaction.edit_original_response(content="O PC do servidor está **ligado** ✅")
    else:
        await interaction.edit_original_response(content="O PC do servidor está **desligado** 💤")


@bot.tree.command(name="ligar", description="Liga o PC do servidor de Minecraft", guild=GUILD)
async def ligar(interaction: discord.Interaction) -> None:
    if not authorized(interaction):
        await interaction.response.send_message("Você não tem permissão pra isso.", ephemeral=True)
        return
    if lock.locked():
        await interaction.response.send_message("Já tem uma operação em andamento, aguarde.", ephemeral=True)
        return

    await interaction.response.defer(thinking=True)
    async with lock:
        if await is_online():
            await interaction.edit_original_response(content="O PC já está ligado ✅")
            return
        try:
            send_magic_packet()
        except Exception as e:  # noqa: BLE001
            await interaction.edit_original_response(content=f"Erro ao enviar o pacote Wake-on-LAN: {e}")
            return

        await interaction.edit_original_response(content="Pacote enviado, esperando o PC ligar… ⏳")
        if await wait_for_state(True, BOOT_TIMEOUT):
            await interaction.edit_original_response(
                content="PC ligado ✅ (o servidor de Minecraft pode levar mais um minutinho pra subir)"
            )
        else:
            await interaction.edit_original_response(
                content=f"O PC não respondeu em {BOOT_TIMEOUT // 60} minutos ❌ Confira o Wake-on-LAN e o cabo de rede."
            )


@bot.tree.command(name="desligar", description="Desliga o PC do servidor de Minecraft", guild=GUILD)
async def desligar(interaction: discord.Interaction) -> None:
    if not authorized(interaction):
        await interaction.response.send_message("Você não tem permissão pra isso.", ephemeral=True)
        return
    if lock.locked():
        await interaction.response.send_message("Já tem uma operação em andamento, aguarde.", ephemeral=True)
        return

    await interaction.response.defer(thinking=True)
    async with lock:
        if not await is_online():
            await interaction.edit_original_response(content="O PC já está desligado 💤")
            return

        if PRE_SHUTDOWN_COMMAND:
            await interaction.edit_original_response(content="Parando o servidor de Minecraft… ⏳")
            code, out = await ssh_run(PRE_SHUTDOWN_COMMAND, timeout=120)
            if code != 0:
                await interaction.edit_original_response(
                    content=f"Falhou ao parar o Minecraft (código {code}), então **não** desliguei o PC.{code_block(out)}"
                )
                return

        await interaction.edit_original_response(content="Desligando o PC… ⏳")
        code, out = await ssh_run(SHUTDOWN_COMMAND)
        # O ssh pode retornar erro (ex.: 255) só porque a conexão caiu no desligamento,
        # então o que vale é conferir se o PC realmente parou de responder.
        if await wait_for_state(False, SHUTDOWN_TIMEOUT):
            await interaction.edit_original_response(content="PC desligado ✅")
        else:
            await interaction.edit_original_response(
                content=f"O PC continua respondendo ❌ (ssh retornou {code}){code_block(out)}"
            )


if __name__ == "__main__":
    bot.run(TOKEN)
