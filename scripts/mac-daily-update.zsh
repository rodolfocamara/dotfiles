#!/bin/zsh
# =============================================================================
# Atualização diária do Mac Mini, pelo cron do usuário: dom-sex 06:00 (entrada
# version-check-mac.sh --apply) e sáb 05:00 (entrada weekly-mac-update.sh).
# As duas entradas antigas só repassam para cá.
#
# Atualiza: Homebrew (fórmulas e apps), CLIs de IA do npm (Claude, Codex,
#   openclaw, pi), plugins do Claude (pessoal e trabalho) e extensões do pi.
# Só avisa: macOS (pede senha e reinício), revisão nova de modelo local (o de
#   voz precisa ser ouvido antes) e runtimes de fala (ver version-check-mac.sh).
# Confere também binários ativos, extensões, apps e runtimes fora do brew.
#
# Sem agente quando dá certo. Falha ou pendência nova chama o webhook do T3,
# que acorda a thread "updates". O mesmo aviso só se repete depois de 7 dias.
#
# Uso: mac-daily-update.sh [--dry-run | --test-alert | --extras-only]
# Registro: ~/logs/daily-update-latest.log e ~/.local/state/mac-daily-update/
# =============================================================================
set -uo pipefail
[[ $(uname -s) == Darwin ]] || { echo "pulo (somente macOS)"; exit 0; }
(( EUID != 0 )) || exit 2
umask 077
export PATH="$HOME/.pyenv/shims:/opt/homebrew/bin:/opt/homebrew/sbin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export HOMEBREW_NO_ENV_HINTS=1 NONINTERACTIVE=1

DRY=0; TEST=0; EXTRAS=0
case "${1:-}" in
  '') ;; --dry-run) DRY=1 ;; --test-alert) TEST=1 ;; --extras-only) EXTRAS=1 ;;
  *) echo "uso: ${0:t} [--dry-run | --test-alert | --extras-only]" >&2; exit 2 ;;
esac

STATE="$HOME/.local/state/mac-daily-update"; mkdir -p "$STATE" "$HOME/logs"
HOOK="$HOME/.config/daily-update/webhook-url"
ERRORS=(); PENDING=(); CHANGED=()

alert() {  # $1 = falha|pendencia|teste  $2 = resumo
  [ -r "$HOOK" ] || { echo "aviso: sem webhook em $HOOK"; return 1; }
  local body; body=$(jq -nc --arg k "$1" --arg s "$2" '{host:"mac",kind:$k,summary:$s}')
  # A URL carrega o token: vai pela entrada padrão para não aparecer no ps.
  printf 'url = "%s"\n' "$(head -1 "$HOOK")" \
    | curl -fsS --retry 3 --max-time 30 -K - -H 'Content-Type: application/json' --data-binary "$body" >/dev/null
}
if [ $TEST = 1 ]; then alert teste "teste do aviso do Mac" && echo "aviso enviado"; exit $?; fi

zmodload zsh/system
: >> "$STATE/lock"
zsystem flock -t 0 "$STATE/lock" 2>/dev/null || { echo "pulo (já em execução)"; exit 0; }

