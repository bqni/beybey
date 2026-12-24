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
            check(pg.locator('#dimv').count() == 0, 'pas de voile sombre pendant le round filmé')
            pg.evaluate("score(0,1,'Spin')")
            check(attendre(pg, '!!VID.last && VID.last.size>0', 8000), 'le round filmé est enregistré')
            if SHOTS: pg.wait_for_timeout(800); pg.screenshot(path=str(SHOTS / 'ralenti.png'))
        check(not pg.errors, f'{nom} : aucune erreur ' + str(pg.errors))
        pg.context.close()

    # réglages : rien d'inutile sur un iPhone normal, les réglages Duo seulement sur un Duo
    OPTS = "(st.tab='opts', draw(), document.getElementById('main').innerText)"
    for natif in (True, False):
        pg = setup(b, natif, True); t = pg.evaluate(OPTS).lower()
        qui = 'appli' if natif else 'site'
        check(('zoom de la page' in t) != natif, f'{qui} : réglage zoom seulement sur le site')
        check(("installer l'appli" in t) != natif, f'{qui} : notice d\'installation seulement sur le site')
        check('filtre sombre' not in t and 'assombrit' not in t, f'{qui} : plus de filtre sombre')
        check('arène posée' not in t and 'écran extérieur' not in t and 'position du pli' not in t, f'{qui} : iPhone normal, aucun réglage Duo')
        check('version v35' in t and 'fenêtre' not in t, f'{qui} : la version seule, sans la ligne technique')
        check(t.count('avant\narrière') == 1 and 'compteurs rpm' in t, f'{qui} : un seul choix de caméra, option RPM présente')
        pg.evaluate("vidSet('camx','user')")
        check(pg.evaluate("vFace()") == 'user', f'{qui} : le choix de caméra est bien utilisé')
        pg.evaluate("st.tab='match'; draw()")
        check('posée' not in pg.evaluate("document.querySelector('.vmc').innerText").lower(), f'{qui} : pas de raccourci Arène posée')
        pg.context.close()
    # trépied : l'écran reste allumé pendant le match, et les messages parlent de l'appli, pas de Safari
    pg = setup(b, False, True); pg.add_init_script("window.__ecran=[]; window.BeybeyNatif={ecranAllume:o=>window.__ecran.push(o)};"); pg.reload(wait_until='networkidle')
    pg.evaluate("""() => { const t={mode:'stock',src:'own',stock:0,blade:0,ratchet:0,bit:0,cg:-1,cb:'',cr:'',ci:''};
      st.m.mode='simple'; st.m.p[0][0]={...t}; st.m.p[1][0]={...t}; st.tab='match'; draw(); startMatch(); }""")
    pg.wait_for_timeout(500)
    check(pg.evaluate('window.__ecran.at(-1)') is True, 'appli : écran gardé allumé pendant le match')
    pg.evaluate("stopMatch()"); pg.wait_for_timeout(200)
    check(pg.evaluate('window.__ecran.at(-1)') is False, 'appli : mise en veille rendue après le match')
    pg.evaluate("""() => { navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('non','NotAllowedError')); st.tab='match'; draw(); startMatch(); }""")
    pg.wait_for_timeout(500)
    m = pg.evaluate("document.getElementById('vtoast')?.textContent||''")
    check('Beybey' in m and 'Safari' not in m, f'appli : caméra refusée, le message renvoie aux réglages de Beybey ({m[:60]})')
    pg.evaluate("stopMatch()")
    pg.evaluate(OPTS)
    h = pg.evaluate("""[...document.querySelectorAll('a')].find(a=>/CREDITS/.test(a.getAttribute('href')))?.getAttribute('href')||''""")
    check(h.startswith('https://'), f'appli : le lien Crédits ouvre Safari ({h})')
    pg.context.close()
    # finitions : rien ne parle de navigateur dans l'appli, et un appui long ne sélectionne pas l'écran
    for lang, interdit, attendu in (('fr', ('navigateur', 'safari'), 'supprimer'), ('en', ('browser', 'safari', 'navigateur'), 'delet')):
        pg = setup(b, True, False); pg.add_init_script(f"localStorage.setItem('arene_lang','{lang}');"); pg.reload(wait_until='networkidle')
        pg.evaluate("st.tab='opts'; draw(); document.querySelectorAll('.ntc').forEach((e,i)=>ntToggle(i)); rmShow()"); pg.wait_for_timeout(400)
        txt = pg.evaluate("document.body.textContent").lower()
        vu = pg.evaluate("[...document.querySelectorAll('.nts, #rm')].map(e=>e.textContent).join(' ')").lower()
        check(not any(m in vu for m in interdit) and attendu in vu, f'appli ({lang}) : notices et rappel parlent de l\'appli ' + str([m for m in interdit if m in vu]))
        if lang == 'fr':
            check(pg.evaluate("getComputedStyle(document.querySelector('.ntb li, .ntb p')).userSelect") == 'none', 'appli : un appui long ne sélectionne pas le texte')
            check(pg.evaluate("(()=>{ const i=document.createElement('input'); document.body.appendChild(i); return getComputedStyle(i).userSelect; })()") != 'none', 'appli : les champs de saisie restent modifiables')
        pg.context.close()
    # 60 images/s par défaut, 30 au choix ; mises à jour dans les Options
    pg = setup(b, False, True)
    pg.add_init_script("""window.__fps=[]; const g=MediaDevices.prototype.getUserMedia; MediaDevices.prototype.getUserMedia=function(c){ window.__fps.push(c.video.frameRate.ideal); return g.call(this,c); };
      const cs=HTMLCanvasElement.prototype.captureStream; window.__cs=[]; HTMLCanvasElement.prototype.captureStream=function(f){ window.__cs.push(f); return cs.call(this,f); };
      window.__maj=[]; window.BeybeyNatif={maj:{web:1798138950, chercher:async f=>{ window.__maj.push(['chercher',!!f]); return window.__rep||'a-jour'; }, installer:async()=>{ window.__maj.push(['installer']); return true; }}};""")
    pg.reload(wait_until='networkidle')
    for choix, attendu in ((None, 60), ('30', 30)):
        if choix: pg.evaluate("vidSet('fps','30')")
        pg.evaluate("""() => { window.__fps=[]; window.__cs=[]; const t={mode:'stock',src:'own',stock:0,blade:0,ratchet:0,bit:0,cg:-1,cb:'',cr:'',ci:''};
          st.m.mode='simple'; st.m.p[0][0]={...t}; st.m.p[1][0]={...t}; st.tab='match'; draw(); startMatch(); }""")
        pg.wait_for_timeout(1200)
        pg.locator('.side.p0 .rdy').click(); pg.locator('.side.p1 .rdy').click(); attendre(pg, "G.phase==='fight'"); pg.wait_for_timeout(500)
        v = pg.evaluate('[window.__fps.at(-1), window.__cs.at(-1)]')
        check(v == [attendu, attendu], f'vidéo à {attendu} images/s (caméra et enregistrement : {v})')
        pg.evaluate('stopMatch()')
    pg.evaluate(OPTS)
    check(pg.locator('button:has-text("Chercher une mise à jour")').count() == 1, 'appli : bouton de mise à jour dans les Options')
    pg.locator('button:has-text("Chercher une mise à jour")').click(); pg.wait_for_timeout(400)
    check('à jour' in pg.evaluate("document.getElementById('majinfo')?.textContent||''"), 'appli : « à jour » affiché')
    pg.evaluate("window.__rep='prete'"); pg.locator('button:has-text("Chercher une mise à jour")').click(); pg.wait_for_timeout(400)
    pg.locator('button:has-text("Installer maintenant")').click(); pg.wait_for_timeout(300)
    check(pg.evaluate('window.__maj') == [['chercher', True], ['chercher', True], ['installer']], 'appli : chercher puis installer')
    check(pg.evaluate("typeof window.startMatch==='function' && !!document.querySelector('#tabs button')"), 'appli : le signal « tout va bien » a ses repères')
    pg.context.close()
    pg = setup(b, False, False); pg.evaluate(OPTS)
    check(pg.locator('button:has-text("mise à jour")').count() == 0, 'site : pas de bouton de mise à jour')
    pg.context.close()
    # trouvés au clic au hasard : un nom très long élargit le comparatif ; copie du lien refusée
    ctx = b.new_context(viewport={'width': 393, 'height': 852}, service_workers='block', locale='fr-FR')
    ctx.add_init_script("""localStorage.setItem('arene_lang','fr'); localStorage.setItem('arene_custom', JSON.stringify([{id:2000000000001,blade:'Très Long Nom De Toupie Personnalisée XXL',ratchet:'3-60',bit:'Flat',ligne:'BX',typeBlade:'Attack',typeToupie:'Attack',poidsBlade:33,poidsRatchet:6,poidsBit:2}]));""")
    pg = ctx.new_page(); pg.errors = []; pg.on('pageerror', lambda e: pg.errors.append(str(e)))
    pg.goto(URL, wait_until='networkidle'); pg.evaluate("setTab('build')"); pg.wait_for_timeout(600)
    w = pg.evaluate('document.documentElement.scrollWidth'); check(w <= 393, f'nom très long : le Build tient dans l\'écran ({w}px)')
    pg.evaluate("""() => { navigator.share=undefined; Object.defineProperty(navigator,'clipboard',{value:{writeText:()=>Promise.reject(new Error('non'))},configurable:true}); QRU='https://bqni.github.io/beybey/#s=abc'; qrSend(); }""")
    pg.wait_for_timeout(400)
    check(not pg.errors and '#s=abc' in pg.evaluate("document.body.innerText"), 'copie refusée : pas d\'erreur, le lien est affiché ' + str(pg.errors[:1]))
    pg.context.close()
    # le système coupe l'image en plein match : l'ancien micro ne doit pas rester ouvert
    pg = setup(b, False, True)
    pg.add_init_script("window.__flux=[]; const g=MediaDevices.prototype.getUserMedia; MediaDevices.prototype.getUserMedia=async function(c){ const s=await g.call(this,c); window.__flux.push(s); return s; };")
    pg.reload(wait_until='networkidle')
    pg.evaluate("""() => { const t={mode:'stock',src:'own',stock:0,blade:0,ratchet:0,bit:0,cg:-1,cb:'',cr:'',ci:''}; st.m.mode='simple'; st.m.p[0][0]={...t}; st.m.p[1][0]={...t}; st.tab='match'; draw(); startMatch(); }""")
    pg.wait_for_timeout(1200)
    pg.evaluate("const v=window.__flux[0].getVideoTracks()[0]; v.stop(); v.dispatchEvent(new Event('ended'))"); pg.wait_for_timeout(2500)
    check(pg.evaluate("window.__flux.length>=2"), 'image coupée : la caméra est relancée')
    pg.evaluate('stopMatch()'); pg.wait_for_timeout(1500)
    ouvertes = pg.evaluate("window.__flux.flatMap(s=>s.getTracks()).filter(t=>t.readyState==='live').map(t=>t.kind)")
    check(ouvertes == [], f'après le match : ni caméra ni micro ouverts {ouvertes}')
    pg.context.close()
    ctx = b.new_context(viewport={'width': 700, 'height': 780}, has_touch=True, is_mobile=True, service_workers='block', locale='fr-FR')
    ctx.add_init_script("localStorage.setItem('arene_lang','fr');")
    pg = ctx.new_page(); pg.goto(URL, wait_until='networkidle')
    t = pg.evaluate(OPTS).lower()
    check('arène posée' in t and 'écran extérieur' in t, 'iPhone Duo déplié : réglages Duo visibles')
    pg.set_viewport_size({'width': 393, 'height': 852}); pg.reload(wait_until='networkidle')
    check('arène posée' in pg.evaluate(OPTS).lower(), 'iPhone Duo refermé : réglages Duo gardés')
    ctx.close()
    b.close()
print('ÉCHECS : ' + str(fails) if fails else 'tout passe')
sys.exit(1 if fails else 0)
