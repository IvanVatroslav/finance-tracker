# language: hr
Mogućnost: Svakodnevni ekrani
  Ono što otvaram svaki dan: Pregled, transakcije, Analiza, Mjesečni pregled. Ovdje se samo gleda.

  Scenarij: otvorim aplikaciju i odmah vidim kako stojim ovaj mjesec
    Zadano otvorim "/"
    Onda vidim iznos u eurima
    I navigacija ima "Pregled, Transakcije, Analiza, Mjesečni, Više"

  Scenarij: zadatak "bez kategorije" vodi na filtriranu listu
    Zadano otvorim Pregled za mjesec od prije 1 mjeseca
    Kada kliknem zadatak bez kategorije
    Onda adresa sadrži "uncategorized=1"
    I filter "Treba pogledati" je uključen

  Scenarij: lista po danima s pretragom i filterima
    Zadano otvorim "/transactions"
    Onda vidim naslov "Transakcije"
    I vidim polje "Pretraga"
    I vidim gumb "Sve"
    I vidim gumb "Treba pogledati"

  Scenarij: sheet s kategorijama ima velike gumbe i zatvara se Escapeom
    Zadano otvorim transakcije s pretragom "lidl" za mjesec od prije 1 mjeseca
    Kada otvorim prvu transakciju
    Onda sheet nudi kategorije "Namirnice, Osobe"
    I gumb "Namirnice" je visok barem 44 px
    I sheet nudi "Za sve transakcije trgovca" bez kvačice
    I sheet kaže "Vrati na „bez kategorije“"
    Kada zatvorim sheet
    Onda sheet je zatvoren

  Scenarij: prijedlog modela je u listi i prvi u sheetu
    Zadano otvorim transakcije koje treba pogledati za mjesec od prije 1 mjeseca
    Onda prva transakcija ima oznaku "prijedlog: Kupovina"
    Kada otvorim prvu transakciju
    Onda vidim tekst "vjerojatno (prijedlog modela)"

  Scenarij: Analiza mijenja tablicu s razdobljem i grupiranjem
    Zadano otvorim "/analysis"
    Kada zapamtim tablicu
    I odaberem razdoblje "Zadnjih 12 mjeseci"
    Onda tablica se promijenila
    Kada kliknem karticu "po trgovcu"
    Onda prvi stupac tablice je "Trgovac"

  Scenarij: svi trgovci s Pregleda otvaraju se u Analizi za taj mjesec, a traka ostaje na svom
    Zadano otvorim Pregled za mjesec od prije 2 mjeseca
    Kada kliknem poveznicu odjeljka "Najveći trgovci"
    Onda Analiza pokazuje trgovce mjeseca od prije 2 mjeseca
    I ne vidim naslov "Ponavljajući troškovi"
    Kada se vratim natrag
    Onda u traci je odabran mjesec od prije 2 mjeseca

  Scenarij: Mjesečni pregled za prošli mjesec ima zadanu strukturu
    Zadano otvorim "/recap"
    Onda vidim naslove "Ukratko, Što se pomaknulo, Ponavljajući troškovi, Neobično, 3 konkretne akcije"
    I akcija "Glovo" vodi na tog trgovca

  Scenarij: Mjesečni otvara zadnji mjesec s pregledom, ostali ekrani ostaju na ovom mjesecu
    Zadano otvorim Pregled za mjesec od prije 2 mjeseca
    Kada kliknem "Mjesečni"
    Onda u traci je odabran mjesec od prije 1 mjeseca
    I vidim naslov "Ukratko"
    Kada u traci odaberem mjesec od prije 0 mjeseca
    Onda vidim tekst "Za ovaj mjesec još nema pregleda"
    Kada kliknem "Pregled"
    Onda u traci je odabran mjesec od prije 2 mjeseca

  Scenarij: akcija iz Mjesečnog otvara mjesec pregleda, a ostali ekrani ostaju na svom mjesecu
    Zadano otvorim Pregled za mjesec od prije 2 mjeseca
    Kada kliknem "Mjesečni"
    I kliknem akciju "Glovo"
    Onda adresa sadrži "month="
    I u traci je odabran mjesec od prije 1 mjeseca
    Kada osvježim stranicu
    Onda u traci je odabran mjesec od prije 1 mjeseca
    Kada se vratim natrag
    I kliknem "Pregled"
    Onda u traci je odabran mjesec od prije 2 mjeseca
    Kada osvježim stranicu
    Onda u traci je odabran mjesec od prije 2 mjeseca

  Scenarij: na mobitelu nijedan ekran ne skrola vodoravno
    Onda ekrani "/, /transactions, /analysis, /analysis?by=merchant, /more, /goals, /recap, /settings, /events, /anomalies, /investments, /year" nemaju vodoravni skrol

  Scenarij: na podstranici povučem s lijevog ruba i vratim se
    Zadano otvorim "/more"
    Kada kliknem "Neobično"
    I vidim naslov "Neobično"
    I povučem prstom s lijevog ruba
    Onda adresa završava s "/more"

  Scenarij: kalendar u Analizi ne skriva potrošnju dana kad stigne povrat
    Onda u kalendaru Analize dan s povratom pokazuje potrošnju, ne neto

  Scenarij: mjesec odabran u traci nikad ne ostaje pod oznakom godine
    Zadano otvorim "/"
    Kada u traci odaberem mjesec koji je napola pod oznakom godine
    Onda odabrani mjesec u traci nije pod oznakom godine

  Scenarij: na širokom ekranu traka mjeseci je iznad zaglavlja, a sheet je dijalog na sredini
    Zadano ekran je širok 1280 px
    I otvorim "/transactions"
    Onda traka mjeseci je iznad zaglavlja
    I u traci je odabran mjesec od prije 0 mjeseca
    Kada u traci odaberem mjesec od prije 1 mjeseca
    Onda u traci je odabran mjesec od prije 1 mjeseca
    Kada kliknem "Novi unos"
    Onda sheet je dijalog na sredini ekrana

  Scenarij: kategorije se zbrajaju u veliki broj, a promjena znači isto na svakom ekranu
    Zadano otvorim "/"
    Onda redovi po kategorijama zbrajaju se u veliki broj
    I promjena za "Restorani i kafići" ista je na Pregledu i u Analizi
    I promjena za "Namirnice" ista je na Pregledu i u Analizi

  Scenarij: kartice, poveznice odjeljaka i akcije pregleda su veće od prsta
    Onda na "/analysis" je svaki "main .tabs button" barem 44 px u oba smjera
    I na "/" je svaki "main .section-head a" barem 44 px u oba smjera
    I na "/recap" je svaki "main ol a" visok barem 44 px
