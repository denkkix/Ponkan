#!/usr/bin/env bash
# Para o servidor de Minecraft que roda dentro de uma sessão "screen" e espera ele
# fechar de verdade (mundo salvo) antes de devolver sucesso.
#
# Roda no PC do servidor de Minecraft. O bot chama este script por SSH antes de desligar
# o PC. Só sai com código 0 quando o servidor parou, e se der qualquer problema sai com
# erro, para o bot NÃO desligar o PC com o mundo ainda aberto.
#
# Configuração: edite os valores abaixo OU passe por variável de ambiente, por exemplo
#   PRE_SHUTDOWN_COMMAND=MC_SCREEN_SESSION=survival bash ~/parar-minecraft.sh

SESSION="${MC_SCREEN_SESSION:-minecraft}"     # nome da sessão screen (o do "screen -S nome")
SCREEN_USER="${MC_SCREEN_USER:-}"             # dono da sessão, se for outro usuário que não o do SSH
STOP_CMD="${MC_STOP_COMMAND:-stop}"           # comando do console que para o servidor
PATTERN="${MC_PROCESS_PATTERN:-java}"         # trecho da linha de comando do processo do servidor
TIMEOUT="${MC_STOP_TIMEOUT:-90}"              # segundos esperando o servidor fechar

# Roda o screen como o dono da sessão (as sessões do screen são separadas por usuário)
run_screen() {
  if [ -n "$SCREEN_USER" ] && [ "$SCREEN_USER" != "$(id -un)" ]; then
    sudo -n -u "$SCREEN_USER" screen "$@"
  else
    screen "$@"
  fi
}

server_running() { pgrep -f -- "$PATTERN" >/dev/null 2>&1; }

session_exists() {
  run_screen -ls 2>/dev/null | grep -qE "[0-9]\.${SESSION}[[:space:]]"
}

if ! server_running; then
  echo "Nenhum processo '$PATTERN' rodando: o servidor já está parado."
  exit 0
fi

if ! session_exists; then
  echo "O servidor está rodando, mas não achei a sessão screen '$SESSION'." >&2
  echo "Confira o nome (screen -ls) e, se a sessão for de outro usuário, ajuste MC_SCREEN_USER." >&2
  exit 1
fi

echo "Mandando '$STOP_CMD' para a sessão '$SESSION'..."
if ! run_screen -S "$SESSION" -X stuff "${STOP_CMD}"$'\r'; then
  echo "Não consegui enviar o comando para a sessão screen." >&2
  exit 1
fi

for ((i = 0; i < TIMEOUT; i++)); do
  if ! server_running; then
    sleep 2   # folga para terminar de gravar os arquivos
    echo "Servidor parado."
    exit 0
  fi
  sleep 1
done

echo "O servidor não fechou em ${TIMEOUT}s. Não vou liberar o desligamento." >&2
exit 1