EXTRA_SCRIPT="${0:A:h}/mac-update-extras.py"
extras() {
  local output row rc mode=--apply
  (( DRY )) && mode=--dry-run
  echo "== cobertura complementar"
  output=$(/usr/bin/python3 "$EXTRA_SCRIPT" "$mode")
  rc=$?
  for row in "${(@f)output}"; do
    print -r -- "$row"
    case "$row" in
      'changed '*) CHANGED+=("${row#changed }") ;;
      'pending '*) PENDING+=("${row#pending }") ;;
      'error '*) ERRORS+=("${row#error }") ;;
    esac
  done
  if (( rc != 0 )) && [[ "$output" != *"error "* ]]; then
    ERRORS+=("verificação complementar falhou ($rc)")
  fi
}
if (( EXTRAS )); then
  extras
  exit ${#ERRORS[@]}
fi

if [ $DRY = 0 ]; then
  LOG="$HOME/logs/daily-update-$(date +%Y%m%d-%H%M%S).log"
  ln -sf "$LOG" "$HOME/logs/daily-update-latest.log"
  exec >>"$LOG" 2>&1
fi
echo "================ Atualização diária do Mac, $(date) ================"

step() {  # $1 = nome  $2 = limite em segundos  resto = comando
  local name=$1 limit=$2; shift 2
  echo "== $name"
  if [ $DRY = 1 ]; then echo "[dry-run] $*"; return 0; fi
  timeout "$limit" "$@" </dev/null
  local rc=$?
  [ $rc = 0 ] || { ERRORS+=("$name (código $rc)"); return $rc; }
}
ver() { brew list --versions "$1" 2>/dev/null; }

# ---------------------------------------------------------------- 1) Homebrew
FREE=$(df -g /System/Volumes/Data | awk 'NR==2{print $4}')
NODE0=$(ver node); OMLX0=$(ver omlx)
if [ "$FREE" -lt 10 ]; then
  ERRORS+=("Homebrew pulado: só ${FREE} GB livres")
else
  step "brew update" 600 brew update
  OUT=$(brew outdated --quiet 2>/dev/null) || ERRORS+=("consulta Homebrew")
  if [ -n "$OUT" ]; then
    echo "$OUT"
    step "brew upgrade" 5400 brew upgrade && CHANGED+=("brew: ${OUT//$'\n'/ }")
  fi
  if (( ! DRY )); then
    LEFT=$(brew outdated --greedy --quiet 2>/dev/null) || ERRORS+=("conferência Homebrew")
    [[ -z "$LEFT" ]] || PENDING+=("Homebrew restante: ${LEFT//$'\n'/ }")
  fi
fi

# --------------------------------------------------------------- 2) CLIs (npm)
# npm outdated sai com 1 quando há pendência; quem decide é o JSON.
PKGS=()
npm_json=$(npm outdated -g --json 2>/dev/null)
npm_rc=$?
if (( npm_rc <= 1 )) && jq -e 'type=="object" and (has("error")|not) and all(.[]; .latest and .current)' >/dev/null <<< "$npm_json"; then
  PKGS=(${(f)"$(jq -r 'to_entries[]|select(.value.current!=.value.latest)|.key+"@latest"' <<< "$npm_json")"})
else
  ERRORS+=("consulta npm")
fi
if [ ${#PKGS[@]} -gt 0 ]; then
  # npm 12 só roda postinstall de quem está nesta lista; openclaw e claude dependem dele.
  step "npm" 1800 npm -g install "${PKGS[@]}" \
    --allow-scripts=openclaw,@google/genai,protobufjs,tree-sitter-bash,koffi,@anthropic-ai/claude-code \
    && CHANGED+=("npm: ${PKGS[*]//@latest/}")
fi
# O binário placeholder do Claude já passou despercebido uma vez (14/12/2026).
for c in claude codex openclaw pi; do
  command -v $c >/dev/null && { timeout 60 $c --version </dev/null >/dev/null 2>&1 || ERRORS+=("$c não executa"); }
done

# ------------------------------------------------- 3) plugins e extensões de IA
for dir in "$HOME/.claude-personal" "$HOME/.claude-work"; do
  [ -d "$dir/plugins" ] || continue
  export CLAUDE_CONFIG_DIR="$dir"
  step "plugins ${dir:t}: catálogo" 300 claude plugin marketplace update
  # Só os de escopo user: os embutidos e os sincronizados pelo claude.ai se atualizam por lá.
  for p in ${(f)"$(claude plugin list --json 2>/dev/null </dev/null | jq -r '.[]?|select(.scope=="user" and .enabled==true)|.id' | grep -vE '@(builtin|synced)$|@claudeai-')"}; do
    step "plugin $p" 180 claude plugin update "$p"
  done
  unset CLAUDE_CONFIG_DIR
done
command -v pi >/dev/null && step "pi: extensões" 300 pi update --extensions --no-approve

# ------------------------------------------------ 4) serviços que usam o novo
if [ $DRY = 0 ]; then
  if [ "$OMLX0" != "$(ver omlx)" ]; then
    echo "== oMLX mudou: reiniciando"
    pkill -TERM -x omlx-server || pkill -TERM -f '^omlx-server'
    ok=0
    for i in {1..60}; do
      sleep 3
      curl -s --max-time 120 http://127.0.0.1:8000/v1/chat/completions -H 'Content-Type: application/json' \
        -d '{"model":"minicpm5-2b","max_tokens":20,"chat_template_kwargs":{"enable_thinking":false},"messages":[{"role":"user","content":"Responda só: ok"}]}' \
        | jq -e '.choices[0].message.content|length>0' >/dev/null 2>&1 && { ok=1; break; }
    done
    [ $ok = 1 ] && echo "  oMLX responde" || ERRORS+=("oMLX não voltou depois da atualização")
  fi
  # Node ou openclaw novo só vale quando o gateway reinicia; o script de
  # pós-atualização valida a configuração e religa os bots.
  if [ "$NODE0" != "$(ver node)" ] || [[ " ${PKGS[*]:-} " == *" openclaw@latest "* ]]; then
    echo "== gateway do openclaw: reiniciando"
    pid=$(lsof -tiTCP:18789 -sTCP:LISTEN 2>/dev/null | head -1)
    [ -n "$pid" ] && kill "$pid" 2>/dev/null
    sleep 5
    "$HOME/.local/bin/openclaw-post-upgrade.sh" || ERRORS+=("openclaw não voltou depois da atualização")
  fi
  # Caches custam caro para refazer: limpeza só no sábado.
  [ "$(date +%u)" = 6 ] && "$HOME/.local/bin/disk-cleanup.sh"
fi

# --------------------------------------------- 5) conferência geral (só leitura)
if [ $DRY = 0 ]; then
  echo "== conferência: ~/logs/version-check-latest.log"
  history_file="$HOME/logs/version-check-history.tsv"
  previous=$(tail -1 "$history_file" 2>/dev/null)
  "$HOME/.local/bin/version-check-mac.sh" || true
  if [[ -z "$(tail -1 "$history_file" 2>/dev/null)" || "$(tail -1 "$history_file")" == "$previous" ]]; then
    ERRORS+=("verificação sem registro novo")
  else
    for item in ${(s: :)"$(tail -1 "$HOME/logs/version-check-history.tsv" | cut -f3 | grep -oE '(health:|deep:|daemon-|gateway-|agent-schema|telegram-retry|disk-low|openai-auth|macos|modelo:)[^ ]*' | tr '\n' ' ')"}; do
      case "$item" in
        macos) PENDING+=("$(softwareupdate -l 2>&1 | sed -nE 's/.*Label: (macOS.*)/\1/p' | head -1) disponível") ;;
        modelo:*) PENDING+=("revisão nova do $item") ;;
        openai-auth-propagate) PENDING+=("login OpenAI dos bots ausente") ;;
        *) ERRORS+=("$item") ;;
      esac
    done
    if tail -1 "$history_file" | grep -q 'pip:'; then
      PENDING+=("Python/voz: revisar versões no version-check antes de atualizar")
    fi
  fi
