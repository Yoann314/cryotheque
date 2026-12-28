<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="interface/logo-sombre.png">
  <img src="interface/logo.png" alt="Cryothèque logo" width="150">
</picture>

# Cryothèque

**See inside your lab freezers without opening them.**

A 3D inventory for freezers, fridges, nitrogen tanks and shelves, stored in plain Excel files.

[**Try the online demo**](https://yoann314.github.io/cryotheque/) · [**Download**](https://github.com/Yoann314/cryotheque/releases/latest) · [**AI and automation**](#connect-your-ai-assistant-or-your-scripts) · [User guide](docs/GUIDE-en.md) · [Guide en français](docs/GUIDE.md) · [**A bug, an idea?**](#a-bug-an-idea-write-to-me)

[![Tests, downloads and demo](https://github.com/Yoann314/cryotheque/actions/workflows/publier.yml/badge.svg)](https://github.com/Yoann314/cryotheque/actions/workflows/publier.yml)

<img src="docs/images/freezer.jpg" alt="A −80 °C freezer opened in 3D, with four shelves of racks" width="860">

</div>

## What it does

Open the freezer, pull out the rack, open the box, find the tube. The screen shows the same thing as the real
freezer, so anyone in the team can find a sample.

| **Look inside a −20 °C freezer** | **Pull out a rack** |
| --- | --- |
| <img src="docs/images/freezer-20.jpg" alt="A −20 °C freezer with named shelves, kits, bottles and clear drawers labelled with tape"> | <img src="docs/images/rack.jpg" alt="A rack pulled out of the −80 °C freezer, with coloured boxes inside"> |
| **Slide a drawer open** | **Open a box** |
| <img src="docs/images/drawer.jpg" alt="An open rack drawer: three boxes of tubes with their names on top, and two free places"> | <img src="docs/images/box.jpg" alt="A box of 50 mL tubes next to its table"> |
| **Take the small tubes out of a 50 mL tube** | **Lift a canister out of a nitrogen tank** |
| <img src="docs/images/falcon.jpg" alt="Nineteen labelled small tubes floating above an open 50 mL tube, and the same tubes as coloured tiles"> | <img src="docs/images/nitrogen.jpg" alt="A cane with five boxes lifted out of a nitrogen tank"> |

- **Four views of the same inventory:** 3D, 2D, list and Excel.
- **Your own equipment, made to measure:** build freezers, fridges, nitrogen tanks, cabinets and shelves by dragging in
  shelves, drawers and racks. Click a measurement to type it.
- **Names where you expect them:** click the name of a rack, a shelf or a drawer and write it in place. Fridge and −20 °C
  drawers get a strip of tape, like the real ones.
- **Move things as you would by hand:** drag a tube, a box, a rack, a drawer or a canister. Drop it on another one and the
  two swap places before your eyes. Boxes and cartons can be stacked.
- **All kinds of storage:** tube boxes, 15 and 50 mL tubes (even with small tubes inside), slides, plates, bags,
  bottles and kits.
- **Fast entry:** paste a table from Excel with its columns, type straight into the box, or click a free place to store
  a new box there.
- **Find anything:** search by name, address, tag, sample type or date.
- **Keeps the freezer in order:** check boxes in front of the freezer, get a warning when a stock runs low or a sample has
  passed its keep-until date, and see which boxes are empty or worth merging.
- **Looks after the equipment too:** a logbook for defrosting, nitrogen refills, service visits and breakdowns, with reminders.
- **Safe to use:** undo, full history, a backup before each change, and restore.
- **On your phone, even offline:** scan a code, take a copy of the inventory with you, and take tubes out or put them
  back in front of the freezer with no network at all. Back at the computer, you check each movement before it is saved.
  It opens in the phone's browser, with nothing to install, and the 3D view is there too.
- **On paper too:** A4 box maps, and labels with a QR code that any phone reads: name, location and date. Print them on
  Brady, Zebra, SATO, Brother, Dymo or Epson printers, directly or through a file for the label software.
- **Opens like an application:** its own window, its own icon, and a one-minute tour that lets you try things yourself.
- **Fast, even when full:** tested with 50,000 tubes. Changes show at once and saving finishes in the background.
- **Linked to Labguru, both ways:** a box can live in Cryothèque and in your electronic notebook. Compare the two, see
  what changed on each side, and bring them back in line. You can also record tubes in an experiment.
- **Ready for AI and scripts:** connect an AI assistant through [MCP](#connect-your-ai-assistant-or-your-scripts), or
  drive everything from the command line with JSON output.
- **Six languages:** English, French, German, Spanish, Simplified Chinese and Korean.

<img src="docs/images/phone.jpg" alt="Three phone screens: recent boxes and equipment, the open −80 °C freezer in 3D, and a coloured box map with a tube and its Take out button">

### Labels you see before you print

<img src="docs/images/labels.jpg" alt="The labels page: the tubes to print, the sheet or printer, what goes on the label, and the real label with its QR code" width="860">

## A bug, an idea? Write to me

**Cryothèque gets better thanks to the people who use it.** If something breaks, looks wrong or is missing, please tell me,
even in two lines:

- **In the program or the [online demo](https://yoann314.github.io/cryotheque/):** click **A bug, an idea?** at the top of the
  screen (on a phone: **More › Write to the author**). No account needed, and the message comes straight to me. Nothing from your
  inventory is sent.
- **On GitHub:** open an [issue](https://github.com/Yoann314/cryotheque/issues) if you would rather discuss it in public.

## Try it

### In your browser

Open the [online demo](https://yoann314.github.io/cryotheque/) on a computer or a phone. It is the real program with a
fictional lab: a −20 °C freezer with free-stacking drawers and a front photo, a −80 °C freezer with racks and free stacks, a nitrogen tank with six canisters, and a bench showing every kind of object and box. Change anything you like: your changes stay in your browser, and reloading the page starts over.

### On your computer

There is nothing to install. The download holds the program and the same fictional lab.

Existing copies must be downloaded again once to get the update tab. After that, open
**☰ › Updates** to check, install, restart or return to the previous version.
When you close the app, it installs the latest version by itself, ready for the next time you open it.
Choose which versions install by themselves: **stable** (default), **latest**, or none. An update also refreshes the launchers, the guides and the look of the Excel files.

| System | Download | Then double-click |
| --- | --- | --- |
| **Mac** (Apple chip or Intel) | [Cryotheque-Mac.zip](https://github.com/Yoann314/cryotheque/releases/latest/download/Cryotheque-Mac.zip) | `Cryothèque (Mac).app` |
| **Windows** (Intel, AMD or ARM) | [Cryotheque-Windows.zip](https://github.com/Yoann314/cryotheque/releases/latest/download/Cryotheque-Windows.zip) | `Cryothèque (Windows).vbs` |
| **Linux** (x86-64) | [Cryotheque-Linux.zip](https://github.com/Yoann314/cryotheque/releases/latest/download/Cryotheque-Linux.zip) | `Cryothèque (Linux).desktop` |
| **All three, for a team** | [Cryotheque-All-systems.zip](https://github.com/Yoann314/cryotheque/releases/latest/download/Cryotheque-All-systems.zip) | the file for your computer |

**Working as a team?** Take the last one and put the unzipped folder on your shared drive. It holds the launchers for
Mac, Windows and Linux side by side, so everyone opens the same inventory from their own computer.

**Want the newest features?** The same four files exist in their [latest version](https://github.com/Yoann314/cryotheque/releases/tag/trial).
It has passed the automatic tests but has not been tried out for long.

1. Unzip the **whole** file and keep its contents together.
2. Open the folder `Cryotheque`, then `Cryothèque (software)`. The launchers are there, next to a single folder for the rest.
3. Double-click the file shown in the table. Close the window to stop the program.

<details>
<summary><strong>My computer shows a warning or refuses to open it</strong></summary>

<br>

The program is not signed yet, so your system does not know its author.

- **Mac:** open **System Settings › Privacy & Security** and choose **Open Anyway**. If the app then says it cannot
  find the software, or that “python3.14” was not opened, see **First launch** in `READ-ME.pdf`: one command, once per folder.
- **Windows:** if a security warning appears, choose to open the file. Some institutions block `.vbs` files.
- **Linux:** right-click the file and choose **Run as a Program** or **Allow Launching**.
- **Still stuck?** The folder `Cryothèque (software)/logiciel/depannage` holds launchers that show the error message. Copy it into
  the form of the [online demo](https://yoann314.github.io/cryotheque/) (**A bug, an idea?**) or into an
  [issue](https://github.com/Yoann314/cryotheque/issues).

</details>

## Connect your AI assistant or your scripts

Everything you can do on screen can also be done by a program.

### AI assistants, through MCP

Cryothèque includes an [MCP](https://modelcontextprotocol.io) server. Any assistant that supports local MCP servers can
then answer questions such as:

> *Where are Ada's HeLa pellets?*
>
> *Which box in the −80 has room for 12 more tubes?*
>
> *Move this box to the first free place and show me what will change.*

Add this to your assistant's MCP settings, with your own two paths:

```json
{
  "mcpServers": {
    "cryotheque": {
      "command": "python3",
      "args": [
        "-I", "/path/to/Cryothèque (software)/logiciel/cryotheque.pyz",
        "-d", "/path/to/Cryothèque (software)",
        "mcp"
      ]
    }
  }
}
```

This needs Python 3.9 or later on the computer. On Windows, write `py` instead of `python3`.

- **Read-only by default.** Add `"--autoriser-ecriture"` after `"mcp"` to let the assistant make changes.
- **Preview first.** Each change is first shown as a preview. It is saved only when the assistant sends that preview back,
  and refused if the inventory has changed since. Ask your assistant to show you the preview before it saves.
- **Labguru too, if you want.** Add `"--labguru"` to let the assistant search the Labguru account linked to this computer
  and compare a box with its twin. With `"--autoriser-ecriture"` it can also import a box, sync it both ways or record
  tubes in an experiment. Your token is never shown to it.
- **Hide what you want.** `"--masquer-champ", "remarques"` removes a field from the answers. Box photos are not shared
  unless you allow them one by one.
- **Mind your data.** The server opens no network port, but your assistant may send what it reads to its AI provider.

### Scripts, through the command line

Add `--json` to get structured output that any language can read:

```bash
CRYO='python3 -I "/path/to/Cryothèque (software)/logiciel/cryotheque.pyz" -d "/path/to/Cryothèque (software)"'

eval "$CRYO --json chercher HeLa"          # search
eval "$CRYO --json libres"                 # free places
eval "$CRYO --json labguru-chercher experiences HeLa"   # search your linked Labguru
eval "$CRYO --json labguru-synchroniser BX1"               # compare a box with its Labguru twin
eval "$CRYO --json actions"                # every possible action, with its parameters
eval "$CRYO ranger --contenu 'New box' --ou premiere-libre --tags Ada"   # preview a change
```

A change is only a preview until you run it again with `--appliquer --apercu` and the code shown by the preview.
Command names and messages are in French. The full reference is in [the guide for AI assistants](docs/LIRE_MOI_IA.md).

## Your data stays yours

- One folder per room, one Excel file per device. `Cryotheque.xlsx` finds any box or tube, even without the program.
- There is no account and no cloud inventory. The program checks GitHub for updates without sending lab data.
  You can turn automatic checks and installation off in the Updates menu.
- Put the folder on a shared drive and several people can use it. Each action is saved at once. If two people save at
  the same moment, one waits for the other; if both change the same tube, the program shows the conflict.
- **☰ › Backup** copies the inventory automatically to another disk or server that you choose. More in
  [Independent backup](docs/SAUVEGARDE.md).
- Cryothèque has not been validated for clinical or regulated collections. Your lab decides what data it may hold.

## For developers

The program is written in Python with one dependency, `openpyxl`. The interface is plain JavaScript with Three.js and
needs no build step.

```bash
git clone https://github.com/Yoann314/cryotheque.git
cd cryotheque
python3 -m venv .venv
.venv/bin/python -m pip install openpyxl
.venv/bin/python -m programme -d demo/labo-fictif ouvrir
```

It needs Python 3.9 or later. On Windows, use `.venv\Scripts\python` instead of `.venv/bin/python`.

| To do this | Run |
| --- | --- |
| Create an empty inventory | `.venv/bin/python -m programme initialiser --vers my-lab --langue en --nom "My lab"` |
| Open it | `.venv/bin/python -m programme -d my-lab ouvrir` |
| Run the tests | `.venv/bin/python -m outils.essais` |
| Build the three downloads | `.venv/bin/python -m outils.paquets dist` |
| Build the online demo | `.venv/bin/python -m outils.site_demo.construire site` |
| Play an offline round in a browser | `.venv/bin/python -m outils.essai_tournee chrome` (or `firefox`, `safari`, `iphone`) |

| Folder | Contents |
| --- | --- |
| `programme/` | Inventory rules, Excel files, local server |
| `interface/` | Pages, 3D scene, translations |
| `modeles/` | Empty inventories and their generator |
| `outils/` | Downloads, online demo, launchers |
| `tests/` | Automatic tests |
| `docs/` | Guides, [file format](docs/format-fichiers.md), [building a release](docs/DISTRIBUTION.md) (in French) |

The code and its comments are in French. Issues and pull requests are welcome in English or French.

## Contributing

- **A problem or an idea?** [Write to me](#a-bug-an-idea-write-to-me). Say what you did and what you expected to see.
- **A change to the code?** Open a pull request. The tests run by themselves, and the maintainer decides what goes in.
- **Never attach a real inventory.** Show the problem with the fictional lab.

## Licence

No licence has been chosen yet. You may download the program and try it; all other rights are reserved for now.

The Labguru name and logo belong to their owner and only point to that service; Cryothèque is an independent project.

Three.js is included under the MIT licence ([text](interface/lib/LICENSE-three.txt)). The downloads also contain Python
and openpyxl, with their own licences.
