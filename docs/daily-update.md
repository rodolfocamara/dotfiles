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

## Ferramentas fora dos gerenciadores

O timer chama `pc-update-extras --apply`. Para conferir isoladamente, rode
`pc-update-extras --dry-run`. Para aplicar só essa etapa, use
`pc-update-extras --apply`. A execução isolada escreve na saída padrão.
O histórico, a notificação e o webhook ficam a cargo de `pc-daily-update`.
O helper usa Python 3.11 ou mais novo, `python-packaging`, Git e curl.

No Arch x86_64, a automação só troca os binários comuns de cosign e ORAS
em `~/.local/bin` dentro da mesma versão principal. Exige release estável
no repositório oficial, SHA-256 do asset publicado pelo GitHub e versão
correta antes da troca atômica. Se o chezmoi do pacman estiver mais novo,
substitui a cópia local por um link para ele. Para preservar uma versão
manual, liste os nomes em `~/.config/pc-daily-update/hold`, um por linha.
Links existentes ficam intactos. Cada troca guarda o original em um diretório
privado em `~/.local/state/pc-daily-update/backups/`. Para reverter, inclua o
nome em `hold` e restaure a cópia com `cp --remove-destination` no caminho
local, sem seguir o link para o sistema.

Os demais itens só geram avisos. A comparação inclui CLIs avulsas conhecidas,
extensões do Azure CLI compatíveis com o núcleo, VS Code e extensões,
Cursor, Antigravity, Zed, Mason e plugins do Neovim. Uma branch diferente do
lock pede revisão. Não prova que a atualização é compatível. Os aliases de
Go, Java e Node do mise e os de Python do uv são comparados dentro da série,
sem abrir projetos. O teste de AppImages examina `~/.local/opt/*/*.AppImage`
e deixa a pasta do T3 para o timer próprio. Modelos GGUF do Handy fora da
tabela, fontes desconhecidas e consultas incompletas pedem revisão.
Falhas em uma fonte não impedem as outras consultas. O log mantém a lista
completa e o aviso agrupa somente itens novos ou vencidos após sete dias.
