"""Пакет для розробників сайту: README (з даних story.json) + архів web3d/STICKBOX_01_<rev>_web3d.zip.

    cd cad && /opt/cadenv/bin/python make_web_3d.py && /opt/cadenv/bin/python make_web_3d_pack.py
"""
import json
import os
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
W3 = os.path.join(ROOT, "web3d")
S = json.load(open(os.path.join(W3, "story.json")))
REV = S["revision"]
ZIP = os.path.join(W3, f"STICKBOX_01_{REV}_web3d.zip")

WHAT = {   # що робить кожен розділ (для таблиці)
    "hero": "виріб із девайсом повільно обертається",
    "drop": "вигляд зверху; стік `stick_demo` з'являється над отвором і падає всередину",
    "reservoir": "«рентген» корпусу; 80 стіків `stick_00…79` з'являються знизу вгору",
    "device": "девайс виймається з тримача на 70 мм і повертається; камера трохи віддаляється",
    "nfc": "вигляд зверху, «рентген»; мітка `nfc_tag` пульсує, над знаком NFC розходяться кола",
    "lid": "вигляд ззаду знизу, «рентген»; кришка зі шнуром висувається на 30 мм, стіки висипаються, кришка повертається",
    "explode": "розбирання: корпус +45, кришка −35, шнур −18, повсть +125, девайс +140, мітка −60 мм; камера віддаляється, виріб обертається",
    "assemble": "збирання й фінальний ракурс",
}
NODES = [
    ("STICKBOX_01", "корінь виробу; опорна точка — центр корпусу; анімований поворот (обертання за скролом)", "—"),
    ("body", "корпус (бетон) із заглибленнями логотипа", "concrete_sand"),
    ("body → logo_graphite", "фарба: STICK і знак «i»", "paint_graphite #4B4D4B"),
    ("body → logo_tiffany", "фарба: BOX, хвиля знака, знак NFC на верху", "paint_tiffany #24B6C2"),
    ("lid", "схована кришка-лоток із язичком", "concrete_sand_lid"),
    ("seal_cord", "ущільнювальний шнур Ø4 у канавці кришки", "silicone_cord"),
    ("felt_pad", "повстяна підкладка на дні кишені девайса", "felt"),
    ("nfc_tag", "NFC-мітка Ø25 під верхньою гранню (усередині)", "nfc_sticker"),
    ("device", "девайс (узагальнена форма, без логотипів)", "device_metal"),
    ("device → device_led, device_button", "світлова смужка й кнопка девайса", "device_led, device_button"),
    ("sticks_inside → stick_00…stick_79", "80 використаних стіків у резервуарі (один спільний меш); сховані — scale 0", "stick"),
    ("stick_demo", "стік для сцени «Стік — в отвір»", "stick"),
    ("story_camera", "камера історії (вертикальний кут 30°), анімована в кліпі story", "—"),
]


