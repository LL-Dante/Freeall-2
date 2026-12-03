# Confini dello snapshot FREEALL2

- **Pubblicabile dopo revisione di provenienza:** adattatore locale, PoC di lettura diagnostica, esempi delle missioni hardware, impostazioni modello esemplificative e test sintetici.
- **Non distribuibile come parte di questo snapshot:** runtime e file di stato dell'orchestratore, connettori installati, credenziali, log, report della workstation, esportazioni agentiche, dati di lavoro, librerie di altri progetti e pesi dei modelli.
- L'interfaccia diagnostica dello snapshot usa solo operazioni predefinite. Per scelta non espone shell o interpreti eseguibili da un client.
- Non è incluso un motore d'inferenza, né un download automatico. Il tag del modello nel Modelfile deve essere sostituito dopo una verifica locale di compatibilità e diritti.
- I testi e i test descrivono lo snapshot, non certificano la configurazione della macchina su cui nacque il laboratorio.
