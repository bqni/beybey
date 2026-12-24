"""Appli iPhone : démo sans bouton, pas de plein écran natif, rien qui déborde, RPM sur la vidéo.
Lancer : python3 -m http.server 8765 (à la racine) puis python3 tests/e2e_app.py"""
import json, pathlib, sys
from playwright.sync_api import sync_playwright

URL = 'http://127.0.0.1:8765/'
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
fails = []
def check(cond, what):
    print(('ok   ' if cond else 'FAIL ') + what)
    if not cond: fails.append(what)
def attendre(pg, js, ms=12000):
    for _ in range(ms // 100):
        if pg.evaluate(js): return True
        pg.wait_for_timeout(100)
    return False

SPY = """window.__fs=0; Element.prototype.requestFullscreen=function(){ window.__fs++; return Promise.resolve(); };
window.__txt=[]; const ft=CanvasRenderingContext2D.prototype.fillText; CanvasRenderingContext2D.prototype.fillText=function(t,...a){ if(/RPM/.test(t)) window.__txt.push(String(t)); return ft.call(this,t,...a); };"""

def setup(b, natif, video):
    ctx = b.new_context(viewport={'width': 393, 'height': 852}, service_workers='block', locale='fr-FR', permissions=['camera', 'microphone'])
    ctx.add_init_script("localStorage.setItem('arene_lang','fr'); localStorage.setItem('arene_son','0'); localStorage.setItem('arene_rpm','demo');"
                        f"localStorage.setItem('arene_vid','{1 if video else 0}');")
    ctx.add_init_script(SPY)
    ctx.add_init_script("localStorage.setItem('arene_custom', JSON.stringify([{id:2e12,blade:'Testeur',ratchet:'3-60',bit:'Flat',ligne:'BX',typeBlade:'Attack',typeToupie:'Attack',poidsBlade:33,poidsRatchet:6,poidsBit:2}]));")
    if natif: ctx.add_init_script('window.BeybeyNatif={};')
    pg = ctx.new_page(); pg.errors = []
    pg.on('pageerror', lambda e: pg.errors.append(str(e)))
    pg.goto(URL, wait_until='networkidle')
    pg.evaluate("""() => { const t={mode:'stock',src:'own',stock:0,blade:0,ratchet:0,bit:0,cg:-1,cb:'',cr:'',ci:''};
      st.m.mode='simple'; st.m.target=7; st.m.p[0][0]={...t}; st.m.p[1][0]={...t}; st.tab='match'; draw(); }""")
    return pg

# rien de la moitié haute ne passe sous les boutons des joueurs
DEBORDE = """() => { const top=Math.min(...[...document.querySelectorAll('.arena .side')].map(e=>e.getBoundingClientRect().top));
  return Math.max(...[...document.querySelectorAll('.arena .mid > *')].map(e=>e.getBoundingClientRect().bottom))-top; }"""

with sync_playwright() as p:
    b = p.chromium.launch(args=['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'])
    for video in (False, True):
        nom = 'avec caméra' if video else 'sans caméra'
        pg = setup(b, True, video)
        pg.locator('.act .go').click(); pg.wait_for_timeout(1200)
        check(pg.evaluate('window.__fs') == 0, f'{nom} : appli iPhone, pas de plein écran demandé')
        d = pg.evaluate(DEBORDE); check(d <= 1, f'{nom} : avant le tir, rien sous les boutons ({d:.0f}px)')
        # la barre du haut de l'iPhone réapparaît sans évènement « resize »
        pg.evaluate("document.getElementById('ov').style.paddingTop='72px'"); pg.wait_for_timeout(400)
        d = pg.evaluate(DEBORDE); check(d <= 1, f'{nom} : moins de hauteur sans « resize », rien sous les boutons ({d:.0f}px)')
        if SHOTS: pg.screenshot(path=str(SHOTS / f'pret-{int(video)}.png'))
        pg.locator('.side.p0 .rdy').click(); pg.locator('.side.p1 .rdy').click()
        check(attendre(pg, "!!G && G.phase==='fight'"), f'{nom} : le combat démarre')
        ok = attendre(pg, "document.querySelectorAll('.sb [data-rpm]').length===2 && [...document.querySelectorAll('.sb [data-rpm]')].every(e=>/^\\d{4,5}$/.test(e.textContent))", 5000)
        check(ok, f'{nom} : démo, les RPM arrivent sans appuyer sur Connecter')
        pg.wait_for_timeout(600)
        d = pg.evaluate(DEBORDE); check(d <= 1, f'{nom} : pendant le combat, rien sous les boutons ({d:.0f}px)')
        if SHOTS: pg.screenshot(path=str(SHOTS / f'combat-{int(video)}.png'))
        if video:
            check(pg.evaluate('window.__txt.length>0'), 'RPM écrits sur la vidéo')
            pg.evaluate("score(0,1,'Spin')")
            check(attendre(pg, '!!VID.last && VID.last.size>0', 8000), 'le round filmé est enregistré')
            if SHOTS: pg.wait_for_timeout(800); pg.screenshot(path=str(SHOTS / 'ralenti.png'))
        check(not pg.errors, f'{nom} : aucune erreur ' + str(pg.errors))
        pg.context.close()
    b.close()
print('ÉCHECS : ' + str(fails) if fails else 'tout passe')
sys.exit(1 if fails else 0)
