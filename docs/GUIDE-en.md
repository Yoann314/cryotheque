# Cryothèque — getting started

For independent backups and recovery exercises, see [Independent backup](SAUVEGARDE.md).

## What the software does

Cryothèque helps a laboratory team find and manage boxes and tubes stored in laboratory equipment. Excel workbooks remain the reference files. The local web interface supports search, 2D and 3D views, equipment setup, and sample placement.

The language selector offers French, English, German, Spanish, Simplified Chinese, and Korean. On first launch, Cryothèque uses the browser language when available. Dates and the decimal separator shown for quantities follow the selected language; unit labels remain as entered. The **Display** menu offers system, light, and dark themes plus three text sizes; these preferences stay in the browser and do not change the workbooks. Catalogued interface labels and the variable messages covered by the translation patterns are available in German, Spanish, Simplified Chinese, and Korean. A string without a matching translation uses its English version when available, otherwise it keeps its source wording. Inventory names, tags, and sample values are left as entered. Native-language proofreading and visual review remain to be done.

## Create a new inventory

From a terminal where the Cryothèque command is available, choose a folder that does not exist yet:

```sh
cryotheque initialiser --vers "/path/to/My lab" --langue en --nom "My lab"
```

Use `fr` for French workbooks. Each initialization gets an independent identifier and starting reference. To copy an existing inventory as a separate inventory, use `cryotheque dupliquer --dossier "/path/to/Alpha" --vers "/path/to/Beta" --nom "Beta"`. It copies the workbooks, boxes, tubes, journal, and historical backups, then assigns a new inventory ID. Box and tube IDs stay the same, so existing QR labels continue to open those objects in either copy. The command refuses an existing destination, unsynchronized Excel edits, and open workbooks. Use this command instead of copying the folder in Finder or Explorer.

These actions have different effects: **Back up** by copying the complete inventory folder while the app is closed; **Restore** from **History** returns to the same inventory and keeps its identity and IDs; **Duplicate** keeps the data and IDs under a new inventory identity; **Copy profile** with `cryotheque gabarits exporter` transfers only structural templates, without boxes, tubes, IDs, or labels. The in-app **Cryothèque archive** contains only the workbooks, without full history.

## Open an inventory

1. Copy the Cryothèque folder supplied by your team to the location where you want to keep the inventory. Do not open the same inventory from multiple copies at once.
2. In that folder, open **Cryothèque (software)** and double-click the launcher for your system:
   - Mac: `Cryothèque (Mac).app`;
   - Windows: `Cryothèque (Windows).vbs`;
   - Linux: `Cryothèque (Linux).desktop` (right-click, then **Run as a Program** if double-clicking shows text).
3. Cryothèque opens in its own window, like any application. On a Mac it has its icon in the Dock and its menus (**File › Open in Browser** if you prefer). On Windows the window comes from Edge, already installed; on Linux from Chrome or Chromium, otherwise a tab opens. No terminal appears. The very first opening from a server can take a few minutes: a message says so. Later openings, and those of colleagues, are much faster. Close the window to stop the program.
4. To open it from your desktop, create a shortcut (Mac: an alias) of the launcher. The launcher itself stays in its folder.

### First launch

The software is not signed. If a Mac refuses to open it after a download, go to **System Settings › Privacy & Security** and choose **Open Anyway**. If the app says it cannot find the software although it is in **Cryothèque (software)**, or if macOS says “python3.14” was not opened, the whole folder carries the download mark. If you trust this folder, remove the mark once for the whole team: open Terminal, type `xattr -dr com.apple.quarantine ` (with a trailing space), drag the Cryothèque folder into the window, then press Return. Some institutions block `.vbs` files on Windows. In every case, the launchers in `Cryothèque (software)/logiciel/depannage` do the same thing with a terminal, where the error can be read.

An inventory that is still empty opens on the **first steps**: the lab's name and people, what you store (animals, plasmids, cells, microbes, proteins, patients, plants, field samples), then your first device or your Excel list. Each activity prepares its sample types and their fields. Add more later in **Configuration › Sample types › Ready-made types…**; the ⋯ menu of a type renames it, or removes it when unused.

