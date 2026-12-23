// Compteurs RPM : lecture des paquets Bluetooth d'un boîtier « Battle Pass » (SpinLite ou BX-09).
// Fonctions pures, sans navigateur ni écran (testées par tests/bbp.test.js).
// Format d'après SpinLite (MIT, github.com/mirkio90/spinlite) et open-beybattle-pass (MIT).
// Tout ce qui vient du Bluetooth est non fiable : longueurs, somme de contrôle et RPM sont vérifiés.
var BBP = (function () {
  'use strict';
  const uuid = n => '55c4' + n + '-f8eb-11ec-b939-0242ac120002';
  const SERVICE = uuid('0000'), WRITE = uuid('f001'), NOTIFY = uuid('f002');
  const CMD_STATUS = 0x51, CMD_DUMP = 0x74;
  const PACKET = 17, MIN_RPM = 1000, MAX_RPM = 40000, READY = 0x04;
  const u16 = (p, o) => p[o] | (p[o + 1] << 8);
  const okLen = (p, min) => !!p && p.length >= min && p.length <= 20;

  function parseStatus(p) {
    if (!okLen(p, 11) || p[0] !== 0xa0) return null;
    // batterie : échelle SpinLite (0..250). Le vrai Pass utilise une autre échelle.
    return { ready: !!(p[3] & READY), battery: Math.min(100, Math.round(p[4] * 100 / 250)), best: u16(p, 7), total: u16(p, 9) };
  }

  // Suit un boîtier : push(paquet) dit s'il y a un nouveau lancer et quoi lui demander.
  function createTracker() {
    let total = null, ready = false, pages = [];
    function readDump() {
      let sum = 0;
      for (let i = 0; i < 7; i++) for (let b = 1; b < PACKET; b++) sum = (sum + pages[i][b]) & 0xff;
      if (sum !== pages[7][16]) return null;
      const t = u16(pages[6], 9), count = Math.min(pages[6][11], 50);
      const fresh = total !== null && t !== total;
      total = t;
      if (!fresh || !count) return null;
      const i = count - 1, rpm = u16(pages[i >> 3], 1 + (i % 8) * 2);
      return rpm >= MIN_RPM && rpm <= MAX_RPM ? rpm : null;
    }
    function push(p) {
      const out = { launch: null, send: [], status: null };
      const s = parseStatus(p);
      if (s) {
        out.status = s;
        const released = ready && !s.ready;
        ready = s.ready;
        if (total === null) total = s.total;
        else if (released || s.total !== total) out.send.push(CMD_DUMP);
        return out;
      }
      if (!okLen(p, PACKET) || p[0] < 0xb0 || p[0] > 0xb7) return out;
      const n = p[0] - 0xb0;
      if (n === 0) pages = [];
      pages[n] = Uint8Array.from(p);
      if (n === 7) {
        if ([0, 1, 2, 3, 4, 5, 6].every(i => pages[i])) out.launch = readDump();
        pages = [];
      }
      return out;
    }
    return { push };
  }

  // Faux boîtier pour essayer sans matériel : produit les mêmes paquets que le firmware.
  function createDemoBox(o) {
    o = o || {};
    const uid = o.uid || [1, 2, 3, 4, 5, 6], records = [];
    let total = 0, best = 0;
    const put = (p, off, v) => { p[off] = v & 255; p[off + 1] = (v >> 8) & 255; };
    const packet = head => { const p = new Uint8Array(PACKET); p[0] = head; return p; };
    function status() {
      const p = packet(0xa0);
      p[1] = 0x3a; p[4] = Math.round((o.battery === undefined ? 90 : o.battery) * 250 / 100);
      put(p, 7, best); put(p, 9, total); p.set(uid, 11);
      return [p];
    }
    function dump() {
      const d = [];
      for (let i = 0; i < 8; i++) d.push(packet(0xb0 + i));
      for (let i = 0; i < 4; i++) d.push(packet(0x70 + i));
      records.forEach((v, i) => put(d[i >> 3], 1 + (i % 8) * 2, v));
      put(d[6], 7, best); put(d[6], 9, total); d[6][11] = records.length;
      let sum = 0;
      for (let i = 0; i < 7; i++) for (let b = 1; b < PACKET; b++) sum = (sum + d[i][b]) & 255;
      d[7][16] = sum;
      return d;
    }
    function shoot(rpm) {
      records.push(rpm); if (records.length > 50) records.shift();
      total = (total + 1) & 0xffff; if (rpm > best) best = rpm;
      return status().concat(dump());
    }
    return { status, dump, shoot };
  }

  return { SERVICE, WRITE, NOTIFY, CMD_STATUS, CMD_DUMP, parseStatus, createTracker, createDemoBox };
})();
if (typeof module !== 'undefined') module.exports = BBP;
