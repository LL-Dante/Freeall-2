# FREEALL2

Starter Windows per provare una missione locale: dashboard, report scaricabile e riepilogo facoltativo con Ollama. [FREEALL](https://github.com/LL-Dante/Freeall) resta il nucleo Python separato; non serve clonarlo per eseguire questa demo.

## Avvio rapido

Requisiti: Git, PowerShell e Python 3.10+ per Windows. Nessun pacchetto Python, privilegio amministrativo, account cloud o GPU richiesto per la demo offline.

```powershell
git clone https://github.com/LL-Dante/Freeall-2.git
cd Freeall-2
python -I -B starter.py
```

Apri **http://127.0.0.1:8765** e premi **Esegui demo offline**. Il report deve mostrare **3 attività, 2 completate e 1 da fare**. Puoi scaricarlo come JSON. La missione legge solo `examples/demo/mission.json` e non avvia comandi, modifica file o carica un modello. Premi Ctrl+C nel terminale per fermare la dashboard. Se la porta è occupata, usa `python -I -B starter.py --port 8766`.

Su Windows puoi anche usare `py -3 -I -B starter.py` oppure `.\setup.ps1` se la tua policy PowerShell consente gli script. Non serve cambiare policy. Per ottenere il report senza server o browser, usa `python -I -B starter.py --demo-only` oppure `.\setup.ps1 -DemoOnly`.

## Riepilogo Ollama facoltativo

1. Avvia un'istanza Ollama in ascolto su `127.0.0.1:11434`. Disattiva le funzioni cloud **nel processo Ollama** prima di usarlo con FREEALL2: vedi [modalità solo locale nella guida ufficiale](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features). Il launcher non modifica né riavvia l'istanza.
2. Usa `ollama list` per scegliere un GGUF locale già installato e compatibile con la memoria del PC. Passa il tag preciso, diverso da `latest` e da un modello cloud. Nessun modello viene scaricato o caricato automaticamente.
3. Avvia `python -I -B starter.py --model 'nome:tag'`, apri la dashboard e premi **Demo con Ollama**. Solo quel pulsante invia i dati sintetici del report al modello. Se il modello non risponde, il report offline resta disponibile. Il riepilogo è testo generato: i conteggi del report sono la fonte di verità.

FREEALL2 contatta solo Ollama su loopback, non ha fallback cloud e non esegue l'output del modello. Mantieni dashboard e adattatore su loopback: non sono servizi autenticati da esporre in rete.

## Strumenti separati

| Componente | Cosa fa |
|---|---|
| `adapter` | Proxy HTTP Ollama facoltativo per client locali, con endpoint consentiti espliciti. La dashboard non richiede questo proxy. |
| `mcp` | Prototipo JSON-RPC su stdio con due operazioni hardware predefinite, in sola lettura. |
| `mission002` / `mission003` | Misure Windows di CPU, RAM e GPU NVIDIA (se disponibile), in JSON. |
| `examples` | Input sintetico della demo e Modelfile di esempio senza pesi. |

```powershell
python -m unittest discover -s tests -v
python -m mission003.monitor_hardware
python -m mission002.monitoraggio
python -m mcp.freeall_system
python -m adapter.adapter --port 11435
```

I test non caricano modelli e non toccano i driver. Gli script di diagnostica accettano `--output` per un percorso nuovo e non sovrascrivono file. Una zona ACPI non è una misura della temperatura CPU. L'adattatore consente `GET/HEAD /api/version`, `/api/tags`, `/v1/models` e `POST /api/chat`, `/v1/chat/completions`; serve client locali lato server, non pagine web.

La demo non è l'orchestratore completo della workstation. Non include modelli, chiavi, configurazioni macchina, missioni private o un esecutore di shell. Vedi [confini della distribuzione](docs/publication-scope.md).
