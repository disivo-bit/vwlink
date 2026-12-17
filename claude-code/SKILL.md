---
name: vwlink
description: Läsa och ändra ritningen som är öppen i Vectorworks via vwlink-CLI:t (samma koppling som Grok Bot använder). Använd när användaren nämner Vectorworks, ritningen, .vwx, lager, klasser, armaturer, Spotlight, Lighting Device, DMX-adresser, Claude Link, Grok Link eller vwlink, eller vill rita, flytta, räkna, exportera eller spara något i Vectorworks. Använd också när vwlink själv ska ändras, testas, pushas eller installeras i en ny Vectorworks-version.
---

# vwlink för Claude Code

vwlink-mappen: `{VWLINK}`

Referensen är `{VWLINK}\GROK.md`: kommandon, JSON-format, fallgropar, uppdatering och nya Vectorworks-versioner. Läs den innan första kommandot i en session. Den här filen tar bara upp det som skiljer för Claude Code.

## Styra Vectorworks

1. `py -3 "{VWLINK}\vwlink.py" ping`. Exitkod 2 betyder att lyssnaren inte kör (eller är en gammal version). Be då användaren välja **Tools > Claude Link** i Vectorworks och vänta på svar. Grok Link startar samma lyssnare, så det går också bra. Starta den inte själv med datorstyrning.
2. Kod med flera rader: skriv en .py-fil i scratchpad-mappen och kör `run <fil>`. Använd inte `vwlink.cmd`.
3. Läsa går alltid bra. Ändringar i användarens riktiga ritning: gör det användaren bad om, inget mer. Spara aldrig över ritningen utan att fråga.
4. Ett jobb som hänger ("Vectorworks kör fortfarande jobbet") är nästan alltid en dialogruta i Vectorworks. Be användaren titta. Datorstyrning bara om användaren ber om det.
5. Säg till när du är klar, så att användaren kan trycka **Stop** i fönstret Claude Link.

## Ändra vwlink

- Repo: GitHub `disivo-bit/vwlink`. Claude Code arbetar i grenen `claude-code`, Grok i `grok`. `main` är den version som används. Slå inte ihop till `main` och pusha inte utan att användaren säger till.
- Kör `py -3 -m unittest test_vwlink -v` i `{VWLINK}` före varje commit. Testerna behöver inte Vectorworks.
- Ändras `vectorworks\vwlink_listen.py`: höj `PROTOCOL` i både lyssnaren och `vwlink.py`. Lyssnaren ska vara ren ASCII och fungera i Python 3.9 och 3.14. Användaren måste trycka Stop och starta Claude Link igen.
- Prova skrivande kommandon i en ny tom ritning (File > New), aldrig i användarens ritning.
- Ny Vectorworks-version: `py -3 "{VWLINK}\vwlink.py" install [--year ÅR]` med Vectorworks stängt.
- Den här skillen installeras från `claude-code\SKILL.md` med `py -3 "{VWLINK}\vwlink.py" skill`. Ändra mallen där och kör kommandot igen. Ändra inte kopian i `~\.claude\skills`.
