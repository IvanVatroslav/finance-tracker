# language: hr
Mogućnost: Ciljevi štednje
  Cilj se mjeri od današnjeg stanja; dok ga upisujem vidim koliko treba mjesečno.

  Scenarij: postavim cilj i uklonim ga
    Zadano otvorim "/goals"
    Kada kliknem "Postavi cilj"
    I upišem "Ljetovanje" u "Naziv"
    I upišem "1.200" u "Iznos"
    Onda vidim tekst "mjesečno"
    Kada kliknem "Spremi"
    Onda vidim tekst "Ljetovanje"
    Kada otvorim cilj "Ljetovanje"
    I kliknem "Ukloni cilj"
    Onda ne vidim tekst "Ljetovanje"
