# language: hr
Mogućnost: Više: ciljevi, godina, Keks, Pitaj
  Rjeđi ekrani i prečaci. Ništa se ne sprema; pitanje se ne šalje modelu.

  Scenarij: iz Više otvorim Ciljeve i vidim od čega se mjeri
    Zadano otvorim "/more"
    Kada kliknem "Ciljevi"
    Onda vidim naslov "Ciljevi"
    I vidim tekst "Imaš sada"
    I vidim tekst "Ostaje mjesečno"
    I vidim naslov "Stopa štednje"
    I stopa štednje ima 6 mjeseci

  Scenarij: dok upisujem cilj, sheet kaže koliko treba mjesečno
    Zadano otvorim "/goals"
    Kada kliknem "Postavi cilj"
    I upišem "5.000" u "Iznos"
    Onda sheet traži barem 380 € mjesečno
    Kada zatvorim sheet
    Onda sheet je zatvoren

  Scenarij: iz Više otvorim godinu i listam kartice
    Zadano otvorim "/more"
    Kada kliknem "Godišnji pregled"
    Onda vidim karticu 1
    Kada kliknem "Sljedeća kartica"
    Onda vidim karticu 2
    Kada kliknem "Prethodna kartica"
    Onda vidim karticu 1

  Scenarij: Keks uplate prijatelja čekaju račun, svaka s kvačicom
    Zadano otvorim "/"
    Kada kliknem zadatak "Keks uplate"
    Onda sheet "Keks" ima gumbe "Spremi, Ništa od ovoga"
    I prva kvačica u sheetu je uključena
    I vidim tekst "tvoj dio računa je"
    Kada zatvorim sheet
    Onda sheet je zatvoren

  Scenarij: Pitaj pokazuje primjere i ne šalje prazno pitanje
    Zadano otvorim "/"
    Kada kliknem polje Pitaj
    Onda polje "Pitanje" je u fokusu
    I vidim gumb "Gdje najviše trošim"
    I gumb "Pitaj" je isključen
    Kada zatvorim sheet
    Onda sheet je zatvoren

  Scenarij: prečaci s ikone otvaraju Pitaj i ručni unos
    Zadano otvorim "/?ask=1"
    Onda otvoren je sheet "Pitaj"
    Kada otvorim "/transactions?add=1"
    Onda otvoren je sheet "Novi unos"
    I manifest nudi prečace "/?ask=1, /transactions?add=1"

  Scenarij: API odbija prekratko pitanje i nosi prijedloge
    Onda pitanje "a" API odbija s 422
    I kategorije iz API-ja uključuju "people"
    I transakcije iz API-ja nose "suggested_category_id, category_source"
