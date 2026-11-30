"""
Rileva ogni settimana i prezzi CardTrader delle carte elencate in carte.json
usando le API ufficiali di CardTrader.

Per ogni carta salva:
- il prezzo più basso in ITALIANO, NEAR MINT, venduto con CARDTRADER ZERO
- il prezzo più basso in ITALIANO, NEAR MINT, anche senza Zero (per confronto)
- quante offerte ci sono in ciascun caso

Il codice personale CardTrader NON è scritto qui: viene letto dalla
"cassaforte" di GitHub (secret CARDTRADER_TOKEN).
"""

import csv
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = "https://api.cardtrader.com/api/v2"
TOKEN = os.environ.get("CARDTRADER_TOKEN", "").strip()
OGGI = datetime.date.today().isoformat()


def chiama(url: str):
    req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/json"},
    )
    for tentativo in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and tentativo < 2:  # troppe richieste: aspetta e riprova
                time.sleep(5)
                continue
            raise


def prezzo_euro(p: dict):
    if p.get("price_cents") is not None:
        return p["price_cents"] / 100
    prezzo = p.get("price") or {}
    if prezzo.get("cents") is not None:
        return prezzo["cents"] / 100
    return None


def e_italiana_nm(p: dict) -> bool:
    prop = p.get("properties_hash") or {}
    lingua = str(prop.get("pokemon_language") or prop.get("language") or "it").lower()
    condizione = str(prop.get("condition") or "").lower()
    if lingua not in ("it", "italian", "italiano"):
        return False
    if condizione != "near mint":
        return False
    # scarta carte firmate, alterate o gradate
    for chiave in ("signed", "altered", "graded"):
        if prop.get(chiave) in (True, "true", "1", 1):
            return False
    return (p.get("quantity") or 0) > 0


def main():
    if not TOKEN:
        sys.exit("Manca il secret CARDTRADER_TOKEN nelle impostazioni del repository.")

    carte = json.load(open("carte.json", encoding="utf-8"))
    risultati = []

    for carta in carte:
        bid = carta["blueprint_id"]
        nome = carta["nome"]
        try:
            dati = chiama(f"{API}/marketplace/products?blueprint_id={bid}&language=it")
            offerte = dati.get(str(bid), []) if isinstance(dati, dict) else []
        except Exception as e:  # una carta in errore non blocca le altre
            print(f"ERRORE {nome}: {e}")
            risultati.append({"data": OGGI, "carta": nome, "blueprint_id": bid, "errore": str(e)})
            continue

        it_nm = [p for p in offerte if e_italiana_nm(p) and prezzo_euro(p) is not None]
        zero = [p for p in it_nm if (p.get("user") or {}).get("can_sell_via_hub")]

        riga = {
            "data": OGGI,
            "carta": nome,
            "blueprint_id": bid,
            "zero_it_nm": round(min(prezzo_euro(p) for p in zero), 2) if zero else None,
            "offerte_zero_it_nm": len(zero),
            "it_nm_anche_senza_zero": round(min(prezzo_euro(p) for p in it_nm), 2) if it_nm else None,
            "offerte_it_nm": len(it_nm),
            "errore": "",
        }
        risultati.append(riga)
        print(f"{nome}: Zero IT NM = {riga['zero_it_nm']} € ({len(zero)} offerte) | "
              f"IT NM senza Zero = {riga['it_nm_anche_senza_zero']} €")
        time.sleep(1)  # rispetta i limiti delle API

    os.makedirs("dati", exist_ok=True)

    with open("dati/ultimo.json", "w", encoding="utf-8") as f:
        json.dump({"data": OGGI, "carte": risultati}, f, ensure_ascii=False, indent=2)

    colonne = ["data", "carta", "blueprint_id", "zero_it_nm", "offerte_zero_it_nm",
               "it_nm_anche_senza_zero", "offerte_it_nm", "errore"]
    nuovo = not os.path.exists("dati/storico.csv")
    with open("dati/storico.csv", "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=colonne, extrasaction="ignore")
        if nuovo:
            w.writeheader()
        for r in risultati:
            w.writerow(r)

    errori = sum(1 for r in risultati if r.get("errore"))
    print(f"Fatto: {len(risultati) - errori} carte rilevate, {errori} errori.")
    if errori == len(risultati):
        sys.exit("Nessuna carta rilevata: controlla il codice CardTrader.")


if __name__ == "__main__":
    main()
