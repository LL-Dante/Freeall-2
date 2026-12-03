# FREEALL2

Laboratorio Windows per integrare un motore di inferenza locale e misurare lo stato della macchina. Questo snapshot contiene il codice riutilizzabile delle prove FREEALL2, non la configurazione personale della workstation o una distribuzione completa di un orchestratore.

| Componente | Cosa fa |
|---|---|
| `adapter` | Adattatore HTTP su loopback per Ollama: normalizza il contenuto nullo nei messaggi di chat, inoltra gli endpoint consentiti e passa gli stream al chiamante. |
| `mcp` | PoC diagnostica JSON-RPC su stdio, con due operazioni hardware predefinite e in sola lettura. Non esegue script inviati dal chiamante. |
| `mission002` / `mission003` | Esempi di raccolta locale di CPU, RAM e GPU; missione 002 tenta anche la lettura delle zone ACPI. |
| `examples` | Configurazione di esempio per un modello Ollama già installato dall'utente. Nessun peso viene incluso o scaricato. |

## Prova offline

Requisito: Python 3.10+; nessuna libreria Python esterna. Dalla radice del repo:

```powershell
python -m unittest discover -s tests -v
```

I test sostituiscono le chiamate ai processi e all'upstream con fixture. Non usano Internet, non caricano modelli e non toccano i driver.

## Uso locale

Per provare la diagnostica Windows, con PowerShell e (solo per NVIDIA) `nvidia-smi` disponibile:

```powershell
python -m mission003.monitor_hardware
python -m mission002.monitoraggio
python -m mcp.freeall_system
```

La diagnostica produce JSON locale. I due esempi accettano `--output` per scrivere in un percorso nuovo; non sovrascrivono un file esistente. Una zona ACPI non va interpretata come temperatura della CPU. Se un contatore o un driver non è disponibile, il report lo segnala.

Con Ollama già aperto localmente su `127.0.0.1:11434`, l'adattatore è facoltativo:

```powershell
python -m adapter.adapter --port 11435
```

Il client usa `http://127.0.0.1:11435`. Gli endpoint consentiti sono `GET/HEAD /api/version`, `/api/tags`, `/v1/models` e `POST /api/chat`, `/v1/chat/completions`. L'adattatore è per client locali lato server, non per l'uso da pagine web o su reti condivise. Non autentica altri processi locali. Non esporlo tramite una porta pubblica. Lo snapshot non promette compatibilità end-to-end con nessuno specifico client MCP o orchestratore.

Vedi [confini della distribuzione](docs/publication-scope.md).