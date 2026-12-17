# vwlink

Låter en AI-agent med lokalt skal (Grok Bot, Claude Code m.fl.) läsa och ändra den ritning som är öppen i Vectorworks 2026 och senare. Agenten kör `py -3 vwlink.py <kommando>` och får JSON tillbaka. I Vectorworks startar man kopplingen med **Tools > Grok Link** eller **Tools > Claude Link** och stänger den med **Stop**.

- [GROK.md](GROK.md): hela referensen, med kommandon, fallgropar, installation i nya Vectorworks-versioner och hur man uppdaterar.
- [claude-code/SKILL.md](claude-code/SKILL.md): skillen för Claude Code. Installeras med `py -3 vwlink.py skill`.
- `py -3 vwlink.py install`: lägger in Grok Link och Claude Link i den nyaste Vectorworks-versionen. Vectorworks ska vara stängt.
- `py -3 -m unittest test_vwlink -v`: tester som inte behöver Vectorworks.

Grenar: `main` är den version som används. `grok` och `claude-code` är respektive agents arbetsgrenar.

Kräver Windows och Python 3 (`py -3`), bara standardbiblioteket. `vectorworks/Grok Link.vsm` och `vectorworks/Claude Link.vsm` pekar på `C:\Users\disiv\Desktop\Claude\vwlink`. Ligger mappen någon annanstans måste raden ändras i Vectorworks Plug-in Manager (se GROK.md).
