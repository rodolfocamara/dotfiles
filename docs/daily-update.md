# Atualização diária do PC

`pc-daily-update.timer` roda `~/.local/bin/pc-daily-update` às 07:00, só na
tomada. Com o PC desligado nesse horário, roda quando ele voltar.

| O quê | Ação |
| --- | --- |
| pacman, AUR, npm global, flatpak | atualiza |
| `agy`, `grok`, `cursor-agent` | atualiza pelo updater de cada um |
| ferramentas do `uv` e do `mise` | atualiza, respeitando versão fixada |
| plugins do Claude (pessoal e trabalho) e extensões do `pi` | atualiza |
| firmware | só avisa |
| modelos de fala locais (`~/.config/pc-daily-update/models.tsv`) | só avisa |
| extensões do Chrome | só avisa se pararem de se atualizar por 7 dias |

Modelo não é trocado sozinho porque muda a qualidade da transcrição. Depois de
avaliar uma revisão, grave-a em `models.tsv`.

## Avisos

Falha ou pendência nova chama o webhook em `~/.config/pc-daily-update/webhook-url`
(0600, fora do repositório: a URL carrega o token). Cada item só se repete
depois de 7 dias. Unit que já estava em falha antes da rotina vai para o log e
não conta como falha.

## Uso

```bash
pc-daily-update --dry-run       # mostra os comandos
pc-daily-update --skip-system   # real, sem pacman, AUR e firmware
pc-daily-update --test-alert    # testa só o webhook
column -ts $'\t' ~/.local/state/pc-daily-update/history.tsv
```

O log de cada execução fica em `~/.local/state/pc-daily-update/logs/` por 60 dias.

Para desligar: `systemctl --user disable --now pc-daily-update.timer`.
