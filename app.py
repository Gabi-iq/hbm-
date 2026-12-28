# Запуск: кнопка ▶ на этом файле или команда streamlit run app.py
import subprocess
import sys

if __name__ == "__main__":
    try:
        from streamlit.runtime import exists
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "streamlit>=1.40", "Pillow"])
        from streamlit.runtime import exists
    if not exists():
        subprocess.run([sys.executable, "-m", "streamlit", "run", __file__, "--server.showEmailPrompt=false"])
        sys.exit()

from PIL import Image, ImageOps
from pathlib import Path
import base64
import copy
import hmac
import html
import io
import json
import os
import re
import streamlit as st
import uuid
import zipfile

# ===== content_manager =====
ROOT = Path(__file__).resolve().parent
CONTENT, DRAFT, PHOTOS = ROOT / "content.json", ROOT / "draft.json", ROOT / "assets" / "photos"
BLANK = {"awards": {"title": "", "text": ""}, "photos": {"file": "", "caption": "", "date": "", "story": ""}}

def photo_path(name):
    """Фото из assets/photos, а если папки потерялись при загрузке, то рядом с app.py."""
    name = Path(name).name
    path = PHOTOS / name
    return path if path.is_file() else ROOT / name


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)

def clean(new, base, key=""):
    """Приводит импортированные данные к структуре base."""
    if isinstance(base, dict):
        new = new if isinstance(new, dict) else {}
        return {k: clean(new.get(k), v, k) for k, v in base.items()}
    if isinstance(base, list):
        if key in BLANK:
            return [clean(x, BLANK[key]) for x in new] if isinstance(new, list) else base
        new = new if isinstance(new, list) else []
        return [clean(new[i] if i < len(new) else None, v) for i, v in enumerate(base)]
    if key == "correct":
        return new if new in (0, 1, 2) else base
    if not isinstance(new, str):
        return base
    if base.startswith("#") and not re.fullmatch(r"#[0-9a-fA-F]{6}", new):
        return base
    return new[:1].upper() if key == "letter" and len(base) <= 1 else new

def problems(c):
    out = []
    for i, q in enumerate(c["questions"], 1):
        if not q["question"].strip() or not all(o.strip() for o in q["options"]):
            out.append(f"Вопрос {i}: заполните вопрос и все три варианта.")
        if not q["letter"].isalnum():
            out.append(f"Вопрос {i}: укажите одну букву или цифру пароля.")
    return out

def add_photo(data):
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    img.thumbnail((1600, 1600))
    PHOTOS.mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex + ".jpg"
    img.save(PHOTOS / name, quality=85)
    return name

def remove_unused(*contents):
    used = {p["file"] for c in contents for p in c["photos"]}
    for f in PHOTOS.glob("*.jpg"):
        if f.name not in used:
            f.unlink()

def backup(c):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("content.json", json.dumps(c, ensure_ascii=False, indent=2))
        for p in c["photos"]:
            f = photo_path(p["file"])
            if f.is_file():
                z.write(f, "photos/" + f.name)
    return buf.getvalue()

def restore(filename, data, base):
    if not filename.lower().endswith(".zip"):
        raw = json.loads(data.decode("utf-8-sig"))
        if not isinstance(raw, dict) or "questions" not in raw:
            raise ValueError("Это не файл настроек подарка")
        return clean(raw, base)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        c = restore("content.json", z.read("content.json"), base)
        for p in c["photos"]:
            try:
                p["file"] = add_photo(z.read("photos/" + Path(p["file"]).name))
            except KeyError:
                p["file"] = ""
    return c


