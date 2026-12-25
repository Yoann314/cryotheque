const assert = require("node:assert/strict");
global.window = {};
require("node:vm").runInThisContext(require("node:fs").readFileSync("interface/codes.js", "utf8"));
const codes = window.CryoCodes;
const inventaire = "44e677cf-a0bd-5e4b-852c-8912189bf3df";
global.document = { querySelector: () => ({ content: inventaire }) };
const code = codes.encoder(inventaire, "boite", "BX17");
assert.equal(code, "CRYO2:44e677cf:boite:BX17");
assert.deepEqual(codes.decoder(code), { inventaire, type: "boite", id: "BX17" });
// Les étiquettes déjà collées restent lisibles.
assert.deepEqual(codes.decoder(`CRYO1|${inventaire}|boite|BX17`), { inventaire, type: "boite", id: "BX17" });
// N'importe quel lecteur montre le nom, l'emplacement et la date ; Cryothèque retrouve le tube.
const lisible = codes.encoder(inventaire, "tube", "TU315/m2", { nom: "PBMC | donneur\né", adresse: "Freezer −80-1-2:A1 › Falcon", date: "2024-03-01" });
assert.equal(lisible, "PBMC donneur é | Freezer -80-1-2:A1 > Falcon | 2024-03-01 | CRYO2:44e677cf:tube:TU315/m2");
assert.deepEqual(codes.decoder(lisible), { inventaire, type: "tube", id: "TU315/m2" });
assert.notEqual(codes.decoder(lisible.replace("44e677cf", "11111111")).inventaire, inventaire);
// Trop long : la date, puis l'emplacement, puis la fin du nom ; jamais le code.
const long = codes.encoder(inventaire, "tube", "TU1", { nom: "é".repeat(90), adresse: "A-1", date: "2024-03-01" });
assert.ok(Buffer.byteLength(long) <= 134 && long.endsWith("é | CRYO2:44e677cf:tube:TU1"));
assert.equal(codes.encoder(inventaire, "tube", "TU1", { nom: "PBMC", adresse: "Freezer-1-2-3-4:A1", date: "2024-03-01" }, 60), "PBMC | Freezer-1-2-3-4:A1 | CRYO2:44e677cf:tube:TU1");
assert.ok(codes.creerMatrice(code).length > 21);
assert.deepEqual(codes.decoder(codes.encoder("inventaire", "tube", "TU-é|1")),
  { inventaire: "inventai", type: "tube", id: "TU-é|1" });
assert.equal(codes.decoder("BX17"), null);
assert.throws(() => codes.decoder("CRYO1|A|inconnu|BX17"));
assert.throws(() => codes.decoder("CRYO1|A|tube|%ZZ"));
assert.throws(() => codes.decoder("PBMC | CRYO2:A:inconnu:BX17"));
assert.throws(() => codes.encoder("", "tube", "TU1"));