Next, a short guided tour lets you open a device and take out a box yourself, then shows the rest (table, search, names, undo). Replay it any time from the ☰ menu › **Guided tour**.

When a standalone executable is included in `logiciel`, the launcher uses it without requiring a Python installation. The fallback package `logiciel/cryotheque.pyz` requires Python 3.9 or later. If your browser or operating system blocks the launch, first confirm that the folder came from the source approved by your team, then follow your institution's IT procedure.

## Update the software

In **☰ › Updates**, check for a version, install it and restart Cryothèque.
**Automatic updates** has three choices, which apply to the whole team sharing the folder:

- **Stable versions** (default): tried out before being published;
- **Latest versions**: new features right away, after automatic tests only;
- **None**: you check and install yourself.

When you close Cryothèque, it installs the latest version, ready for the next time you open it. It also checks on
opening and once a day. A red dot on the menu
signals an available update. The tab shows what changes in each version, and lets you return to the previous one.
GitHub receives a download request without lab data.

Older copies must be downloaded once by hand to get this tab. An update also refreshes the launchers, the guides
and the look of the Excel files. When a newer Python is needed, it is received from python.org (Windows) or GitHub
(Mac, Linux), checked, tried on your inventory, then placed next to the old one, which stays ready to use.
In shared mode, update on the computer running Cryothèque.

## Back up automatically

In **☰ › Backup**, choose a folder on another disk or a server. Cryothèque copies the inventory and its history there
on opening, every four hours and on closing, if something has changed. **Restore…** shows what a copy contains,
then replaces the inventory and brings its history back. On a new computer or after a failure, **Look in a folder…**
finds the copies made elsewhere. Each computer has its own setting.

## Find your way around

### Look around

