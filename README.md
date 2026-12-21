# Energy Bill

Integrazione custom per Home Assistant che stima la bolletta elettrica di un'offerta
indicizzata al PUN (testata sul modello **Edison Dynamic Luce**, monorario).

- Legge i kWh dalle **statistiche a lungo termine** del recorder, quindi funziona anche
  per periodi più vecchi della retention degli stati.
- Usa il **PUN mensile** (media del sensore, sostituibile col valore ufficiale).
- Gestisce la soglia annua dei 2.200 kWh (contributo A / B).
- Registra le bollette reali e calibra il fattore di lettura (contatore inverter vs distributore).
- Calcola il risparmio del fotovoltaico.
- Include la card `energy-bill-card`, registrata automaticamente.

## Formula

```
prezzo energia = PUN_netto × (1 + λ) + A|B + C_DISPD
bolletta = (kWh × (prezzo + rete/oneri) + quota fissa × mesi + kW × €/kW/giorno × giorni
            + kWh × accisa) × (1 + IVA)
```

Il calcolo è verificato su una bolletta reale Edison Dynamic Luce; vedi `tests/test_calc.py`.

## Installazione

**HACS**: Integrazioni → menu → *Repository personalizzati* → URL di questo repo, categoria
*Integrazione*. Poi installa e riavvia Home Assistant.

**Manuale**: copia `custom_components/energy_bill` nella cartella `custom_components`
di Home Assistant e riavvia.

Poi: Impostazioni → Dispositivi e servizi → Aggiungi integrazione → *Energy Bill*.

## Card

```yaml
type: custom:energy-bill-card
entity: sensor.energy_bill_bolletta_finale_stimata
title: Consumo energetico   # opzionale
default_period: day         # day | week | month | 30days | cycle | custom
```

- **Periodo**: consumo totale, quota fotovoltaico/rete (ciambella), costo dell'energia
  prelevata, bolletta completa stimata come se il periodo fosse un ciclo (con dettaglio
  delle voci) e risparmio del fotovoltaico per giorno, settimana, mese, ultimi 30 giorni,
  ciclo di fatturazione o intervallo personalizzato. Le frecce scorrono tra i periodi.
- **Cicli**: ciclo in corso con previsione a fine ciclo e dettaglio delle voci, più lo
  storico delle bollette registrate (importo, kWh, % solare, c€/kWh). Toccando un ciclo
  si apre il suo dettaglio nella vista Periodo.

La card si configura anche dall'**editor visuale** (Modifica scheda → cerca *Energy Bill*).

### Gestione delle bollette

Nella vista **Cicli**, gli amministratori possono **aggiungere, modificare ed eliminare** le
bollette senza usare gli strumenti sviluppatore. Il periodo non può sovrapporsi a un'altra
bolletta. Ad ogni modifica vengono ricalcolati:

- il **fattore di calibrazione** = kWh fatturati / kWh misurati, sommati su tutte le bollette con kWh maggiori di zero;
- l'**inizio del ciclo corrente**, che è il giorno dopo la fine dell'ultima bolletta.

## Servizi

- `energy_bill.add_bill`: registra una bolletta (periodo, kWh fatturati, totale).
  Equivale al pulsante *Aggiungi bolletta* della card; per modificare o eliminare usa la card.
- `energy_bill.set_pun`: imposta il PUN mensile ufficiale (netto perdite) per un mese.

## Test

```
python3 tests/test_calc.py
```

## Note

Le tariffe di rete, oneri e quote fisse cambiano periodicamente (ARERA): aggiornale dalle
opzioni dell'integrazione. Le stime non sostituiscono la bolletta ufficiale.