fi

# ------------------------------------------------------ extensões do Chrome
# O Chrome atualiza sozinho; aqui só se descobre se ele parou. Sem permissão
# para ler o perfil (macOS), fica registrado e não vira aviso.
if [ $DRY = 0 ]; then
  echo "== extensões do Chrome"
  EXT=$(timeout 60 /usr/bin/python3 "$HOME/.local/bin/chrome-extensions-check" 2>&1 </dev/null); rc=$?
  echo "$EXT"
  case $rc in
    0) ;;
    10) PENDING+=("extensões paradas: ${EXT//$'\n'/, }") ;;
    *) PENDING+=("Chrome: sem verificação das extensões (código $rc)") ;;
  esac
fi

extras
# ------------------------------------------------------------------ 6) resumo
SUMMARY=""
[ ${#CHANGED[@]} -gt 0 ] && SUMMARY+="Atualizado: ${(j:; :)CHANGED}. "
[ ${#ERRORS[@]}  -gt 0 ] && SUMMARY+="Falhas: ${(j:; :)ERRORS}. "
[ ${#PENDING[@]} -gt 0 ] && SUMMARY+="Pendências: ${(j:; :)PENDING}. "
echo "===== ${SUMMARY:-Nada para atualizar.}"
[ $DRY = 1 ] && exit 0
date +%Y-%m-%dT%H:%M:%S%z > "$STATE/last-run"
echo "${SUMMARY:-Nada para atualizar.}" > "$STATE/last-summary"

# Números que mudam todo dia ("há N dias", "só N GB") fariam o mesmo aviso parecer novo.
KEY=$(print -r -- "${(j:; :)ERRORS}|${(j:; :)PENDING}" | sed -E 's/T3 nightly [0-9.]+ → [0-9.]+/T3 nightly/g; s/, há [0-9]+ dias//g; s/só [0-9]+ GB/pouco espaço/g')
if [ "$KEY" != "|" ]; then
  if [ "$KEY" != "$(cat "$STATE/last-alert" 2>/dev/null)" ] || [ -n "$(find "$STATE/last-alert" -mtime +6 2>/dev/null)" ]; then
    kind=pendencia; [ ${#ERRORS[@]} -gt 0 ] && kind=falha
    alert $kind "$SUMMARY" && print -r -- "$KEY" > "$STATE/last-alert" || echo "aviso: webhook não respondeu"
  else
    echo "mesmo aviso já enviado, não repito"
  fi
else
  rm -f "$STATE/last-alert"
fi
[ ${#ERRORS[@]} -eq 0 ]
