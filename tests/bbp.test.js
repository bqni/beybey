// Tests des compteurs RPM : node --test tests/
// bbp-vectors.json = paquets produits par le code du firmware SpinLite (MIT, mirkio90/spinlite).
const test = require('node:test');
const assert = require('node:assert');
const V = require('./bbp-vectors.json');
const BBP = require('../js/bbp.js');

const bytes = h => Uint8Array.from(h.match(/../g), x => parseInt(x, 16));
const hex = u => Array.from(u, b => b.toString(16).padStart(2, '0')).join('');
// Envoie un A0 puis, si demandé, tout l'historique. Renvoie les réactions.
const feed = (tr, v, dump = true) => [bytes(v.status), ...(dump ? v.dump.map(bytes) : [])].map(p => tr.push(p));
const launches = rs => rs.map(r => r.launch).filter(x => x !== null);
const sends = rs => rs.flatMap(r => r.send);

test('lit batterie, record et total dans un paquet de statut', () => {
  const s = BBP.parseStatus(bytes(V.deux.status));
  assert.deepStrictEqual([s.battery, s.best, s.total, s.ready], [80, 7450, 2, false]);
});

test('refuse un paquet tronqué ou d\'un autre type', () => {
  assert.strictEqual(BBP.parseStatus(bytes(V.un.status).slice(0, 10)), null);
  assert.strictEqual(BBP.parseStatus(bytes(V.un.dump[0])), null);
  assert.strictEqual(BBP.parseStatus(null), null);
});

test('à la connexion, les anciens lancers ne comptent pas', () => {
  const tr = BBP.createTracker();
  assert.deepStrictEqual(launches(feed(tr, V.deux)), []);
});

test('un nouveau lancer donne ses RPM une seule fois', () => {
  const tr = BBP.createTracker();
  feed(tr, V.un);
  assert.deepStrictEqual(launches(feed(tr, V.deux)), [7450]);
  assert.deepStrictEqual(launches(feed(tr, V.deux)), []);
});

test('le premier lancer d\'un boîtier vide est bien compté', () => {
  const tr = BBP.createTracker();
  feed(tr, V.vide, false);
  assert.deepStrictEqual(launches(feed(tr, V.un)), [6200]);
});

test('retrouve le dernier lancer quand l\'historique a débordé (50 cases)', () => {
  const tr = BBP.createTracker();
  feed(tr, V.deux);
  assert.deepStrictEqual(launches(feed(tr, V.plein)), [4570]);
});

test('demande l\'historique quand le total change (vrai Battle Pass)', () => {
  const tr = BBP.createTracker();
  feed(tr, V.un, false);
  assert.deepStrictEqual(sends(feed(tr, V.deux, false)), [BBP.CMD_DUMP]);
});

test('demande l\'historique quand la toupie quitte le lanceur', () => {
  const tr = BBP.createTracker();
  const attachee = bytes(V.un.status);
  const partie = bytes(V.un.status); partie[3] = 0;
  tr.push(attachee);
  assert.deepStrictEqual(tr.push(partie).send, [BBP.CMD_DUMP]);
});

test('ignore un historique abîmé (somme de contrôle fausse)', () => {
  const tr = BBP.createTracker();
  feed(tr, V.un);
  const abime = V.deux.dump.map(bytes); abime[0][1] ^= 0xff;
  tr.push(bytes(V.deux.status));
  assert.deepStrictEqual(launches(abime.map(p => tr.push(p))), []);
});

test('ignore des RPM impossibles', () => {
  const box = BBP.createDemoBox();
  const tr = BBP.createTracker();
  box.status().forEach(p => tr.push(p));
  for (const rpm of [12, 65000]) {
    assert.deepStrictEqual(launches(box.shoot(rpm).map(p => tr.push(p))), [], 'rpm ' + rpm);
  }
  assert.deepStrictEqual(launches(box.shoot(5000).map(p => tr.push(p))), [5000]);
});

test('ne plante pas sur des paquets quelconques', () => {
  const tr = BBP.createTracker();
  for (const p of [null, new Uint8Array(0), new Uint8Array(3), new Uint8Array(17).fill(255), new Uint8Array(200).fill(0xb6)]) {
    assert.deepStrictEqual(tr.push(p), { launch: null, send: [], status: null });
  }
});

test('le boîtier de démo produit les mêmes octets que le firmware', () => {
  const box = BBP.createDemoBox({ battery: 80, uid: [1, 2, 3, 4, 5, 6] });
  assert.strictEqual(hex(box.status()[0]), V.vide.status);
  box.shoot(6200);
  box.shoot(7450);
  assert.strictEqual(hex(box.status()[0]), V.deux.status);
  const dump = box.dump().map(hex);
  assert.deepStrictEqual(dump.slice(0, 8), V.deux.dump.slice(0, 8));
});
