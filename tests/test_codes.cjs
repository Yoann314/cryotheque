const assert = require("node:assert/strict");
global.window = {};
require("node:vm").runInThisContext(require("node:fs").readFileSync("interface/codes.js", "utf8"));
const codes = window.CryoCodes;
const code = codes.encoder("44e677cf-a0bd-5e4b-852c-8912189bf3df", "boite", "BX17");
assert.deepEqual(codes.decoder(code), {
  inventaire: "44e677cf-a0bd-5e4b-852c-8912189bf3df", type: "boite", id: "BX17"
});
assert.ok(codes.creerMatrice(code).length > 21);
assert.deepEqual(codes.decoder(codes.encoder("inventaire", "tube", "TU-é|1")),
  { inventaire: "inventaire", type: "tube", id: "TU-é|1" });
assert.equal(codes.decoder("BX17"), null);
assert.throws(() => codes.decoder("CRYO1|A|inconnu|BX17"));
assert.throws(() => codes.decoder("CRYO1|A|tube|%ZZ"));
assert.throws(() => codes.encoder("", "tube", "TU1"));
