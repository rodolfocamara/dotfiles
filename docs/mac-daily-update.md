# Atualização diária do Mac

O cron chama a rotina já instalada em `~/.local/bin/mac-daily-update.sh`.
Para atualizar uma instalação existente, guarde os dois arquivos antigos em
diretório privado e instale primeiro o auxiliar. O chezmoi ignora `scripts/`.

```sh
install -m 700 scripts/mac-update-extras.py ~/.local/bin/mac-update-extras.py
install -m 700 scripts/mac-daily-update.zsh ~/.local/bin/mac-daily-update.sh
~/.local/bin/mac-daily-update.sh --dry-run
```

O Mac precisa dos verificadores locais de versões e Chrome, do script de
pós-atualização do OpenClaw, da limpeza semanal e do Homebrew em Apple Silicon.
O instalador acima não cria esses pré-requisitos nem o agendamento.

- `--extras-only` aplica apenas o complemento sob o mesmo bloqueio. Mostra o
  resultado no terminal, sem substituir o resumo e sem disparar o webhook.
- A rotina completa também avisa se a conferência do Chrome não teve permissão,
  se o relatório de versões ficou antigo ou se há pacotes de voz para testar.
- O complemento atualiza patches estáveis da extensão Azure DevOps e versões
  estáveis da mesma série principal de LinearMouse e 8BitDo quando fechados.
  Exige identidade de assinatura esperada, versão exata e aprovação do Gatekeeper.
  Não instala firmware.
- Apenas informa diferenças de Tailscale, T3 nightly, Antigravity gerenciado,
  PM2, Actions Runner, Python uv e pyenv e demais extensões do Azure.
  Versão disponível não garante compatibilidade com o serviço.
- O estado e os backups ficam em `~/.local/state/mac-daily-update/`.
  Para reverter um app, feche-o, mova a versão nova para um diretório de
  reserva e devolva o pacote original de `app-backup-*` a `/Applications`.
  Para a extensão, preserve a pasta atual e devolva a cópia de `azure-backup-*`
  a `~/.azure/cliextensions/`. Confira com `az devops --help`.

Teste isolado no Mac com `/usr/bin/python3 scripts/test-mac-daily-update.py`.
