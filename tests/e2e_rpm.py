"""Test de bout en bout des compteurs RPM (Playwright).
Lancer : python3 -m http.server 8765 (à la racine) puis python3 tests/e2e_rpm.py
Le Bluetooth est remplacé par un faux qui envoie les paquets de référence du firmware."""
import json, pathlib, sys
from playwright.sync_api import sync_playwright

URL = 'http://127.0.0.1:8765/'
V = json.loads((pathlib.Path(__file__).parent / 'bbp-vectors.json').read_text())
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None

FAKE_BLE = """
window.__ble = { devs: [], filters: null };
const mk = () => {
  const dev = { id: 'dev' + window.__ble.devs.length, name: '<img src=x onerror=window.__xss=1>', writes: [] };
  const notify = { startNotifications: async () => {} };
  const write = { writeValueWithoutResponse: async v => { dev.writes.push(new Uint8Array(v.buffer || v)[0]); } };
  dev.gatt = { connected: false,
    connect: async () => { if (window.__ble.mode === 'fail') throw new Error('non'); if (window.__ble.mode === 'hang') await new Promise(() => {}); dev.gatt.connected = true; return { getPrimaryService: async () => ({ getCharacteristic: async u => u.startsWith('55c4f001') ? write : notify }) }; },
    disconnect: () => { dev.gatt.connected = false; dev.ongattserverdisconnected && dev.ongattserverdisconnected(); } };
  dev.send = hex => { const b = Uint8Array.from(hex.match(/../g), x => parseInt(x, 16)); notify.oncharacteristicvaluechanged({ target: { value: new DataView(b.buffer) } }); };
  window.__ble.devs.push(dev); return dev;
};
Object.defineProperty(navigator, 'bluetooth', { configurable: true, value: { requestDevice: async o => { window.__ble.filters = o.filters; return mk(); } } });
"""

