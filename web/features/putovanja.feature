# language: hr
Mogućnost: Putovanja i projekti
  Zadam ime i dane, aplikacija ponudi sve potrošeno u tim danima osim onoga što ide i kod kuće,
  a ja odznačim što ne pripada. Kod kuće idu samo pretplate, naknade i režije (vlasnik, 24. 9.),
  pa Lidl i benzin iz tih dana ulaze u ponudu.

  Scenarij: vikend na Visu, bez jedne stavke, pa ga obrišem
    Zadano otvorim "/events"
    Kada kliknem "Dodaj putovanje ili projekt"
    I upišem "Vis" u "Naziv"
    I odaberem dane putovanja od 16. do 18. prošlog mjeseca
    I kliknem "Spremi"
    Onda vidim naslov "Vis"
    I ukupno je "314 €"
    Kada odznačim "Konoba Vis"
    Onda ukupno je "250 €"
    Kada kliknem "Uredi"
    I potvrdim i kliknem "Obriši"
    Onda vidim tekst "Dodaj putovanje ili projekt"
