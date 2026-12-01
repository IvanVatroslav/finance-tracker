# language: hr
Mogućnost: Postavke
  Veze, pregledi, izgled i tvoji podaci. Što scenarij promijeni, vrati na staro;
  brisanje se nikad ne pokreće.

  Scenarij: iz Više otvorim Postavke i vidim banku i broker
    Zadano otvorim "/more"
    Kada kliknem "Postavke"
    Onda vidim naslov "Postavke"
    I kartica banke pokazuje račune i suglasnost iz API-ja
    I kartica "Trading 212" kaže "1.480 € · 1 pozicija"
    I kartica "Trading 212" kaže "Otvori Ulaganja"

  Scenarij: Revolut još nije povezan, a Poveži banku traži prijavu baš u tu banku
    Zadano prijava u banku je zamijenjena povratkom u aplikaciju
    I otvorim "/settings"
    Onda kartica "Revolut" kaže "nije povezana"
    Kada u kartici "Revolut" kliknem "Poveži banku"
    Onda vidim tekst "Banka je povezana. Povlačim transakcije"
    I vidim tekst "Računi u drugim valutama nisu povezani"
    I prijava je tražena samo za banku "REVOLUT"

  Scenarij: preimenujem i sakrijem račun, stanje ga ne broji, pa sve vratim
    Zadano otvorim "/goals"
    Onda vidim tekst "računi 7.991 € + broker"
    Kada otvorim "/settings"
    I otvorim red "Tekući račun"
    I upišem "Plaća" u "Naziv računa"
    I označim kvačicu "Sakrij račun"
    I kliknem "Spremi"
    Onda račun "Plaća" je skriven
    Kada otvorim "/goals"
    Onda vidim tekst "računi – + broker"
    Kada otvorim "/settings"
    I otvorim red "Plaća"
    I ispraznim polje "Naziv računa"
    I odznačim kvačicu "Sakrij račun"
    I kliknem "Spremi"
    Onda račun "Tekući račun" nije skriven
    Kada otvorim "/goals"
    Onda vidim tekst "računi 7.991 € + broker"

  Scenarij: promijenim kad stiže mjesečni pregled, Spremi to zapiše, Odustani ne, pa vratim
    Zadano otvorim "/settings"
    Onda red "Mjesečni pregled" kaže "Stiže 1. u mjesecu u 7:00"
    Kada otvorim red "Mjesečni pregled"
    I u sheetu odaberem "prvi radni dan"
    I u sheetu odaberem "17:00"
    Onda sheet kaže "Stiže prvi radni dan u 17:00 po Zagrebu"
    I sheet kaže "Vikendi i hrvatski blagdani se preskaču"
    Kada kliknem "Spremi"
    Onda sheet je zatvoren
    I red "Mjesečni pregled" kaže "Stiže prvi radni dan u 17:00"
    Kada otvorim "/settings"
    Onda red "Mjesečni pregled" kaže "Stiže prvi radni dan u 17:00"
    Kada otvorim red "Mjesečni pregled"
    I u sheetu odaberem "1. u mjesecu"
    I kliknem "Odustani"
    Onda sheet je zatvoren
    Kada otvorim "/settings"
    Onda red "Mjesečni pregled" kaže "Stiže prvi radni dan u 17:00"
    Kada otvorim red "Mjesečni pregled"
    I u sheetu odaberem "1. u mjesecu"
    I u sheetu odaberem "7:00"
    I kliknem "Spremi"
    Onda sheet je zatvoren
    Kada otvorim "/settings"
    Onda red "Mjesečni pregled" kaže "Stiže 1. u mjesecu u 7:00"

  Scenarij: tema: tamna ostaje nakon osvježavanja, Kao sustav prati uređaj
    Zadano otvorim "/settings"
    Onda tema "Svijetla" je odabrana
    Kada odaberem temu "Tamna"
    Onda stranica je tamna
    Kada otvorim "/settings"
    Onda tema "Tamna" je odabrana
    I stranica je tamna
    Kada odaberem temu "Svijetla"
    Onda stranica je svijetla
    Kada uređaj prijeđe u tamni način
    Onda stranica je svijetla
    Kada odaberem temu "Kao sustav"
    Onda stranica nema svoju temu
    I stranica je tamna
    Kada uređaj prijeđe u svijetli način
    Onda stranica je svijetla

  Scenarij: preuzmem sve svoje podatke kao JSON, bez ijedne promjene
    Zadano pratim zahtjeve koji mijenjaju podatke
    I otvorim "/settings"
    Kada preuzmem sve svoje podatke
    Onda preuzeta datoteka "financier-podaci.json" nosi moje račune i transakcije
    I nijedan zahtjev nije mijenjao podatke

  Scenarij: brisanje ne prima krivu e-mail adresu i ništa ne šalje
    Zadano brisanje podataka je zaključano
    I otvorim "/settings"
    Kada otvorim red "Obriši sve moje podatke"
    I upišem "netko@drugi.hr" u "Potvrda e-mailom"
    Onda gumb "Obriši zauvijek" je isključen
    Kada upišem "bdd@financier.test" u "Potvrda e-mailom"
    Onda gumb "Obriši zauvijek" je uključen
    Kada kliknem "Odustani"
    Onda sheet je zatvoren
    I brisanje nije ni pokušano
    I brisanje s adresom "netko@drugi.hr" API odbija s 422

  Scenarij: postavke pregleda ne stignu: greška s ponovnim pokušajem, ne izmišljeni dan
    Zadano poslužitelj ne vraća postavke
    I otvorim "/settings"
    Onda vidim grešku s gumbom "Pokušaj ponovno"
    I ne vidim tekst "1. u mjesecu"
    Kada poslužitelj opet radi
    I kliknem "Pokušaj ponovno"
    Onda red "Mjesečni pregled" kaže "Stiže 1. u mjesecu u 7:00"
    I ne vidim grešku
