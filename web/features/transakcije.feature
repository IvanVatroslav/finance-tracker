# language: hr
Mogućnost: Transakcije, kategorije i jednokratni trošak
  Plaćanje koje nijedno pravilo ne pozna čeka kategoriju; biram je jednom dodirom i mogu poništiti.
  Veliki jednokratni trošak označim da ne kvari prosjeke.

  Scenarij: nepoznatom obrtu dam kategoriju i poništim
    Zadano otvorim transakcije s pretragom "zvonko" za mjesec od prije 1 mjeseca
    Kada otvorim prvu transakciju
    I odaberem kategoriju "Popravci"
    Onda prva transakcija ima oznaku "Popravci"
    I prva transakcija ima oznaku "ručno"
    Kada kliknem "Poništi"
    Onda prva transakcija ima oznaku "Bez kategorije"

  Scenarij: na širokom ekranu transakcija se otvara u oknu desno, Escape ga zatvara i vraća fokus na redak
    Zadano ekran je širok 1280 px
    I otvorim transakcije s pretragom "zvonko" za mjesec od prije 1 mjeseca
    Kada otvorim prvu transakciju u oknu
    Onda okno stoji desno od liste, bez sheeta
    Kada u oknu odaberem kategoriju "Popravci"
    Onda prva transakcija ima oznaku "Popravci"
    I poruka nudi "Poništi"
    I fokus je na prvoj transakciji
    Kada kliknem "Poništi"
    Onda prva transakcija ima oznaku "Bez kategorije"
    Kada otvorim prvu transakciju u oknu
    I pritisnem Escape
    Onda okno je zatvoreno
    I fokus je na prvoj transakciji

  Scenarij: jednokratni trošak se sprema odmah, a Poništi ga vraća
    Zadano otvorim transakcije s pretragom "auto kuca" za mjesec od prije 3 mjeseca
    Kada otvorim prvu transakciju
    I uključim "Jednokratni trošak"
    I kliknem "Poništi"
    Onda prekidač "Jednokratni trošak" je isključen
    Kada zatvorim sheet
    Onda prva transakcija nema oznaku "jednokratno"
    Kada otvorim transakcije s pretragom "auto kuca" za mjesec od prije 3 mjeseca
    Onda prva transakcija nema oznaku "jednokratno"

  Scenarij: poruka o spremanju stoji iznad sheeta i nestane kad otvorim sljedeći
    Zadano otvorim transakcije s pretragom "auto kuca" za mjesec od prije 3 mjeseca
    Kada otvorim prvu transakciju
    I uključim "Jednokratni trošak"
    Onda poruka stoji iznad sheeta
    Kada zatvorim sheet
    I otvorim prvu transakciju
    Onda nema poruke
    Kada isključim "Jednokratni trošak"
    I zatvorim sheet
    Onda prva transakcija nema oznaku "jednokratno"

  Scenarij: kupnju auta označim kao jednokratni trošak
    Zadano otvorim transakcije s pretragom "auto kuca" za mjesec od prije 3 mjeseca
    Kada otvorim prvu transakciju
    I uključim "Jednokratni trošak"
    I zatvorim sheet
    Onda prva transakcija ima oznaku "jednokratno"
    Kada otvorim Pregled za mjesec od prije 3 mjeseca
    Onda vidim tekst "Od toga jednokratno 9.000 €"

  Scenarij: ručni unos ima jedan gumb Spremi, nova kategorija je zaseban korak
    Zadano otvorim "/transactions?add=1"
    Onda otvoren je sheet "Novi unos"
    I sheet nema gumb "Dodaj"
    Kada upišem "kava" u "Naziv"
    I u polju "Kategorija" odaberem "+ Nova kategorija…"
    Onda vidim polje "Nova kategorija"
    I sheet nema gumb "Spremi"
    Kada u sheetu kliknem "Natrag"
    Onda sheet "Novi unos" ima gumbe "Odustani, Spremi"
    I polje "Naziv" ima "kava"

  Scenarij: uz filtar trgovca gumb kaže što radi, ne u kojem je stanju
    Zadano otvorim "/"
    Kada kliknem "Lidl"
    Onda vidim gumb "pokaži sva razdoblja"
    Kada kliknem "pokaži sva razdoblja"
    Onda adresa sadrži "all=1"
    I vidim gumb "pokaži samo ovaj mjesec"
