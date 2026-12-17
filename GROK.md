# vwlink: AI ↔ Vectorworks (2026 och 2027)

Med vwlink kan en AI-agent (Grok Bot, Claude Code eller en annan agent med ett lokalt skal) läsa och ändra den ritning som användaren har öppen i Vectorworks. Agenten kör ett kommando och får JSON tillbaka.

`<vwlink>` betyder nedan mappen där den här filen ligger.

## För användaren: starta och stoppa

1. Öppna ritningen i Vectorworks.
2. Välj **Tools > Grok Link** (Grok) eller **Tools > Claude Link** (Claude Code). De startar samma lyssnare och skiljer sig bara i fönstrets namn och text.
   - Saknas kommandot: kör `py -3 <vwlink>\vwlink.py install` med Vectorworks stängt (se [Ny Vectorworks-version](#ny-vectorworks-version)).
   - Eller välj **Tools > Plug-ins > Run Script...** och sedan `<vwlink>\vectorworks\vwlink_listen.py`.
3. Ett fönster med kommandots namn öppnas. Agenten kan styra Vectorworks så länge det är öppet. Du kan inte rita själv under tiden.
4. Tryck **Stop** när agenten är klar. Då har du ritningen igen.

## Så kör du kommandon

```
py -3 <vwlink>\vwlink.py <kommando> [...]
```

- Använd `py -3 ...\vwlink.py` och inte `vwlink.cmd`. En .cmd-fil klipper argument vid radbrytning och tolkar `%`, `^`, `&` och `|`.
- Börja alltid med `ping`.
- Får du exitkod 2 och "Vectorworks lyssnar inte": be användaren starta Grok Link eller Claude Link enligt stegen ovan.
- Säg till användaren när du är klar, så att hen kan trycka Stop.

Svaret är alltid JSON: `{"ok": true, "value": ...}` eller `{"ok": false, "error": ..., "traceback": ...}`. `stdout` innehåller det din kod skrev ut med `print`.

Vectorworks egna skriptfel, till exempel "object has zero size", blir inga Python-fel. De samlas i `%APPDATA%\Nemetschek\Vectorworks\<år>\ErrorOut.txt` och visas för användaren först när hen trycker Stop. Kontrollera därför resultatet med `get` eller `objects` efter en ändring.

Exitkoder: 0 ok, 1 jobbet gav fel, 2 Vectorworks lyssnar inte, svarade inte eller kör en annan version av lyssnaren. Varje kommando tar `--timeout SEKUNDER` (standard 30).

## Kommandon

| Kommando | Vad det gör |
|---|---|
| `ping` | Svarar Vectorworks? Ritningens namn, Vectorworks-version och CLI-version. |
| `info` | Enheter (`units`, t.ex. mm), lager, antal klasser och objekt. |
| `layers` | Alla lager: typ, synlighet, aktivt, antal objekt. |
| `classes` | Alla klasser. |
| `objects [--layer L] [--class C] [--plugin P] [--type N] [--selected] [--shallow] [--limit 500]` | Objekt med uuid, typ, namn, klass, lager och `bbox`. Går in i grupper om du inte anger `--shallow`. |
| `fixtures [--layer L] [--fields a,b \| all] [--empty]` | Spotlight-armaturer (Lighting Device) med position, rotation och de viktigaste fälten. |
| `get UUID [--all]` | Ett objekt med alla poster och fält. `--all` tar med tomma fält. |
| `set UUID "Fält=Värde" ... [--record R]` | Sätter fält i objektets plugin-post, eller i posten R. Objektet räknas om efteråt. |
| `select UUID ...` | Markerar objekten så att användaren ser dem. |
| `move DX DY UUID ...` | Flyttar objekten. |
| `run FIL.py`, `run -` (kod på stdin) eller `run -c "kod"` `[--arg namn=värde ...]` | Kör Python i Vectorworks. Se nedan. |
| `save SÖKVÄG.vwx [--overwrite]` | Sparar ritningen. Fungerar som Spara som: den öppna ritningen blir den nya filen. |
| `publish NAMN MAPP` | Kör en sparad publicering (File > Publish), t.ex. PDF:er, till en mapp. |
| `vs-find TEXT` | Söker bland Vectorworks `vs`-funktioner på namn. |
| `vs-help NAMN` | Visar Vectorworks egen dokumentation för en funktion. |
| `install [--year ÅR] [--workspace NAMN]` | Lägger in Grok Link och Claude Link i en Vectorworks-version. Se nedan. |
| `skill` | Installerar eller uppdaterar Claude Code-skillen från `claude-code\SKILL.md`. |

Mått och koordinater anges i ritningens enheter (se `info.units`). `bbox` är `[xmin, ymin, xmax, ymax]`. Typnummer: 2 linje, 3 rektangel, 4 oval, 5 polygon, 6 båge, 10 text, 11 grupp, 15 symbol, 21 polylinje, 86 plugin-objekt.

## Rita och ändra med `run`

Koden körs i Vectorworks egen Python (3.9 i Vectorworks 2026, 3.14 i 2027). Där finns:

- `vs` och `args` (en dict från `--arg`).
- Hjälpfunktionerna `_find(uuid)`, `_walk(layer=None)`, `_obj(h)`, `_plugin(h)`, `_records(h)`, `_layers()` och `_location(h)`.

Svaret är variabeln `result` om koden sätter den, annars värdet av sista raden. Kod med flera rader skriver du till en .py-fil (UTF-8) och kör med `run fil.py`. Du kan också skicka den på stdin med `run -`. Exempel på en fil:

```python
vs.Rect((0, 0), (2000, 1000))
h = vs.LNewObj()
vs.SetName(h, "Scen")
result = vs.GetObjectUuid(h)
```

## Fallgropar (testade i Vectorworks 2026)

- **Dialogrutor stoppar allt.** En vs-funktion som öppnar en dialog låser jobbet tills användaren klickar. Exempel: `CreateCustomObject`, `DoMenuTextByName`, `AlrtDialog`, `AcquireExportPDFSettingsAndLocation` och `ExportDXFDWG`.
  - Skapa plugin-objekt med `vs.CreateCustomObjectN(namn, (x, y), rotation, False)`, inte `CreateCustomObject`.
  - Får du "Vectorworks kör fortfarande jobbet": be användaren titta i Vectorworks efter en öppen dialog.
- **Armaturadress:** Spotlight räknar senare fram `Universe`, `DMX Address` och `Absolute Address` ur `UniverseAddress` (t.ex. `3/102`). Det sker till exempel när ritningen sparas.
  - `set` håller alla fyra i takt när du sätter något av dem. Använd `set` för adresser.
  - Sätter du dem i `run`, sätt alla fyra själv. Annars nollas adressen.
- Fältvärden är alltid text. Tal kan komma med svenskt decimalkomma, till exempel `1,5e03`.
- `vs.GetName` svarar `"none"` när objektet saknar namn. vwlink tar bort det.
- Många funktioner saknar dokumentation i `vs-help`. Den officiella referensen finns här: `https://github.com/Vectorworks/developer-scripting/tree/main/Function%20Reference/Functions` (en fil per funktion, `<Namn>.md`).
- **Export:**
  - Sparning och publicering fungerar utan dialog.
  - DWG och MVR går inte att exportera från skript i Vectorworks 2026, eftersom de alltid öppnar en dialog. Be användaren köra File > Export.
  - Behöver du armaturdata som tabell, ta den från `fixtures` och skriv själv till CSV.
- **Spara inte över användarens fil** utan att fråga. Spara hellre under ett nytt namn, och kom ihåg att den öppna ritningen då byter namn.

## Ny Vectorworks-version

Grok Link och Claude Link består av två delar var i Vectorworks användarmapp (`%APPDATA%\Nemetschek\Vectorworks\<år>`):

- **Kommandot:** `Plug-ins\Grok Link.vsm` och `Plug-ins\Claude Link.vsm`, kopior av filerna i `<vwlink>\vectorworks`. Båda kör `vwlink_listen.py` direkt ur `<vwlink>`, så uppdateringar av lyssnaren slår igenom utan ominstallation. Lyssnaren tar sitt namn från kommandot (`vs.GetPluginInfo()`).
- **Menyraden:** i arbetsytan `Workspaces\Spotlight.vww`, under Tools.

`Claude Link.vsm` är `Grok Link.vsm` med bara namnet utbytt (två fält om 64 byte). Testerna kontrollerar det.

Vid bytet från 2026 till 2027 flyttade Migration Manager med arbetsytan men inte .vsm-filerna. Inställningarna i 2027 pekade dessutom på Vectorworks original-arbetsyta i Program Files i stället för kopian, och arbetsytan hade blandade radslut. Så här gör du i en ny version, eller om kommandona saknas i Tools:

1. Starta den nya versionen en gång, så att användarmappen skapas. Stäng den sedan.
2. Kör `py -3 <vwlink>\vwlink.py install`. Utan `--year` väljs den nyaste installerade versionen. Ange `--workspace` om arbetsytan inte heter Spotlight.
3. Starta Vectorworks och välj Tools > Grok Link eller Tools > Claude Link.

`install` ändrar bara det som saknas. Den kopierar kommandona, lägger in menyraderna och pekar om inställningen `defaultWorkspace` (i `Settings\Vectorworks Preferences.xml`) till kopian av arbetsytan. Arbetsytan och inställningarna säkerhetskopieras först (`.fore-vwlink-<tid>`). Använder Vectorworks en annan arbetsyta varnar `install` i `warnings`. Kommandot varnar om en .vsm pekar på en annan mapp än `<vwlink>`. Har mappen flyttats: ändra raden i Plug-in Manager (Tools > Plug-ins > Plug-in Manager > Grok Link > Edit Script), gör samma sak för Claude Link och kopiera sedan filerna till `<vwlink>\vectorworks`.

Testat 2026-12-17 i Vectorworks 2027 (32.2, Python 3.14.5): `install`, `ping`, `info`, `fixtures` och `run`, även felfall, med Grok Link. Claude Link är testat med `ping`, `info` och `run`. Skrivande kommandon är bara testade i 2026. Kör `ping` (den visar versionerna) och ett läsande kommando efter varje ny installation.

## Uppdatera vwlink

Repot har tre grenar:

- `main`: den version som används.
- `grok`: Groks ändringar.
- `claude-code`: Claude Codes ändringar.

Varje agent arbetar i sin egen gren. Användaren bestämmer vad som slås ihop till `main`.

- **Nya eller ändrade kommandon:** ändra `COMMANDS` (och `main()`) i `vwlink.py`. Det gäller direkt, utan omstart av Vectorworks.
- **Ändringar i `vectorworks/vwlink_listen.py`:**
  - Höj `PROTOCOL` i både lyssnaren och `vwlink.py`. Då säger CLI:t till om den gamla lyssnaren fortfarande kör.
  - Användaren trycker Stop och väljer Tools > Grok Link eller Claude Link igen.
  - Lyssnaren ska vara ren ASCII och fungera i Python 3.9 och 3.14.
- **Claude Code-skillen:** ändra `claude-code\SKILL.md` och kör `vwlink.py skill`.
- **Testa före commit:** `py -3 -m unittest test_vwlink -v` i `<vwlink>`. Testerna behöver inte Vectorworks. Prova sedan i en tom testritning, inte i användarens riktiga ritning.
- **Pusha bara när användaren säger till.**