fails = []
def attendre(pg, js, ms=12000):
    # wait_for_function est bloqué par la CSP de l'appli : on interroge en boucle
    for _ in range(ms // 100):
        if pg.evaluate(js): return True
        pg.wait_for_timeout(100)
    raise AssertionError('condition jamais vraie : ' + js)

def check(cond, what):
    print(('ok   ' if cond else 'FAIL ') + what)
    if not cond: fails.append(what)

def setup(b, mode, fake=False, nobt=False, lang='fr', size=(390, 844)):
    ctx = b.new_context(viewport={'width': size[0], 'height': size[1]}, service_workers='block', locale='fr-FR')
    ctx.add_init_script(f"localStorage.setItem('arene_lang','{lang}'); localStorage.setItem('arene_son','0');" + (f"localStorage.setItem('arene_rpm','{mode}');" if mode else ''))
    if fake: ctx.add_init_script(FAKE_BLE)
    if nobt: ctx.add_init_script("Object.defineProperty(navigator,'bluetooth',{configurable:true,value:undefined});")
    ctx.add_init_script("localStorage.setItem('arene_custom', JSON.stringify([{id:2e12,blade:'Testeur',ratchet:'3-60',bit:'Flat',ligne:'BX',typeBlade:'Attack',typeToupie:'Attack',poidsBlade:33,poidsRatchet:6,poidsBit:2}]));")
    pg = ctx.new_page()
    pg.errors = []
    pg.on('pageerror', lambda e: pg.errors.append(str(e)))
    pg.on('console', lambda m: m.type == 'error' and pg.errors.append(m.text))
    pg.goto(URL, wait_until='networkidle')
    pg.evaluate("""() => { const t={mode:'stock',src:'own',stock:0,blade:0,ratchet:0,bit:0,cg:-1,cb:'',cr:'',ci:''};
      st.m.mode='simple'; st.m.target=7; st.m.p[0][0]={...t}; st.m.p[1][0]={...t}; st.tab='match'; draw(); }""")
    return pg

def to_fight(pg):
    pg.locator('.act .go').click()
    pg.locator('.side.s0 .rdy').click()
    pg.locator('.side.s1 .rdy').click()
    attendre(pg, "!!G && G.phase==='fight'")

def shot(pg, name):
    if SHOTS: pg.screenshot(path=str(SHOTS / name))

with sync_playwright() as p:
    b = p.chromium.launch()

    pg = setup(b, None)
    check(pg.locator('#rpmc').count() == 0, 'désactivé par défaut : rien sur la page match')
    to_fight(pg)
    check(pg.locator('[data-rpm]').count() == 0, 'désactivé par défaut : aucun RPM pendant le combat')
    pg.evaluate("stopMatch(); st.tab='opts'; draw()")
    check(pg.get_by_text('Compteurs RPM', exact=False).count() > 0, "l'option existe dans les réglages")
    check(not pg.errors, 'aucune erreur (désactivé) ' + str(pg.errors))

    pg = setup(b, 'demo')
    check(pg.locator('#rpmc').count() == 1, 'démo : la carte compteurs est sur la page match')
    for i in (0, 1): pg.locator(f'#rpmc [data-co="{i}"]').click()
    attendre(pg, "document.querySelectorAll('#rpmc [data-off]').length===2")
    check(True, 'démo : les deux boîtiers se connectent')
    shot(pg, 'menu.png')
    to_fight(pg)
    attendre(pg, "document.querySelectorAll('.sb [data-rpm]').length===2 && [...document.querySelectorAll('.sb [data-rpm]')].every(e=>/^\\d{4,5}$/.test(e.textContent))", 5000)
    check(pg.locator('.sb [data-rpm]').count() == 2, 'démo : les RPM des deux joueurs arrivent pendant le combat')
    shot(pg, 'combat.png')
    before = pg.locator('.sb [data-rpm="0"]').inner_text()
    pg.evaluate("score(0,1,'Spin')")
    check(pg.locator('.sb [data-rpm="0"]').inner_text() == before, 'les RPM restent affichés après le point')
    pg.evaluate("nextRound(); G.phase='fight'; rpmReset(); arena()")
    check(pg.locator('.sb [data-rpm="0"]').inner_text() == '—', 'nouveau round : RPM remis à zéro')
    pg.evaluate("async () => { if(document.fullscreenElement) await document.exitFullscreen(); }"); pg.wait_for_timeout(300)
    pg.set_viewport_size({'width': 844, 'height': 390}); pg.wait_for_timeout(300)
    pg.evaluate("rpmGo()"); pg.wait_for_timeout(900)
    check(pg.locator('.side.s0 [data-rpm="0"]').is_visible(), 'paysage : le RPM est visible dans la colonne du joueur')
    check(pg.evaluate("document.querySelector('.arena').scrollHeight <= innerHeight+1"), 'paysage : le combat tient sans défiler')
    shot(pg, 'paysage.png')
    check(not pg.errors, 'aucune erreur (démo) ' + str(pg.errors))

    pg = setup(b, 'on', fake=True)
    pg.locator('#rpmc [data-co="0"]').click()
    attendre(pg, "document.querySelector('#rpmc [data-off=\"0\"]')")
    check(pg.evaluate("window.__ble.filters[0].services[0]") == '55c40000-f8eb-11ec-b939-0242ac120002', 'recherche par le service Battle Pass')
    check(pg.evaluate("window.__ble.devs[0].writes[0]") == 0x51, "demande l'état à la connexion")
    send = lambda d, name, dump=True: pg.evaluate("([d,l])=>l.forEach(h=>window.__ble.devs[d].send(h))", [d, [V[name]['status']] + (V[name]['dump'] if dump else [])])
    send(0, 'un'); send(0, 'deux')
    check('7450' in pg.locator('#rpmc').inner_text(), 'le dernier tir s\'affiche sur la carte')
    check('80' in pg.locator('#rpmc').inner_text(), 'la batterie s\'affiche')
    check(pg.evaluate("window.__xss") is None and pg.locator('#rpmc img').count() == 0, "un nom de boîtier piégé n'exécute rien")
    pg.locator('#rpmc [data-swap]').click()
    check(pg.locator('#rpmc [data-off="1"]').count() == 1 and pg.locator('#rpmc [data-co="0"]').count() == 1, 'Inverser fait passer le boîtier côté joueur 2')
    pg.evaluate("window.__ble.devs[0].gatt.disconnect()")
    check(pg.locator('#rpmc [data-co="1"]').count() == 1 and 'Reconnecter' in pg.locator('#rpmc').inner_text(), 'coupure : bouton Reconnecter')
    pg.locator('#rpmc [data-co="1"]').click()
    attendre(pg, "document.querySelector('#rpmc [data-off=\"1\"]')")
    check(pg.evaluate("window.__ble.devs.length") == 1, 'reconnexion sans rouvrir la liste des appareils')
    check(not pg.errors, 'aucune erreur (bluetooth) ' + str(pg.errors))

    pg = setup(b, 'on', fake=True)
    pg.evaluate("window.__ble.mode='fail'")
    pg.locator('#rpmc [data-co="0"]').click(); pg.wait_for_timeout(300)
    check('impossible' in pg.locator('#rpmc').inner_text(), 'échec de connexion : message clair')
    pg.evaluate("window.__ble.mode=''")
    pg.locator('#rpmc [data-co="0"]').click(); pg.wait_for_timeout(300)
    check(pg.evaluate("window.__ble.devs.length") == 2 and pg.locator('#rpmc [data-off="0"]').count() == 1, 'après un échec, on peut choisir un autre boîtier')
    pg.evaluate("window.__ble.mode='hang'")
    pg.locator('#rpmc [data-co="1"]').click(); pg.wait_for_timeout(300)
    check(pg.locator('#rpmc [data-off="1"]').count() == 1, 'connexion bloquée : un bouton pour abandonner')
    if pg.locator('#rpmc [data-off="1"]').count():
        pg.locator('#rpmc [data-off="1"]').click()
        check(pg.locator('#rpmc [data-co="1"]').is_enabled(), "après abandon, le bouton Connecter revient")

    pg = setup(b, 'on', nobt=True)
    check('Safari' in pg.locator('#rpmc').inner_text() and pg.locator('#rpmc [data-co]').count() == 0, 'sans Bluetooth : explication, pas de bouton mort')

    # Dans l'appli iPhone, le Bluetooth passe par window.BeybeyNatif (dépôt beybey-ios)
    pg = setup(b, 'on', nobt=True)
    pg.evaluate("""() => { window.__n=[]; window.BeybeyNatif={ ouvrirBoitier: async o => { if((o.pris||[]).includes('X')) throw new Error('doublon');
        window.__n.push(o); return { id:'X', write: b => window.__n.push(b), close: () => {} }; } }; rpmPaint(); }""")
    pg.locator('#rpmc [data-co="0"]').click(); pg.wait_for_timeout(200)
    check(pg.locator('#rpmc [data-off="0"]').count() == 1 and pg.evaluate("window.__n[1]") == 0x51, 'appli iPhone : connexion par le Bluetooth natif')
    pg.evaluate("h => window.__n[0].onBytes(Uint8Array.from(h.match(/../g), x => parseInt(x, 16)))", V['un']['status'])
    check('80' in pg.locator('#rpmc').inner_text(), 'appli iPhone : les paquets sont lus')
    pg.locator('#rpmc [data-co="1"]').click(); pg.wait_for_timeout(200)
    check('déjà pris' in pg.locator('#rpmc').inner_text(), 'appli iPhone : un boîtier ne sert pas deux joueurs')
    pg.evaluate("window.__n[0].onLost()")
    check('Reconnecter' in pg.locator('#rpmc').inner_text(), 'appli iPhone : coupure signalée')

    pg = setup(b, 'demo', lang='en')
    check('Connect' in pg.locator('#rpmc').inner_text() and 'Connecter' not in pg.locator('#rpmc').inner_text(), 'traduit en anglais')
    b.close()

print(f'\n{len(fails)} échec(s)')
sys.exit(1 if fails else 0)
