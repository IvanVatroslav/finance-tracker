# language: hr
Mogućnost: Neobično i značka na Više
  Otvoreni signali ovog mjeseca vide se na kartici Više; "U redu" ih smanji, "Poništi" vrati.
  Stariji otvoreni signali ostaju u Neobičnom, ali značku ne pale.

  Scenarij: signal ovog mjeseca označim s U redu, značka na Više ga više ne broji, pa poništim
    Zadano otvorim "/"
    Onda Više broji otvorene signale ovog mjeseca iz API-ja
    Kada otvorim "/more"
    Onda redak Neobično broji iste signale
    Kada otvorim "/anomalies"
    I prvi signal ovog mjeseca označim s U redu
    Onda Više broji jedan signal manje
    Kada kliknem "Poništi"
    Onda Više opet broji sve otvorene signale

  Scenarij: otvoreni signal iz prošlog mjeseca stoji u Neobičnom, ali ne pali značku
    Zadano otvorim "/anomalies"
    Onda vidim otvorene signale iz prošlih mjeseci
    I Više broji otvorene signale ovog mjeseca iz API-ja