# ===== styles =====
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,500;0,700;1,500&family=Montserrat:wght@400;500&display=swap');
header,footer,#MainMenu,[data-testid="stToolbar"],[data-testid="stDecoration"]{display:none!important}
.stApp{background:var(--bg);color:var(--text);font-family:Montserrat,sans-serif}
.block-container{max-width:860px;padding:2rem 1rem 4rem}
.stApp h1,.stApp h2,.stApp h3{font-family:'Cormorant Garamond',serif;color:var(--text);text-align:center}
.stApp h1{font-size:clamp(2.6rem,9vw,4.6rem);line-height:1.05}
.center{text-align:center;line-height:1.7}
.paper{background:var(--card);border:1px solid var(--gold);outline:1px solid var(--gold);outline-offset:-9px;border-radius:6px;padding:2.2rem 1.6rem;margin:1rem 0;text-align:center;line-height:1.8;box-shadow:0 14px 34px #5a40201f;overflow-wrap:anywhere;animation:rise .9s}
.big{font-family:'Cormorant Garamond',serif;font-size:1.45rem}
.flowers{font-size:2rem;text-align:center;letter-spacing:.5rem;color:var(--gold)}
.petal{position:fixed;top:-8%;color:var(--gold);opacity:.55;pointer-events:none;animation:fall 12s linear infinite}
.stElementContainer:has(.stButton){width:100%!important}
.stButton{display:flex;justify-content:center}
.stButton button,.stDownloadButton button{border-radius:40px;border:1px solid var(--gold);background:var(--card);color:var(--text);padding:.65rem 1.7rem;transition:.25s}
.stButton button:hover{background:var(--gold);color:#fff;border-color:var(--gold)}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:1rem;align-items:start}
details summary{cursor:pointer;list-style:none;text-align:center}
details summary::-webkit-details-marker{display:none}
.award,.env{background:var(--card);border:1px solid var(--gold);border-radius:14px;padding:1.2rem}
.medal{font-size:2.6rem}
.award[open] .prize{animation:prize .9s;border-top:1px solid var(--gold);margin-top:1rem;text-align:center}
.flap{height:110px;position:relative;background:linear-gradient(#0000,#0000),var(--bg);border:1px solid var(--gold);margin-bottom:.8rem;perspective:500px}
.flap:before{content:"";position:absolute;inset:0;background:var(--card);border-bottom:2px solid var(--gold);clip-path:polygon(0 0,100% 0,50% 75%);transform-origin:top;transition:transform .8s}
.flap:after{content:"♥";position:absolute;left:0;right:0;top:55px;color:var(--gold);font-size:1.8rem}
.env[open] .flap:before{transform:rotateX(180deg)}
.env[open] .note{animation:prize 1s .3s both;padding-top:1rem;text-align:center;line-height:1.8}
.pol{background:#fff;padding:10px 10px 4px;box-shadow:0 8px 22px #0002;rotate:-2deg;color:#3b3025}
.pol:nth-child(even){rotate:2deg}
.pol img{width:100%;aspect-ratio:1;object-fit:cover}
.pol[open]{position:fixed;inset:0;z-index:999999;rotate:0deg;overflow:auto;background:#fffdf8;padding:1rem;text-align:center}
.pol[open] img{aspect-ratio:auto;max-height:70vh;object-fit:contain}
.hint{display:none}.pol[open] .hint{display:block}
@keyframes rise{from{opacity:0;transform:translateY(24px)}}
@keyframes prize{from{opacity:0;transform:scale(.6) rotate(-6deg)}}
@keyframes fall{to{transform:translateY(115vh) rotate(360deg)}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""

def apply(c):
    root = ":root{--bg:%(background)s;--card:%(card)s;--gold:%(gold)s;--text:%(text)s}" % c["colors"]
    st.markdown(f"<style>{CSS}{root}</style>", unsafe_allow_html=True)


# ===== components =====
def t(s):
    s = html.escape(str(s)).replace("\r", "").replace("\n", "<br>")
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)

def show(markup):
    st.markdown(markup, unsafe_allow_html=True)

def paper(body, cls=""):
    show(f'<div class="paper {cls}">{body}</div>')

def title(s):
    show(f"<h1>{t(s)}</h1>")

def petals():
    show("".join(f'<span class="petal" style="left:{i*11+3}%;animation-delay:{i*1.3%7}s">✿</span>' for i in range(9)))

def awards(items):
    show('<div class="grid">' + "".join(
        f'<details class="award"><summary><div class="medal">🏅</div><div class="big">{t(a["title"])}</div>Вручить награду</summary>'
        f'<div class="prize"><div class="medal">🎖️</div><div class="big">Диплом: {t(a["title"])}</div><p>{t(a["text"])}</p></div></details>'
        for a in items) + "</div>")

def envelopes(items):
    show('<div class="grid">' + "".join(
        f'<details class="env"><summary><div class="flap"></div><div class="big">{t(e["title"])}</div>{t(e["description"])}</summary>'
        f'<div class="note">{t(e["text"])}<div class="flowers">❀</div></div></details>' for e in items) + "</div>")

def gallery(photos):
    cards = []
    for p in photos:
        f = photo_path(p["file"])
        if not f.is_file():
            continue
        src = base64.b64encode(f.read_bytes()).decode()
        cards.append(f'<details class="pol"><summary><img alt="{html.escape(p["caption"])}" src="data:image/jpeg;base64,{src}">'
                     f'<div class="big">{t(p["caption"])}</div><div>{t(p["date"])}</div><div class="hint"><p>{t(p["story"])}</p><b>Нажми, чтобы закрыть</b></div></summary></details>')
    if cards:
        show('<div class="grid">' + "".join(cards) + "</div>")
    else:
        paper('<div class="flowers">✿ ❀ ✿</div><div class="big">Здесь скоро появятся наши воспоминания</div>')


# ===== editor =====
def password():
    try:
        return str(st.secrets["admin_password"])
    except Exception:
        return os.getenv("ADMIN_PASSWORD", "")

def draft():
    s = st.session_state
    if "draft" not in s:
        base = read(CONTENT)
        s.draft = clean(read(DRAFT), base) if DRAFT.exists() else base
        s.v = 0
    return s.draft

def reload(msg):
    st.session_state.v += 1
    st.session_state.msg = msg
    st.rerun()

def field(obj, key, label, path, area=False):
    widget = st.text_area if area else st.text_input
    obj[key] = widget(label, obj[key], key=f"{st.session_state.v}:{path}:{key}")

def render():
    s = st.session_state
    if not s.get("admin"):
        st.title("Редактор подарка")
        secret = password()
        if not secret:
            st.error("Задайте admin_password в Secrets или переменную ADMIN_PASSWORD.")
            return
        entered = st.text_input("Пароль администратора", type="password")
        if st.button("Войти"):
            if hmac.compare_digest(entered.encode(), secret.encode()):
                s.admin = True
                st.rerun()
            st.error("Неверный пароль")
        return
    d = draft()
    st.title("Редактор подарка")
    if "msg" in s:
        st.success(s.pop("msg"))
    top = st.container()
    tabs = st.tabs(["Главная", "Квест", "Открытка", "Награды", "Письма", "Фото", "Финал", "Цвета"])
    with tabs[0]:
        field(d, "site_title", "Название сайта", "m")
        field(d, "welcome_title", "Заголовок", "m")
        field(d, "welcome_text", "Приветствие", "m", True)
    with tabs[1]:
        for i, q in enumerate(d["questions"]):
            with st.expander(f"Вопрос {i+1}"):
                field(q, "question", "Вопрос", f"q{i}")
                for j in range(3):
                    field(q["options"], j, f"Вариант {j+1}", f"q{i}")
                q["correct"] = st.selectbox("Правильный вариант", [0, 1, 2], q["correct"], format_func=lambda x: f"Вариант {x+1}", key=f"{s.v}:c{i}")
                field(q, "letter", "Буква пароля (одна)", f"q{i}")
                q["letter"] = q["letter"].strip()[:1].upper()
        st.info("Пароль: " + "".join(q["letter"] for q in d["questions"]))
    with tabs[2]:
        for k, label in [("title", "Заголовок"), ("text", "Поздравление"), ("signature", "Подпись"), ("letter", "Письмо по кнопке")]:
            field(d["card"], k, label, "card", k in ("text", "letter"))
    with tabs[3]:
        for i, a in enumerate(d["awards"]):
            with st.expander(a["title"] or f"Награда {i+1}"):
                field(a, "title", "Номинация", f"a{i}")
                field(a, "text", "За что", f"a{i}", True)
                if st.button("Удалить награду", key=f"{s.v}:da{i}"):
                    d["awards"].pop(i)
                    write(DRAFT, d)
                    reload("Награда удалена")
        if st.button("Добавить награду"):
            d["awards"].append({"title": "Новая награда", "text": ""})
            write(DRAFT, d)
            reload("Награда добавлена")
    with tabs[4]:
        for i, e in enumerate(d["envelopes"]):
            with st.expander(f"Конверт {i+1}"):
                field(e, "title", "Название", f"e{i}")
                field(e, "description", "Описание", f"e{i}")
                field(e, "text", "Письмо", f"e{i}", True)
    with tabs[5]:
        files = st.file_uploader("Новые фотографии", ["jpg", "jpeg", "png", "webp"], accept_multiple_files=True, key=f"{s.v}:up")
        if files and st.button("Добавить в галерею"):
            bad = 0
            for f in files:
                try:
                    d["photos"].append({"file": add_photo(f.getvalue()), "caption": "", "date": "", "story": ""})
                except Exception:
                    bad += 1
            write(DRAFT, d)
            reload(f"Добавлено: {len(files)-bad}, не удалось прочитать: {bad}")
        for i, p in enumerate(d["photos"]):
            path = photo_path(p["file"])
            if path.is_file():
                st.image(str(path), width=180)
            else:
                st.warning("Файл фото отсутствует. Замените или удалите его.")
            field(p, "caption", "Подпись", f"p{i}")
            field(p, "date", "Дата или год", f"p{i}")
            field(p, "story", "История", f"p{i}", True)
            new = st.file_uploader("Заменить фото", ["jpg", "jpeg", "png", "webp"], key=f"{s.v}:r{i}")
            replace = new is not None and st.button("Заменить", key=f"{s.v}:rb{i}")
            delete = st.button("Удалить фото", key=f"{s.v}:dp{i}")
            if replace:
                try:
                    p["file"] = add_photo(new.getvalue())
                except Exception:
                    st.error("Не удалось прочитать изображение")
                    replace = False
            if delete:
                d["photos"].pop(i)
            if replace or delete:
                write(DRAFT, d)
                reload("Галерея обновлена")
    with tabs[6]:
        field(d["final"], "title", "Заголовок", "f")
        field(d["final"], "intro", "Вступление", "f", True)
        field(d["final"], "letter", "Большое письмо", "f", True)
    with tabs[7]:
        for k, label in [("background", "Фон"), ("card", "Карточки"), ("gold", "Акцент"), ("text", "Текст")]:
            d["colors"][k] = st.color_picker(label, d["colors"][k], key=f"{s.v}:{k}")
    write(DRAFT, d)  # черновик переживает обновление страницы
    with top:
        a, b, c = st.columns(3)
        if a.button("Предпросмотр сайта"):
            s.preview = True
            st.query_params.update(s="0", q="0")
            st.rerun()
        if b.button("Сохранить изменения"):
            errors = problems(d)
            for e in errors:
                st.error(e)
            if not errors:
                write(CONTENT, d)
                remove_unused(d)
                st.success("Сохранено")
        if c.button("Сбросить изменения"):
            s.draft = copy.deepcopy(read(CONTENT))
            write(DRAFT, s.draft)
            remove_unused(s.draft)
            reload("Вернули последнюю сохранённую версию")
        with st.expander("Экспортировать настройки / Импортировать настройки"):
            st.download_button("Экспортировать настройки (ZIP с фото)", backup(d), "gift_backup.zip")
            up = st.file_uploader("Файл ZIP или JSON", ["zip", "json"], key=f"{s.v}:imp")
            if up and st.button("Импортировать настройки"):
                try:
                    s.draft = restore(up.name, up.getvalue(), read(CONTENT))
                except Exception:
                    st.error("Не удалось прочитать файл настроек")
                else:
                    write(DRAFT, s.draft)
                    reload("Импортировано. Проверьте и нажмите «Сохранить изменения».")


# ===== app =====
s = st.session_state
params = st.query_params
editing = params.get("edit") == "1"
preview = editing and s.get("admin") and s.get("preview")
content = draft() if preview else read(CONTENT)
st.set_page_config(page_title=content["site_title"] or "Подарок", page_icon="💐")

def num(name, top):
    try:
        return max(0, min(int(params.get(name, 0)), top))
    except ValueError:
        return 0

def go(stage, q=0):
    s.pop("choice", None)
    s.pop("opened", None)
    params.update(s=str(stage), q=str(q))
    st.rerun()

def next_button(label, stage):
    if st.button(label, key="next"):
        go(stage)

def quiz():
    i = num("q", 5)
    qs = content["questions"]
    title("Секретный квест")
    show(f'<div class="center">Пройдено: {i}/5<div class="flowers">{" ".join(t(q["letter"]) if n < i else "♡" for n, q in enumerate(qs))}</div></div>')
    st.progress(i / 5)
    if i == 5:
        paper("Все буквы собраны! Составь из них пароль и введи ниже.")
        entered = st.text_input("Секретный пароль")
        if st.button("Открыть открытку"):
            norm = lambda x: x.strip().upper().replace("Ё", "Е")
            if norm(entered) == norm("".join(q["letter"] for q in qs)):
                go(2)
            st.error("Почти! Посмотри на буквы ещё раз 💛")
        return
    q = qs[i]
    paper(f'Вопрос {i+1} из 5<div class="big">{t(q["question"])}</div>')
    right = s.get("choice") == (i, q["correct"])
    for j, option in enumerate(q["options"]):
        if st.button(option or f"Вариант {j+1}", key=f"o{i}{j}", disabled=right):
            s.choice = (i, j)
            st.rerun()
    if right:
        paper(f'✨ Верно! Твоя буква:<div class="big">{t(q["letter"])}</div>')
        if st.button("Дальше"):
            go(1, i + 1)
    elif s.get("choice", (None,))[0] == i:
        paper("Ой, не совсем! Но я всё равно тебя люблю. Попробуй ещё раз 🌷")

def site():
    apply(content)
    stage = num("s", 6)
    if preview and st.button("Вернуться в редактор"):
        s.preview = False
        st.rerun()
    if stage == 0:
        petals()
        show('<div class="flowers">✿ 💌 ✿</div>')
        title(content["welcome_title"])
        paper(t(content["welcome_text"]), "big")
        next_button("Начать приключение", 1)
    elif stage == 1:
        quiz()
    elif stage == 2:
        petals()
        c = content["card"]
        paper(f'<div class="flowers">❀ ✿ ❀</div><h1>{t(c["title"])}</h1><div class="big">{t(c["text"])}</div><p><i>{t(c["signature"])}</i></p><div class="flowers">✿ ❀ ✿</div>')
        if s.get("opened"):
            paper(t(c["letter"]), "big")
            next_button("Перейти к церемонии", 3)
        elif st.button("Открыть моё письмо"):
            s.opened = True
            st.rerun()
    elif stage == 3:
        title("MAMA AWARDS")
        show('<p class="center">Торжественная церемония. Нажимай на карточки.</p>')
        awards(content["awards"])
        next_button("К секретным конвертам", 4)
    elif stage == 4:
        title("Пять секретных конвертов")
        envelopes(content["envelopes"])
        next_button("К нашим воспоминаниям", 5)
    elif stage == 5:
        title("Галерея воспоминаний")
        gallery(content["photos"])
        next_button("Дальше", 6)
    else:
        petals()
        f = content["final"]
        title(f["title"])
        show(f'<p class="center">{t(f["intro"])}</p>')
        paper(t(f["letter"]), "big")
        next_button("Пройти ещё раз", 0)

if editing and not preview:
    render()
else:
    site()