- The **2D** view shows the equipment from the front, as if its door were open: shelves from top to bottom, racks, drawers, boxes, and objects placed on shelves. Drag a box or an object to another place, click a free place to add something, and use **Add a drawer** in a refrigerator. Open a box to see its contents.
- The **3D** view lets you explore the room and equipment with a mouse. Open cold equipment to see the vapor effect, then click a drawer front to slide out the rack and focus on its interior. **Retract drawer** or Escape returns to the rack; the breadcrumb also moves up a level.
- To store a new box, click a free place, in 3D or in 2D. On a phone, **Add** › “Store a new box instead”: the rack and the place are chosen from lists.
- Names are changed where they are written: in 3D, click the name of a rack, the tape on a drawer or the label of a shelf, type, then press Enter. Escape cancels. Every box has its name on top; all these labels grow with the **text size** in the ☰ menu.
- To move a box to another freezer without dragging it: box record › **More** › **Move elsewhere…**, then choose the storage and the place from a list.
- On first opening, gesture help appears; use **?** to reopen it. Drag a box or tube to the scene trash and confirm to move it there. **Economy mode** reduces resolution and disables shadows; it turns on automatically for devices detected as low-power. The **2D** switch remains in the main toolbar.
- In 3D, every shelf carries a numbered label with a pencil: click it to rename the shelf.
- The **Excel** view shows the workbooks as they are, read-only.
- **Tube colouring** offers the manual cap colour, tags by category, strain, resistance, group, plasmid, source, freezing month, and sample type. The legend counts tubes by value. In the ☰ menu, the **theme** (light, dark, or the computer's) and the **palette** are chosen separately: every palette has a light and a dark version (**Cryotech**, drawn from the logo, is the default), and these preferences stay on the computer; when adding tubes, choose a colour, automatic cycling, or the previous tube's colour. In **Configuration › Palettes**, edit `Configuration.xlsx › Palettes` (one row per colour, unique order within each palette, name and `#RRGGBB` code), then refresh the inventory. New tags, racks and boxes use the first visual palette. **Apply to all existing items** previews the changes before confirmation; caps switch to the nearest available colour, and the action can be undone during the session. Box colours and rack label colours remain editable in their records.
- In the ☰ menu, choose the display unit **°C** or **°F**. Inventory data stays in °C; forms convert entered values, while the door plan, CSV/Excel exports, and consultation PDF follow your preference.

### Search

- **Search** finds boxes and tubes by name, address, or tags; `type:RNA` and `date:<2024` also filter by sample type and date. Capitals, accents, hyphens and small typos do not matter: `px-458` finds pX458. When nothing matches, it suggests a close search: the same word in another language (“souris” → “mouse”), one word less, or tubes already used up. **Show in 3D**, next to a result, opens the appliance and points at the box. The **Filters** button opens a panel: click a tag to keep it, ⊘ to exclude it; AND/OR sets how included tags combine. The panel also combines equipment, temperature, tag category, sample type, strain, resistance, lineage, status, valuable samples, links, and freezing date. The biological hazard filter is separate. Turn on **Include used-up, discarded, lost and trashed tubes** to find historical statuses.
- **With the keyboard**: `/` or `Ctrl/Cmd+K` goes to the search, Enter opens the answer when there is only one, `↓` and `↑` walk through the answers, `Alt+↑` and `Alt+↓` (or the **‹ ›** arrows at the top of a box) go to the neighbouring box, Esc closes.
- **Scan** opens the record of a label, with the live camera or a photo. **Take out** and **Return** save each scanned tube, one after the other. The ID can also be typed. A handheld scanner plugged into the computer works directly in the search box: the item opens.
- In **Configuration › Synonym glossary**, enable built-in equivalents or add lab terms (for example `full term = abbreviation`). Search treats them as synonyms.

### Open a box

- In a box's panel, click its **name** to change it. **Duplicate** lets you choose the number of copies, their names and their places; **Map** prints the box on a portrait A4 sheet.
- A box or tube record shows its fields, location, and associated tags. In a box record, **Lid or inside photo** adds, displays, replaces, or removes a photo. Cryothèque compresses it to 1.5 MB or less and stores it in the workbook of the device, so it follows backups and history. The record for each item of equipment under **Configuration › Equipment** offers the same actions for its descriptive photo. An AI assistant connected through MCP can call `cryo_photo` to read a box plan as an image; any proposed tube entries still go through a preview for approval. On a tube, add B414 and CLÉ / Labguru URLs if needed; the import grid also accepts these columns. Cryothèque stores them and opens them only after an explicit click.
- When you click an empty storage position to create a box, choose its format from the pictogram window. The equipment's box format is selected by default; you can choose a grid (9 × 9, 10 × 10, and others), an unordered box, or four 15/50 mL Falcon tubes stored side by side horizontally without named positions. In 3D, the inside of the lid shows the position map, tube names and colours; A1 starts at the top left.
- From a box record, **Change the box format** lists templates of the same kind. Its preview shows each coordinate before and after; it blocks a reduction that would leave a position outside the grid and any format incompatible with the tubes or capacity. **Add several identical boxes** previews available positions and names; the new boxes are empty and copy the source box's format, colour, tags and settings.
- In a box grid, use Shift-click or Ctrl/Cmd-click to select positions, then create a named group or add the selection to an existing group. Outlines, titles, positions and tube counts stay visible; you can remove a position, edit or delete a group, or assign a tube's position from its record.
- In a detailed box, **Sort intelligently** orders tubes by name, strain, plasmid, date or tag. Review and print the move order; perform the physical moves, then confirm to update the inventory. Gap closing and group preservation are optional.

### Add and import

- **Batch add** (a tab in every box) takes a list of names, or a table copied from Excel with its headings: name, position, type, date, tags, quantity, barcode… The preview shows where each tube will go, the headings it did not recognise and the lines to correct. Not enough room? Choose the box that receives the rest. Load or drop a `.xlsx` or `.csv` file in the same place; **Recognised columns** gives you the headings to copy.
- **Import** opens a grid for pasted Excel cells or a CSV/workbook. For a workbook with multiple sheets, choose which sheet to read. Review the column mapping, edit rows, choose a box or equipment, then preview the import. Missing boxes can be created at a supplied address, in a selected rack, or in the first free position. Automatic placements and errors are recorded in `Details.xlsx › To check`.
- A `.zip` archive or folder containing all the Cryothèque workbooks can **replace the inventory**. The current workbooks are backed up, and the replacement can be undone during the session. From the overview, **Cryothèque archive** downloads a complete copy of the workbooks, one folder per room, without a token or session data.
- The **Waiting room** collects box requests from the Movements sheet, the AI command and CSV/Excel imports. Take an item to choose a free position, or open the add form to add tags and biological hazards. Completed requests remain recorded in Movements.

### Use the tubes

- On a tube record, **Use or aliquot** has two modes. **Use** subtracts an amount (for example `200 µL` from a `1.5 mL` tube) and shows what will remain. **Aliquot** splits the tube into several, in its own box or another one, with the tube type you choose; the original amount is reduced and every aliquot is linked to it in the lineage. If its amount is not recorded, nothing is deducted. When nothing is left, **Tube finished** frees the place.
- Each **Take out** action increments the freeze-thaw cycle count. Set a threshold in Configuration under Sample types to show an alert on a tube record.
- **Small tubes in a Falcon:** the Falcon's record shows them as squares in the colour of their cap. Tap one or more, then **Take out**, **Return** or **Labels**. Search finds them by name.
- A tube record shows its parent and children. A search matching a parent or its fields (such as an animal ID or cohort) also returns its current descendants.
- **Note**: write a reminder on any box or tube from its page; boxes with a note show a yellow corner in 2D.
- The **Biological hazards** filter shows flagged boxes and tubes. **Biosafety register** exports their locations, quantities, and responsible people as CSV.

### Work as a team

- Use **Loan** on a box or tube record to record the borrower, purpose, and due date. The overview highlights overdue loans; recording a return restores the item to its original location. A loaned box cannot be moved or removed.
- **See who is here:** when colleagues have the same inventory open, their initials appear on the unit and the box they are in. An orange ring means they are editing. When you open the same box, a line tells you; nothing is ever blocked. The display runs about ten seconds late, a little more on a slow server. To stay private: **☰ › Display and language › Show where I am › No**.
- **☰ › People** shows who owns what. Open a person to see all their boxes, tick some and choose **Give to…**. Someone is leaving? **Give everything…** hands their units, boxes and tubes to someone else in one go. **Yearly review** prepares an Excel list in which to write Keep, Discard or Transfer, then applies the decisions.
- In Configuration › Tags, **Report** on a Person tag lists its boxes and tubes by equipment and can be exported to Excel/CSV. Bulk reassignment replaces the owner on equipment, structure, boxes, and tubes, then archives the old tag.
- From this report, **Download annual review workbook** creates one row per box or tube associated with that person. Choose Keep, Discard or Transfer; for a transfer, enter the exact name of another active Person tag in “New owner.” Upload the workbook to review the decisions, then confirm applying them. Inherited owners are marked; transfer them from the container that carries the tag and generate a new review. Discarded boxes go to the trash; discarded tubes remain recorded in the inventory.
- **A unit breaks down**: open it, then **Emergency plan** (on a phone too). The page tells you who to warn, suggests a place for each box in units at the same temperature (others if you choose), precious boxes first, and can be printed. Tick the boxes as you move them, then save their new place.
- **Before a breakdown happens**: in the unit's panel, **🖨 Door poster** prints a page to stick on it: who to warn, where the key is, the instructions, and the boxes to save first. Anything not filled in leaves lines to complete by hand.

### Describe equipment and formats

- New equipment is composed **directly in 3D**, in the workshop: choose its shape, then drag in shelves, drawers or racks. Tap a part to adjust it, drag it to move it, drop it outside to remove it, and pull the handles to enlarge the equipment. **Copy the inside of equipment** reuses an existing layout. **Edit** reopens the same workshop: boxes follow the parts you move, and any box left without a place is reported before saving.
- The setup assistant includes **liquid nitrogen tanks** at −196 °C. Their addresses follow the canister, cane or rack, level, and box position. The **Straw cane rack (nitrogen)** template accepts straws; it selects straws by default when adding tubes to that template, and each tube record can be changed individually. The initial cane template starts at 1 × 1 and should be adapted to the real tank.
- **Configuration** describes equipment and its structure, tags, sample types, and fields.
- The **Custom equipment** assistant lets you name the four numeric address levels and choose from the existing storage layouts. Numeric addresses remain compatible with earlier workbooks.
- For equipment that does not fit those four levels, choose **Free hierarchy (V2)**. Add parent and child containers, name each level, set the capacity of terminal containers, and assign tags to storage areas. Paths can have different depths. Editing the tree preserves box addresses; a removal or capacity reduction that would affect a box or information stored on a container is refused.
- In Configuration, an equipment record stores the purchase date, contract, alarm contact, key location, and failure instructions, which can be printed.
- **Upkeep** (menu ☰) is the equipment log: defrosting, cleaning, visits, liquid nitrogen, temperature, failures. Choose a schedule (“every week”, “every year”…): the interval is counted from the last entry, and the home page warns you in time. A failure stays flagged until you log its repair. Nitrogen levels and temperatures are drawn as a curve. **Sheet to post** prints the log with blank lines, to tape onto the device. On a phone, the button is at the bottom of the box list.
- In Configuration › Templates, **Export** creates a small JSON file for an empty equipment model, rack or box; **Import** previews new and reused templates before confirmation. An exported equipment model omits tags, room, inventory and maintenance data; its required templates are included.
- In Configuration › Box formats, create a bilingual template or copy and edit a template that has no boxes in service. Edits to a template already used by a box are blocked; copy it to create a variant.

### Go back

- Use **Undo** and **Redo**, or `Ctrl/Cmd+Z`, `Ctrl/Cmd+Y`, and `Ctrl/Cmd+Shift+Z`, to reverse writes from the current session. Each undo is recorded in the journal; the stack resets when the software closes.
- **☰ › History** tells what changed, newest first: who, when, what, where. Filter by action or person, or search for a box. The ⋯ menu of a line opens the inventory as it was just before: you can take back a box, a tube or the whole inventory after a preview. Nothing is erased: going back is recorded too, and can be undone. Taking back a box restores its record and address; its tubes keep their current state.

### Print, count, export

- **Labels** (☰ menu, box or tube record, selected tubes) opens the label workshop: choose the tubes, the format and what is written; the sheet is shown exactly as it will print. Ready-made formats: cryotube 25.4 × 10 mm (sheet L4731), microtube 35.6 × 16.9 mm (L4732), tube 38.1 × 21.2 mm (L7651), large tube 45.7 × 21.2 mm (L7636), Falcon or box 63.5 × 38.1 mm (L7160), large box 99.1 × 38.1 mm (L7163). You can change the width and height just below. **Cap label**: none, with the tube label, or on its own; choose its diameter and what it shows (name, position or both). On a sheet, the cap uses the next label. Print at 100% scale, without margins, on a sticker sheet, on paper to cut out or on a label printer. If the sheet has already been started, tap the first free space. Any phone can read the QR code: it gives the name, the location and the date, then the reference used by Cryothèque. For a label printer, choose its brand (Brady, Zebra, SATO, Brother, Dymo, Epson or other), then “Print from here” or “File for its software”: an Excel or CSV table to import, with the steps to follow. In that file, the “QR code” column is text: place it as a QR barcode, and the printer draws the code.
- **Door poster** (who to call, what to save in a breakdown): 2D view of the equipment, or the ☰ menu of the 3D view.
- **Measurements and names:** in the 3D assistant, click a grey measurement (✎) to type it, or a part to name it. In the 3D view, the ✎ in the path renames the open shelf, rack, drawer or canister.
- **Consultation PDF** creates a printable plan that can also be opened on a phone.
- The **spreadsheet view** lets you edit several rows and review changes before saving.
- **☰ › Statistics** shows how full each unit is, who uses the space, what goes in and out each month, and when a unit will be full. That date uses the last six months; it stays blank when the history is too short. The report exports to Excel.

### And also

- **☰ › Phone** opens the inventory to the lab's phones: see [Use a phone](#use-a-phone). On a computer that stays on, with a certificate from your IT team, `cryotheque partager` does the same without a window: see [Shared mode](partage-reseau.md).
- **A bug, an idea? Write to me.** The button of the same name at the top of the screen (or **☰ › Write to the author**) sends a message straight to the author, with no account needed. That is how Cryothèque gets better: two lines are enough. Nothing from your inventory is sent.
- The **MCP server** connects a compatible assistant to the same inventory. Run `cryotheque --dossier "/path/to/inventory" mcp` and configure the assistant as a local `stdio` server. Tools include `cryo_chercher`, `cryo_ou`, `cryo_plan`, `cryo_libres`, `cryo_verifier`, `cryo_stats`, `cryo_ranger`, `cryo_deplacer`, and `cryo_taguer`. Every write starts with `appliquer=false`; review the preview, then confirm by sending its fingerprint back with `appliquer=true`. Set the journal author with `CRYOTHEQUE_AUTEUR`.

Labels and available options can vary with the installed version and the type of equipment or box.

## Check, watch stocks, barcodes

- **Check what is really there**: ☰ › **Stock check**. At the freezer, open each box on screen. If everything matches, choose **Everything is here**. Otherwise tap a tube that is missing, or an empty position that is not empty. Missing tubes are recorded as lost; tubes you find are added or moved. Each box keeps the date, the person and the finding, in Excel too. Choose how often a box should be checked; the page tells you which ones are due. It also works on a phone: scanning a label opens that box's check.
- **Be warned when little is left**: box record › **Settings** › **Warn when it runs low**, or ☰ › **Stock levels**. Enter the number of tubes that triggers the alert. The home page shows what to reorder; the Stock levels page gives a list to copy and the supplier link.
- **Know what to discard, and when**: ☰ › **To discard**. Give each sample type a retention period (for example 10 years for plasmids); it is counted from the freezing date. You can also set a **Keep until** date on a box (**Settings**) or a tube: it takes priority. A “precious” tube is never suggested without a date. The page lists what is overdue, box by box, or what soon will be. Tick items, then **Keep longer** (6 months, 1 year…) or **Discard** once the samples have been destroyed. **Print the list** gives a sheet to tick and sign. The history keeps a trace of every discard.
- **Make room**: ☰ › **Make room**, or right-click a piece of equipment. The page lists empty boxes and suggests merging half-empty ones: same equipment, same owners, same risk, and a project or a name in common. The chevron shows each tube and a map of the destination box. **Print the sheet**, move the tubes, tick what is done, then **Done: save**. Each batch keeps its tags and forms a group named after its old box in the new one. The emptied box goes to the bin; everything is undone in one click. Plates, boxes on loan and boxes with a stock alert are never suggested.
- **Manufacturer barcodes** (2D-coded tubes, preprinted labels): tube record › **＋ Barcode**, then scan with a handheld scanner or the camera. A box can have one too (**More › Barcode…**). The code finds the item in the search, with the scanner, and on import (“Barcode” column). A code is used only once.
- **Read a whole rack at once**: box record › **More › Rack scan…**. Drop the file from your reader (Micronic, Thermo, Ziath, FluidX…: CSV, text or Excel, one line per tube, its position then its code). The map shows what is in place, what moved, and what is new, unreadable or missing. Nothing is saved until you agree. Without a rack reader, scan the tubes one by one, in position order.

## Save changes safely

- Make a full copy of the inventory folder before first use.
- **Each action is safe at once**, recorded next to the inventory. The Excel files follow behind the scenes, within 30 seconds, several actions at a time. The bar at the bottom of the screen shows what is being saved, the time taken and the time left; click it to see the list or to update the files now.
- **You can close Cryothèque at any time.** A window shows saving as it finishes, then everything closes by itself. If the computer shuts down before the end, the next opening completes the work, on any computer of the team.
- **A file is open in Excel?** Your actions wait, safely, and the bar turns orange. Close the file: saving resumes by itself.
- If a colleague changed the same position in the meantime, the action that is no longer possible is not applied: a banner tells you which one and why.
- One person writes at a time; Cryothèque hands over by itself. Wait for the bar to disappear before changing the same workbooks in Excel.
- **Opening from a server**: Cryothèque first shows the last known state, then the real one as soon as it is read, within a few seconds. For this, a copy of what is displayed stays on your computer, in the hidden folder `.cryotheque/vues` of your user account. It is erased after 60 days without opening the inventory.
- **One folder per room, one Excel file per device.** In the team folder, each room has its folder and each device its file: `B414/FIFI.xlsx`. Next to them, `Cryotheque.xlsx` is for finding things. The “Cryothèque (software)” folder holds the apps to launch and one folder, `logiciel`, for everything that belongs to the program (guides, `inventaire/Details.xlsx`, `inventaire/Configuration.xlsx`, history): do not move anything in it. Always move or back up the complete folder.
- **Find without the program**: open `Cryotheque.xlsx` and type one or more words in the yellow cell (contents, person, tag, room…). Matching boxes and tubes appear below; one click opens the right file at the right cell. The **Rooms** sheet shows each device from the front, **Devices** gives the free space, **All boxes** and **All tubes** can be filtered. The program recalculates this file: nothing is typed there except the search.
- **Write without the program**: open the file of the device. The map shows the boxes where they really are, shelf by shelf. Type a box name in an empty cell, or its tags just below. Boxes whose tubes are recorded have a grid in the **Tubes…** sheets; click the fill level of a box to get there. Type a new tube in an empty cell or correct its name; clearing a cell never removes a tube. You can also retype a shelf title (“Shelf 3 — Antibodies”) or a rack header.
- **Nothing breaks by mistake**: only the intended cells can be typed in, everything else is locked. The key is `cryotheque`: it is not a secret, it prevents slips. A renamed or moved file is found and put back at the next save. A deleted or damaged file is rebuilt from the last saved version, and the damaged original is kept in the backups.
- **Several people**: a file open in Excel only prevents changes to that device. The others can still be changed.
- **Changing the room or the name of a device** in the program moves or renames its file.
- **Coming from an earlier version**: on first opening, an inventory with all its maps in a single `Cryotheque.xlsx` (or `Plans.xlsx`) is arranged by room without changing any value. The former workbooks stay whole in `historique/sauvegardes`. A column or sheet you had added is noted in **To check**.
- When you reopen the assistant on a device, boxes that would lose their slot can be placed automatically in the first free slots of the same device.
- Cryothèque backs up the workbooks it is about to change before each write. By default, every backup from the last 30 days is kept, then the latest one from each week for 52 weeks, then one per month. Change the two periods in `Configuration.xlsx` › `Inventory`; `historique/rotations.csv` records which older backups were removed.
- A write action first shows a preview. Check the contents and location before confirming.
- If the local server connection drops after you confirm, the request stays on this computer and retries with the same operation ID to avoid a duplicate. If the connection drops before the preview, Cryothèque prepares a new preview when the server returns and waits for your confirmation. If the workbooks changed in the meantime, the request is not applied; review the preview before resuming it. The session token is not stored with the request.
- The offline queue, display preferences, and remembered room are isolated by inventory and user context. After reconnecting to the same context, a confirmed write resumes only if its preview still matches the current workbooks; otherwise it waits for review. In shared mode, a new login has a separate context and does not inherit the previous session's queue.
- Empty drawers are drawn thinner in the plans. In the details workbook, Tubes sheet, columns without any data are folded; the **+** button above the columns opens them again.
- If the interface reports a conflict with an Excel edit, do not choose a version on your own. Compare both changes with the person responsible for the inventory.
- Removed empty equipment, boxes, shelves, racks and drawers go to the trash with their child structure. You can restore them; if the original location has been reused, Cryothèque proposes a free location and asks for confirmation. A box's tubes are permanently removed only when you choose that action.
- **Delete permanently** cannot be undone but remains in the journal. **Empty the trash** asks for two confirmations. Empty equipment goes to the trash with its structure and can be restored.
- Do not manually delete history or technical files.

## Link Labguru

In **☰ › Labguru**, enter your Labguru address and paste the access token from your profile. The token stays on your computer, never in the shared folder.

### One box, two places

A **linked** box exists in both Cryothèque and Labguru. Open it, then click **Labguru** in its record:

- **Not in Labguru yet:** Cryothèque creates it there with its tubes in the same places. You can choose the Labguru location and the item its tubes go under.
- **Already there:** choose it from the list. Cryothèque compares the two before writing.
- **Already linked:** you see only what differs.

On each line, the arrow shows where to write: to Labguru or to here. Click it to change direction or do nothing. What changed on one side only is already chosen. A tube that disappeared, or changed on both sides, always waits for your decision.

The **☰ › Labguru** page lists the linked boxes and their state. **Sync all** handles the simple cases of every box; the rest waits. A box imported from Labguru is linked from the start.

These go from one side to the other: box name, tube names, places, amounts, added tubes and used-up tubes. In Labguru, a used-up tube is marked "consumed". Cryothèque never deletes anything in Labguru.

### Record in an experiment

Choose tubes in a box, then **Record in Labguru** and the experiment. The text is shown before it is added. The addition is permanent.

## Use a phone

Cryothèque opens in the phone's browser (Safari, Chrome, Firefox…). There is no app to install. There are two ways to use it, in **☰ › Phone**:

- **offline:** the phone takes a copy with it and brings your movements back;
- **live:** the phone and the computer are on the same network.

Everything can be moved on the phone too: press and hold a unit, a rack, a drawer, a stack, a box or a tube, then drag. The arrow at the top right undoes it.

### At the freezer, without a network

**Once only**, with a connection: scan the code shown on the computer. The phone keeps the program (about 10 MB) and the key to your inventory. Wait for the two green ticks.

**Before you go:** click **Prepare the copy**, send yourself the file (e-mail or messaging), save it on the phone, then tap **Open the round file**.

**At the freezers:** take out, store, move and write notes without any network. Each step is kept on the phone, even if the page closes.

**When you are back:** tap **Send back**, send yourself the small file, then click **Open the return** on the computer. You can also paste its text. Each movement is shown before it is saved, under the name of the person who made it.

- If a tube changed on the computer while you were away, the line says "To decide": tick it to repeat the movement anyway.
- Sending the same round twice counts nothing twice.
- The files are encrypted. Only your computer and the phones that scanned the code can read them. Anyone who has the code can therefore open them: do not publish it.
- Bring the round back within the week: Safari may erase a site's data when it has not been opened for seven days.
- Always open the page the same way: on iPhone, an icon placed on the home screen does not share its data with Safari.
- Importing a file, syncing with Labguru and restoring a backup are done on the computer.

### Live, on the same network

1. On the computer, open **☰ › Phone**, then **Allow phones**.
2. Scan the code on the screen with the phone's camera, then open the link.
3. The first time, the phone shows a warning: the certificate comes from your computer, not from an authority. Choose to continue.
4. Type your name. It signs your actions in the history.

The pages are at the bottom of the screen, around the **Scan** button:

- **Equipment:** your recent boxes, then each appliance, in 3D or as a list by shelf;
- **Out:** everything waiting to be returned, box by box;
- **Scan:** open a label, or take out and return tubes one after the other;
- **Add:** store a new tube;
- **More:** labels, language, theme, and the full version.

In a box, each tube is a square in the colour of its cap. To take several, tap **Choose** or hold your finger on a tube; the name of a row or column selects all of it. Every removal can be undone right away.

- Wired computer, eduroam or guest Wi-Fi: the phone usually cannot see the computer. Go [offline](#at-the-freezer-without-a-network) instead.
- Access lasts as long as Cryothèque stays open on the computer, or until **Close access**. The code changes each time.
- The exchange is encrypted, and only private-network addresses are accepted.

### Without an open computer

Use your Files app or team file share to open `Plans (view only).pdf`: each piece of equipment is drawn on one page, with the owners' colours. Boxes and tubes are listed from A to Z; tap a letter to jump there, and a line to see the box on the map. The phone browses the shared folder; it does not run the desktop program.

## If the launcher does not open

- Check that the folder was copied completely and that `Details.xlsx`, `Configuration.xlsx` and the room folders are present.
- On macOS or Windows, follow your institution's security procedure before allowing downloaded software to run.
- If no standalone executable is included, the fallback launcher needs Python 3.9 or later. Ask your IT team before installing software.
- If the page displays an error, close the window, wait a few seconds, and relaunch the program. Do not start a second copy while the first one is still open.
- For workbook, conflict, or lock errors, note the message and contact the person who manages the inventory. Do not edit technical files by hand.

## For AI assistants

Commands for assistants, preview options, and signing rules are described in `LIRE_MOI_IA.md`. Assistants must never edit the workbooks directly.

### MCP connection profile

The default connection is read-only and excludes photos. Add `--autoriser-ecriture` to the `mcp` command to expose write tools. The client must show the preview and obtain a person's approval before sending `appliquer=true` with `apercu`. The fingerprint checks preview freshness and does not verify identity. Use `--photo ID` for each permitted box photo and `--masquer-champ NAME` to remove named keys from structured responses. Free text and images are not filtered. The local server sends results to the MCP client, which may forward them to the model provider according to its configuration.