def readme():
    st = S["stats"]
    ntri = f"{st['triangles']:,}".replace(",", " ")
    L = [f"# STICKBOX 01 — 3D для сайту ({REV})", "",
         "Інтерактивна 3D-модель для сторінки, де виріб **обертається, розбирається, збирається й показує, як працює, під час "
         "прокручування**. Користувач також може повернути виріб, потягнувши його вбік.", "",
         "## Що в пакеті", "",
         "| Файл | Що це |", "|---|---|",
         f"| `stickbox_web.glb` | 3D-модель glTF 2.0 (бінарна): деталі — окремі іменовані вузли, анімація **story** ({S['animation']['duration_s']:.0f} с) "
         f"і камера **story_camera** в одному файлі. {st['glb_mb']} МБ, {ntri} трикутників |",
         "| `story.json` | Розділи історії: проміжок часу в анімації, заголовок, текст і факти; ефекти (рентген, світіння NFC); кольори |",
         "| `index.html` | Готова робоча сторінка (three.js 0.160): скрол керує анімацією, жест — обертанням. Еталон поведінки |",
         "| `poster.jpg` | Заглушка: поки модель вантажиться або якщо в браузері немає WebGL |",
         "| `preview/` | Кадри кожного розділу (`01_hero.jpg` …) і знімки сторінки на десктопі й телефоні |", "",
         "## Як подивитися демо", "",
         "Сторінка читає файли через `fetch`, тому відкривати її треба через вебсервер, а не подвійним клацанням:", "",
         "```bash", "cd STICKBOX_01_web3d   # тека з цим README", "python3 -m http.server 8000   # або: npx serve .", "```", "",
         "Далі — http://localhost:8000. three.js і шрифти підтягуються з CDN (jsDelivr, Google Fonts).", "",
         "## Модель `stickbox_web.glb`", "",
         "* **Одиниці — метри**, реальний розмір: 0.12 × 0.09 × 0.095 м (у доповненій реальності виріб буде справжнього розміру).",
         "* **Осі:** Y — угору, фронт виробу (з логотипом) дивиться в **+Z**.",
         "* **Опорні точки:** у кожної деталі — центр її габариту, тож деталь обертається й масштабується навколо себе.",
         "* **Матеріали:** PBR metal/roughness (кольори — у таблиці `story.json → materials`). Корпус і кришка мають окремі матеріали "
         "з тим самим кольором, щоб «рентген» корпусу не робив прозорою кришку.",
         "* **Сховані деталі** (стіки до своєї сцени) мають `scale = 0` — це звичайний спосіб у glTF, окремого прапорця видимості немає.", "",
         "| Вузол | Що це | Матеріал |", "|---|---|---|"]
    L += [f"| `{n}` | {w} | {m} |" for n, w, m in NODES]
    L += ["", f"## Анімація `story` ({S['animation']['duration_s']:.0f} с)", "",
          "Один кліп на всю історію. Інтерполяція — CUBICSPLINE з нульовими дотичними: на кожному ключовому кадрі рух плавно "
          "зупиняється й рушає. Прогрес скролу 0…1 перетворюється на час 0…22 с.", "",
          "| № | Розділ (`id`) | Час, с | Що відбувається | Ефекти |", "|---|---|---|---|---|"]
    fx = {e["type"]: e for e in S["effects"]}

    def eff(c):
        out = []
        for name, e in fx.items():
            if any(r[1] < c["t"][1] and r[2] > c["t"][0] for r in e["ramps"]):   # повна сила ефекту — в межах розділу
                out.append({"xray": "рентген", "glow": "світіння NFC"}[name])
        return ", ".join(out) or "—"
    for i, c in enumerate(S["chapters"]):
        L.append(f"| {i + 1} | {c['title']} (`{c['id']}`) | {c['t'][0]:g}–{c['t'][1]:g} | {WHAT.get(c['id'], '')} | {eff(c)} |")
    L += ["", "### Прив'язка до скролу (three.js)", "",
          "```js",
          "import * as THREE from 'three';",
          "import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';",
          "",
          "const gltf = await new GLTFLoader().loadAsync('stickbox_web.glb');",
          "scene.add(gltf.scene);",
          "const camera = gltf.cameras[0];                    // story_camera",
          "const mixer = new THREE.AnimationMixer(gltf.scene);",
          "const clip = THREE.AnimationClip.findByName(gltf.animations, 'story');",
          "mixer.clipAction(clip).play();",
          "",
          "// кожен кадр: progress 0…1 — частка прокрутки секції з історією",
          "const t = Math.min(progress * clip.duration, clip.duration - 1e-4);",
          "mixer.setTime(t);",
          "renderer.render(scene, camera);",
          "```", "",
          "* `mixer.setTime(t)` ставить усю сцену в стан моменту `t` — і вперед, і назад. Не зупиняйте дію (`paused`) і не ставте "
          "`LoopOnce`: тоді `setTime` перестає працювати після кінця кліпу.",
          "* Плавність: показуйте не сам прогрес, а наздоганяйте його — `tShow += (t − tShow) · (1 − e^(−dt/0.12))`.",
          "* Довжина скролу в демо — 42 vh на секунду анімації (≈9 екранів). Висота секції кожного розділу пропорційна його "
          "тривалості, тому текст розділу збігається з його сценою.",
          "* З GSAP ScrollTrigger: `ScrollTrigger.create({ trigger: '#story', start: 'top top', end: 'bottom bottom', scrub: true, "
          "onUpdate: (s) => { progress = s.progress; } })`.", "",
          "### Камера", "",
          "* `story_camera` анімована в тому самому кліпі: наближення до девайса й віддалення під час розбирання.",
          "* На широкому екрані демо зсуває зображення праворуч від тексту: `camera.setViewOffset(w, h, −0.12·w, 0, w, h)`.",
          "* На вертикальному екрані демо збільшує `fov`, щоб горизонтальний кут був не менше 30°.",
          "* Можна взяти свою камеру (наприклад, OrbitControls): обертання виробу в історії зроблене поворотом вузла `STICKBOX_01`, "
          "а не камерою, тож воно лишиться.", "",
          "### Обертання жестом", "",
          "Після `mixer.setTime` демо домножує поворот кореня на поворот користувача навколо вертикалі: "
          "`root.quaternion.multiply(q.setFromAxisAngle(Y, userYaw))`. Після відпускання `userYaw` плавно повертається до 0. "
          "На полотні — `touch-action: pan-y`: горизонтальний жест обертає, вертикальний прокручує сторінку.", "",
          "## Ефекти, яких немає в glTF (вмикає сторінка)", "",
          f"* **Рентген** (`xray`): вузли {', '.join('`' + n + '`' for n in fx['xray']['nodes'])} стають прозорими "
          f"(`opacity = {fx['xray']['opacity']}`, `transparent = true`, `depthWrite = false`), щоб було видно стіки й мітку. "
          "Проміжки — `story.json → effects[].ramps`: `[початок, повністю, початок спаду, кінець]` у секундах анімації.",
          f"* **Світіння NFC** (`glow`): пульс `emissive` матеріалу мітки кольором {fx['glow']['color']} і кола над знаком NFC "
          f"у точці `nfc_symbol_pos_m` = {S['nfc_symbol_pos_m']} (координати у вузлі `STICKBOX_01`).",
          "* **Бетон із вкрапленнями** (необов'язково): у glTF корпус має рівний колір; вкраплення додає шейдер `speckle()` в `index.html`.",
          f"* **Кольори бетону** (CMF): {', '.join(f'{k} {v}' for k, v in S['cmf_presets'].items())} — змінюється `baseColor` "
          "матеріалів `concrete_sand` і `concrete_sand_lid`.", "",
          "## Альтернатива: `<model-viewer>` (простіше, з AR)", "",
          "```html",
          '<script type="module" src="https://cdn.jsdelivr.net/npm/@google/model-viewer@3.4.0/dist/model-viewer.min.js"></script>',
          '<model-viewer id="mv" src="stickbox_web.glb" animation-name="story" camera-controls ar poster="poster.jpg"></model-viewer>',
          "<script>",
          "  const mv = document.getElementById('mv');",
          "  mv.addEventListener('load', () => mv.pause());",
          "  addEventListener('scroll', () => { mv.currentTime = progress() * 22; });   // progress() — ваш прогрес 0…1",
          "</script>",
          "```", "",
          "`<model-viewer>` бере власну камеру (не `story_camera`) і не має рентгена та світіння, зате дає кнопку «у вашій кімнаті» "
          "(AR) у справжньому розмірі. Для iPhone йому потрібен USDZ: його можна вказати в `ios-src` або дозволити model-viewer "
          "згенерувати з GLB — перевірте на пристрої.", "",
          "## Продуктивність", "",
          f"* {st['glb_mb']} МБ без стиснення; сервер має віддавати `.glb` з gzip або brotli. Ще менше — `gltf-transform meshopt` "
          "(тоді в GLTFLoader потрібен `setMeshoptDecoder`). Не застосовуйте до файлу «optimize» зі злиттям мешів: вузли деталей "
          "потрібні для анімації.",
          f"* {st['triangles']:,} трикутників".replace(",", " ") + ", 94 вузли; стіки — один спільний меш на 81 вузол.",
          "* Демо малює кадр лише тоді, коли змінюється час, жест або йде світіння, і обмежує `pixelRatio` двома.",
          "* `poster.jpg` показуйте одразу, а модель вантажте ліниво (коли секція наближається до екрана).", "",
          "## Тексти й час", "",
          "Тексти розділів — у `story.json → chapters` (title, text, facts). Час розділів (`t`) прив'язаний до анімації: якщо змінювати "
          "сюжет, модель і `story.json` генеруються разом із CAD: `cd cad && python make_web_3d.py`.", "",
          "## Ліцензії", "",
          "three.js — MIT. Шрифти демо-сторінки (Montserrat — шрифт логотипа, Inter, JetBrains Mono) — SIL Open Font License, "
          "Google Fonts. Модель виробу — STICKBOX.", ""]
    return "\n".join(L)


def main():
    text = readme()
    open(os.path.join(W3, "README.md"), "w", encoding="utf-8").write(text)
    top = f"STICKBOX_01_web3d"
    files = ["stickbox_web.glb", "story.json", "index.html", "poster.jpg", "README.md"]
    if os.path.exists(ZIP):
        os.remove(ZIP)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in files:
            z.write(os.path.join(W3, f), f"{top}/{f}")
        for f in sorted(os.listdir(os.path.join(W3, "preview"))):
            z.write(os.path.join(W3, "preview", f), f"{top}/preview/{f}")
    print("zip", ZIP, round(os.path.getsize(ZIP) / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
