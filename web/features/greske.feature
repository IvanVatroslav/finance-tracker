# language: hr
Mogućnost: Greške i povratak
  Kad poslužitelj ne odgovori, ekran to kaže umjesto sadržaja i nudi ponovni pokušaj;
  nikad ne tvrdi da nema potrošnje.

  Scenarij: Pregled bez poslužitelja kaže grešku, ne "nema potrošnje"
    Zadano poslužitelj ne odgovara
    I otvorim "/"
    Onda vidim grešku s gumbom "Pokušaj ponovno"
    I ne vidim tekst "Nema potrošnje"
    I ne vidim naslov "Zadnjih 6 mjeseci"
    Kada poslužitelj opet radi
    I kliknem "Pokušaj ponovno"
    Onda vidim iznos u eurima
    I ne vidim grešku

  Scenarij: transakcije bez poslužitelja kažu grešku, ne "nema transakcija"
    Zadano poslužitelj ne odgovara
    I otvorim "/transactions"
    Onda vidim grešku s gumbom "Pokušaj ponovno"
    I ne vidim tekst "Nema transakcija"

  Scenarij: natrag zatvara sheet i ostaje na ekranu
    Zadano otvorim "/more"
    Kada kliknem "Ciljevi"
    I kliknem "Postavi cilj"
    Onda otvoren je sheet "Novi cilj"
    Kada se vratim natrag
    Onda sheet je zatvoren
    I adresa završava s "/goals"
    Kada se vratim natrag
    Onda adresa završava s "/more"

  Scenarij: sheet zatvoren dodirom ne ostavlja korak u povijesti
    Zadano otvorim "/more"
    Kada kliknem "Ciljevi"
    I kliknem "Postavi cilj"
    I dodirnem pokraj sheeta
    Onda sheet je zatvoren
    I adresa završava s "/goals"
    Kada se vratim natrag
    Onda adresa završava s "/more"

  Scenarij: povlačenje s lijevog ruba prvo zatvara sheet
    Zadano otvorim "/more"
    Kada kliknem "Ciljevi"
    I kliknem "Postavi cilj"
    I povučem prstom s lijevog ruba
    Onda sheet je zatvoren
    I adresa završava s "/goals"

  Scenarij: nakon ponovnog pokušaja Pregled ne kaže "Sve je razvrstano" dok Keks uplate čekaju
    Zadano poslužitelj ne odgovara
    I otvorim "/"
    Onda vidim grešku s gumbom "Pokušaj ponovno"
    Kada poslužitelj opet radi
    I kliknem "Pokušaj ponovno"
    Onda vidim tekst "Keks uplate"
    I ne vidim tekst "Sve je razvrstano"

  Scenarij: Neobično bez poslužitelja pokazuje grešku bez naslova odjeljaka
    Zadano poslužitelj ne odgovara
    I otvorim "/anomalies"
    Onda vidim grešku s gumbom "Pokušaj ponovno"
    I ne vidim naslov "Kategorije iznad prosjeka"
    I ne vidim naslov "Neobično velike transakcije"
    I ne vidim naslov "Pretplate"
