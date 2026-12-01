# language: hr
Mogućnost: Ekrani koji samo pokazuju
  Pretplate i stanje između snimki računaju se iz podataka, bez ikakvog unosa.

  Scenarij: pretplate su odjeljak Neobičnog, a značku na Više ne pale
    Zadano otvorim "/more"
    Kada kliknem "Neobično"
    Onda odjeljak "Pretplate" pokazuje "Spotify, Anthropic, godišnje, mjesečno, po sadašnjim cijenama, Ponavljajući troškovi, /mj sigurnih"
    I odjeljak "Pretplate" navodi svakog trgovca jednom
    I pod "Ponavljajući troškovi" su samo "HEP" i zbrajaju se u iznos uz naslov
    I Više broji otvorene signale ovog mjeseca iz API-ja

  Scenarij: poveznica na pretplate otvara Neobično na tom odjeljku
    Zadano otvorim "/anomalies#pretplate"
    Onda odjeljak "Pretplate" je na ekranu, spušten do njega

  Scenarij: razlika između zadnje dvije snimke stanja
    Zadano otvorim "/analysis"
    Kada kliknem "Stanje"
    Onda vidim naslov "Snimke · računi + broker"
    I vidim tekst "4 snimki"
    I vidim tekst "Tržište"
    I vidim tekst "po danu"

  Scenarij: presuda za prošli tjedan stoji pod tempom mjeseca
    Zadano otvorim "/"
    Onda vidim tekst "Prošli tjedan: opušteno"
    I vidim tekst "96 € manje"

  Scenarij: neuspjelo povlačenje iz banke piše se pod "Podaci od" i u Postavkama
    Zadano otvorim "/"
    Onda vidim tekst "Podaci od"
    I ne vidim tekst "nije uspjelo"
    Kada zadnje povlačenje iz banke nije uspjelo zbog "bank_unavailable"
    I osvježim stranicu
    Onda vidim tekst "nije uspjelo: banka nije odgovorila. Pokušat ću opet"
    Kada otvorim "/settings"
    Onda kartica "PBZ" kaže "nije uspjelo: banka nije odgovorila"
    I vidim gumb "Osvježi iz banke"

  Scenarij: za isteklu suglasnost Pregled vodi na obnovu u Postavkama
    Zadano zadnje povlačenje iz banke nije uspjelo zbog "consent"
    I otvorim "/"
    Onda vidim tekst "nije uspjelo: treba obnoviti suglasnost banke."
    Kada kliknem "Obnovi"
    Onda adresa završava s "/settings"
    I kartica "PBZ" kaže "treba obnoviti suglasnost banke"
    I vidim gumb "Obnovi suglasnost"
