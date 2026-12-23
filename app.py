"""SLYZ Academy: só biblioteca padrão do Python (3.9+) e SQLite."""
import hashlib, hmac, os, re, secrets, sqlite3, time
from html import escape as e
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from seed import seed
from gateway import payment_instructions

DB = os.getenv("DB_PATH", "slyz.db")
SECURE = os.getenv("COOKIE_SECURE") == "1"
FAILS = {}

def q(sql, *a):
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        with c:
            cur = c.execute(sql, a)
            return cur.fetchall() if cur.description else cur.lastrowid
    finally:
        c.close()

def one(sql, *a):
    r = q(sql, *a)
    return r[0] if r else None

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

def hash_pw(p, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.scrypt(p.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()

def init():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, login TEXT UNIQUE, pw TEXT, admin INT DEFAULT 0, last INT);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user INT REFERENCES users ON DELETE CASCADE, csrf TEXT, exp REAL, code INT);
    CREATE TABLE IF NOT EXISTS codes(id INTEGER PRIMARY KEY, hash TEXT UNIQUE, hint TEXT, user INT REFERENCES users ON DELETE CASCADE, exp REAL, revoked INT DEFAULT 0);
    CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY, title TEXT, about TEXT);
    CREATE TABLE IF NOT EXISTS lessons(id INTEGER PRIMARY KEY, course INT REFERENCES courses ON DELETE CASCADE, module TEXT, title TEXT, body TEXT, example TEXT, quiz TEXT);
    CREATE TABLE IF NOT EXISTS done(user INT REFERENCES users ON DELETE CASCADE, lesson INT REFERENCES lessons ON DELETE CASCADE, PRIMARY KEY(user,lesson));
    CREATE TABLE IF NOT EXISTS materials(id INTEGER PRIMARY KEY, course INT REFERENCES courses ON DELETE CASCADE, title TEXT, url TEXT);
    CREATE TABLE IF NOT EXISTS plans(id INTEGER PRIMARY KEY, name TEXT, price TEXT, days INT, pix TEXT, active INT DEFAULT 1);
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, ref TEXT UNIQUE, name TEXT, email TEXT, plan TEXT, price TEXT, days INT, status TEXT DEFAULT 'pendente', created REAL, decided REAL);
    """)
    for col in ("users ADD blocked INT DEFAULT 0", "codes ADD used REAL"):
        try: c.execute("ALTER TABLE " + col)
        except sqlite3.OperationalError: pass
    c.commit()
    c.close()
    if not one("SELECT 1 FROM users WHERE admin=1"):
        pw = os.getenv("ADMIN_PASSWORD", "")
        if len(pw) < 10:
            raise SystemExit("Defina ADMIN_PASSWORD (mínimo 10 caracteres) na primeira execução.")
        q("INSERT INTO users(name,login,pw,admin) VALUES('Administrador',?,?,1)", os.getenv("ADMIN_USER", "admin").lower(), hash_pw(pw))
    if not one("SELECT 1 FROM courses"):
        seed(q)

CSS = """
:root{--bg:#08060d;--card:#130e1f;--line:#2c2142;--p:#8b3dff;--l:#c4a1ff;--t:#eee9f7;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--t);font:16px/1.6 system-ui,sans-serif}
a{color:var(--l)}nav{display:flex;flex-wrap:wrap;gap:18px;align-items:center;padding:14px max(16px,calc(50% - 480px));border-bottom:1px solid var(--line)}
nav a{text-decoration:none}.logo{font:800 20px ui-monospace,monospace;color:var(--t);margin-right:auto}.logo b{color:var(--p)}
main{max-width:992px;margin:auto;padding:24px 16px;animation:in .35s ease}@keyframes in{from{opacity:0;transform:translateY(6px)}}
h1{line-height:1.2}.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(260px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px;margin-bottom:14px;transition:border-color .2s,transform .2s}
.grid .card{margin:0}.grid .card:hover{border-color:var(--p);transform:translateY(-3px)}
input,textarea,select{width:100%;margin:4px 0 12px;padding:10px;background:var(--bg);color:var(--t);border:1px solid var(--line);border-radius:6px;font:inherit}
input[type=radio]{width:auto;margin-right:8px}button{background:var(--p);color:#fff;border:0;border-radius:6px;padding:9px 16px;font:600 15px system-ui;cursor:pointer}
button:hover{filter:brightness(1.15)}:focus-visible{outline:2px solid var(--l)}
progress{width:100%;height:8px;accent-color:var(--p)}pre{white-space:pre-wrap;background:#000;border-left:3px solid var(--p);padding:14px}
.text{white-space:pre-wrap}.msg{border-color:var(--p)}.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid var(--line);text-align:left}
.login{max-width:400px;margin:5vh auto}@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
"""

def form(action, csrf, inner, button):
    return f'<form method="post" action="{action}"><input type="hidden" name="csrf" value="{csrf}">{inner}<button>{button}</button></form>'

def field(name, label, value="", kind="text", req="required"):
    if kind == "area":
        return f'<label>{label}<textarea name="{name}" rows="4" {req}>{e(value)}</textarea></label>'
    return f'<label>{label}<input name="{name}" type="{kind}" value="{e(value)}" {req}></label>'

def table(head, rows):
    h = "".join(f"<th>{x}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for r in rows)
    return f'<div class="card scroll"><table><tr>{h}</tr>{b}</table></div>'

def progress(uid, course=None):
    w, a = ("WHERE l.course=?", [course]) if course else ("", [])
    r = one(f"SELECT COUNT(*) t, COUNT(d.lesson) n FROM lessons l LEFT JOIN done d ON d.lesson=l.id AND d.user=? {w}", uid, *a)
    pct = round(100 * r["n"] / r["t"]) if r["t"] else 0
    return f'<progress max="100" value="{pct}"></progress><small>{r["n"]} de {r["t"]} aulas ({pct}%)</small>'

def questions(text):
    out = []
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|") if x.strip()]
        if len(p) >= 3:
            out.append((p[0], p[1], sorted(p[1:])))
    return out

class Stop(Exception):
    def __init__(self, status, text): self.status, self.text = status, text

class H(BaseHTTPRequestHandler):
    user = None

    def send(self, status, body=b"", headers=()):
        self.send_response(status)
        for k, v in [("Content-Type", "text/html; charset=utf-8"), ("Cache-Control", "no-store"),
                     ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Length", str(len(body))), *headers]:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def page(self, title, content, status=200):
        nav = ""
        if self.user:
            adm = '<a href="/admin">Administração</a>' if self.user["admin"] else ""
            nav = f'<a href="/">Início</a><a href="/done">Concluídas</a><a href="/materials">Materiais</a>{adm}' + form("/logout", self.user["csrf"], "", "Sair")
        self.send(status, f'<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)} | SLYZ Academy</title><style>{CSS}</style><nav><a class="logo" href="/"><b>SLYZ</b> Academy</a>{nav}</nav><main>{content}</main></html>'.encode())

    def go(self, to, cookie=None):
        self.send(303, headers=[("Location", to)] + ([("Set-Cookie", cookie)] if cookie else []))

    def session(self):
        c = SimpleCookie(self.headers.get("Cookie", "")).get("sid")
        if not c: return None
        return one("""SELECT u.id,u.name,u.admin,s.csrf,u.last,s.token FROM sessions s JOIN users u ON u.id=s.user
            WHERE s.token=? AND s.exp>? AND u.blocked=0 AND (u.admin=1 OR EXISTS(SELECT 1 FROM codes k
            WHERE k.user=u.id AND k.used IS NOT NULL AND k.revoked=0 AND k.exp>?))""",
            sha(c.value), time.time(), time.time())

    def cookie(self, val, age):
        return f"sid={val}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}" + ("; Secure" if SECURE else "")

    def do_GET(self): self.route("GET")
    def do_POST(self): self.route("POST")

    def route(self, method):
        try:
            self.user = self.session()
            path = urlparse(self.path).path
            f = {}
            if method == "POST":
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= 100_000: raise Stop(413, "Envio grande demais.")
                f = {k: v[0].strip() for k, v in parse_qs(self.rfile.read(n).decode()).items()}
            if path in ("/login", "/activate"): return self.login(method, f)
            if path == "/plans" or (path == "/" and not self.user): return self.plans(method, f)
            if not self.user: return self.go("/login")
            if method == "POST" and not hmac.compare_digest(f.get("csrf", "").encode(), self.user["csrf"].encode()):
                raise Stop(403, "Sessão expirada. Recarregue a página.")
            if path.startswith("/admin"):
                if not self.user["admin"]: raise Stop(403, "Acesso restrito ao administrador.")
                return self.admin_post(path, f) if method == "POST" else self.admin_get(path)
            self.student(method, path, f)
        except Stop as s:
            self.page("Aviso", f'<div class="card msg">{e(s.text)}</div>', s.status)
        except (KeyError, ValueError, sqlite3.IntegrityError):
            self.page("Erro", '<div class="card msg">Dados inválidos ou já cadastrados. Volte e confira.</div>', 400)

    def login(self, method, f):
        msg = ""
        if method == "POST":
            ip = self.client_address[0]
            if os.getenv("TRUST_PROXY") == "1":
                ip = self.headers.get("X-Forwarded-For", ip).split(",")[-1].strip()
            ip += "|" + f.get("login", "").lower()
            recent = [t for t in FAILS.get(ip, []) if t > time.time() - 900]
            if len(recent) >= 8: raise Stop(429, "Muitas tentativas. Aguarde 15 minutos.")
            uid = code = None
            if f.get("code"):
                if len(f.get("password", "")) < 8: raise Stop(400, "Crie uma senha com 8 caracteres ou mais.")
                k = one("SELECT k.* FROM codes k JOIN users u ON u.id=k.user WHERE hash=? AND used IS NULL AND revoked=0 AND exp>? AND blocked=0 AND admin=0", sha(f["code"].upper()), time.time())
                if k:
                    # o UPDATE condicional garante uso único mesmo com envios simultâneos
                    c = sqlite3.connect(DB, timeout=10)
                    with c:
                        won = c.execute("UPDATE codes SET used=? WHERE id=? AND used IS NULL", (time.time(), k["id"])).rowcount
                        if won:
                            c.execute("UPDATE users SET pw=? WHERE id=?", (hash_pw(f["password"]), k["user"]))
                            c.execute("DELETE FROM sessions WHERE user=?", (k["user"],))
                    c.close()
                    if won: uid, code = k["user"], k["id"]
            else:
                u = one("SELECT * FROM users WHERE login=?", f.get("login", "").lower())
                stored = u["pw"] if u else "00" * 16 + "$0"
                if hmac.compare_digest(hash_pw(f.get("password", ""), stored.split("$")[0]), stored) and u and not u["blocked"]:
                    if u["admin"] or one("SELECT 1 FROM codes WHERE user=? AND used IS NOT NULL AND revoked=0 AND exp>?", u["id"], time.time()): uid = u["id"]
            if uid:
                FAILS.pop(ip, None)
                token = secrets.token_urlsafe(32)
                q("DELETE FROM sessions WHERE exp<?", time.time())
                q("INSERT INTO sessions VALUES(?,?,?,?,?)", sha(token), uid, secrets.token_urlsafe(24), time.time() + 28800, code)
                return self.go("/", self.cookie(token, 28800))
            FAILS[ip] = recent + [time.time()]
            msg = '<p class="card msg">Credenciais inválidas ou acesso inativo.</p>'
        self.user = None
        self.page("Entrar", f'<div class="login"><h1>Aprenda a defender</h1>{msg}<div class="card">'
            f'<form method="post">{field("login","Usuário")}{field("password","Senha",kind="password")}<button>Entrar</button></form></div>'
            f'<div class="card"><h2>Primeiro acesso ou renovação</h2><p>Cada código vale uma única vez. Depois, entre com seu e-mail e a senha criada aqui.</p><form method="post" action="/activate">{field("code","Código de acesso")}{field("password","Crie sua senha",kind="password")}<button>Ativar código</button></form></div><p><a href="/plans">Ver planos</a></p></div>', 401 if msg else 200)

    def plans(self, method, f):
        if method == "POST":
            key = "pedido|" + self.client_address[0]
            recent = [t for t in FAILS.get(key, []) if t > time.time() - 3600]
            if len(recent) >= 20: raise Stop(429, "Muitos pedidos. Tente mais tarde.")
            plan = one("SELECT * FROM plans WHERE id=? AND active=1", f["plan"])
            email = f["email"].lower()
            if not plan or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 120 or len(f["name"]) > 80:
                raise Stop(400, "Confira o plano, o nome e o e-mail.")
            FAILS[key] = recent + [time.time()]
            ref = "PED-" + secrets.token_hex(4).upper()
            q("INSERT INTO orders(ref,name,email,plan,price,days,created) VALUES(?,?,?,?,?,?,?)", ref, f["name"], email, plan["name"], plan["price"], plan["days"], time.time())
            return self.page("Pagamento", f'<h1>Pague com Pix</h1><div class="card"><p>Pedido <b>{ref}</b>: {e(plan["name"])}, {e(plan["price"])}</p><pre>{e(payment_instructions(ref, plan))}</pre><p>Informe o número do pedido no pagamento ou no comprovante. Após a conferência, você receberá seu código de acesso.</p></div>')
        cards = "".join(f'''<div class="card"><h2>{e(p["name"])}</h2><p>{e(p["price"])} por {p["days"]} dias</p><form method="post" action="/plans"><input type="hidden" name="plan" value="{p["id"]}">{field("name","Nome")}{field("email","E-mail",kind="email")}<button>Pagar com Pix</button></form></div>''' for p in q("SELECT * FROM plans WHERE active=1"))
        nav = '<p><a href="/login">Já tenho conta ou código</a></p>'
        self.user = None
        self.page("Planos", f'<h1>Cursos de cibersegurança ética</h1>{nav}<div class="grid">{cards or "<p>Nenhum plano disponível no momento.</p>"}</div>')

    def new_code(self, user, days):
        code = "SLYZ-" + secrets.token_hex(8).upper()
        q("INSERT INTO codes(hash,hint,user,exp) VALUES(?,?,?,?)", sha(code), code[-4:], user, time.time() + 86400 * min(max(int(days), 1), 3650))
        return f'<div class="card msg">Código (aparece só agora): <pre>{code}</pre></div>'

    def student(self, method, path, f):
        u = self.user
        if path == "/logout" and method == "POST":
            q("DELETE FROM sessions WHERE token=?", u["token"])
            return self.go("/login", self.cookie("", 0))
        if path == "/":
            last = one("SELECT id,title FROM lessons WHERE id=?", u["last"])
            cont = f'<p><a href="/lesson/{last["id"]}">Continuar: {e(last["title"])}</a></p>' if last else ""
            cards = "".join(f'<div class="card"><h3><a href="/course/{c["id"]}">{e(c["title"])}</a></h3><p>{e(c["about"])}</p>{progress(u["id"],c["id"])}</div>' for c in q("SELECT * FROM courses ORDER BY id"))
            return self.page("Início", f'<h1>Boas-vindas, {e(u["name"])}</h1>{progress(u["id"])}{cont}<h2>Cursos</h2><div class="grid">{cards}</div>')
        if path == "/done":
            rows = q("SELECT l.id,l.title,c.title c FROM done d JOIN lessons l ON l.id=d.lesson JOIN courses c ON c.id=l.course WHERE d.user=?", u["id"])
            return self.page("Concluídas", "<h1>Aulas concluídas</h1>" + table(["Aula", "Curso"], [[f'<a href="/lesson/{r["id"]}">{e(r["title"])}</a>', e(r["c"])] for r in rows]))
        if path == "/materials":
            rows = q("SELECT m.*,c.title c FROM materials m JOIN courses c ON c.id=m.course ORDER BY c.id")
            return self.page("Materiais", "<h1>Materiais complementares</h1>" + table(["Material", "Curso"], [[f'<a href="{e(r["url"])}" rel="noopener noreferrer" target="_blank">{e(r["title"])}</a>', e(r["c"])] for r in rows]))
        m = re.fullmatch(r"/(course|lesson)/(\d+)", path)
        if not m: raise Stop(404, "Página não encontrada.")
        kind, i = m[1], int(m[2])
        item = one(f"SELECT * FROM {kind}s WHERE id=?", i)
        if not item: raise Stop(404, "Conteúdo não encontrado.")
        if kind == "course":
            out, mod = "", None
            for l in q("SELECT l.*,d.lesson ok FROM lessons l LEFT JOIN done d ON d.lesson=l.id AND d.user=? WHERE course=? ORDER BY module,l.id", u["id"], i):
                if l["module"] != mod:
                    mod = l["module"]; out += f"<h2>{e(mod)}</h2>"
                out += f'<div class="card"><a href="/lesson/{l["id"]}">{e(l["title"])}</a>{" ✓ concluída" if l["ok"] else ""}</div>'
            return self.page(item["title"], f'<h1>{e(item["title"])}</h1>{progress(u["id"],i)}{out or "<p>Ainda não há aulas.</p>"}')
        qs, msg = questions(item["quiz"]), ""
        if method == "POST":
            hits = sum(f.get(f"q{n}") == right for n, (_, right, _) in enumerate(qs))
            if hits == len(qs):
                q("INSERT OR IGNORE INTO done VALUES(?,?)", u["id"], i)
            msg = f'<p class="card msg">{hits} de {len(qs)} corretas. {"Aula concluída." if hits == len(qs) else "Revise o texto e tente de novo."}</p>'
        q("UPDATE users SET last=? WHERE id=?", i, u["id"])
        ok = one("SELECT 1 FROM done WHERE user=? AND lesson=?", u["id"], i)
        quiz = "".join(f"<fieldset class='card'><legend>{e(p)}</legend>" + "".join(f'<label><input type="radio" name="q{n}" value="{e(o)}" required>{e(o)}</label><br>' for o in opts) + "</fieldset>" for n, (p, _, opts) in enumerate(qs))
        action = form(path, u["csrf"], quiz, "Responder questionário" if qs else "Marcar como concluída")
        self.page(item["title"], f'<a href="/course/{item["course"]}">Voltar ao curso</a><h1>{e(item["title"])}</h1>{"<p>✓ Concluída</p>" if ok else ""}<p class="text">{e(item["body"])}</p><h2>Exemplo prático</h2><pre>{e(item["example"])}</pre>{msg}{action}')

    def admin_get(self, path, notice=""):
        t = self.user["csrf"]
        m = re.fullmatch(r"/admin/(course|lesson)/(\d+)", path)
        if m:
            x = one(f"SELECT * FROM {m[1]}s WHERE id=?", int(m[2]))
            if not x: raise Stop(404, "Não encontrado.")
            if m[1] == "course":
                body = form("/admin/course", t, f'<input type="hidden" name="id" value="{x["id"]}">' + field("title", "Título", x["title"]) + field("about", "Descrição", x["about"]), "Salvar curso")
            else:
                body = self.lesson_form(x["course"], x)
            return self.page("Editar", f'<a href="/admin">Voltar</a><h1>Editar</h1>{body}')
        courses = q("SELECT * FROM courses ORDER BY id")
        students = q("SELECT * FROM users WHERE admin=0 ORDER BY name")
        opts = lambda rows, key: "".join(f'<option value="{r["id"]}">{e(r[key])}</option>' for r in rows)
        box = lambda title, body: f'<div class="card"><h2>{title}</h2>{body}</div>'
        codes = q("SELECT k.*,u.name FROM codes k JOIN users u ON u.id=k.user ORDER BY k.id DESC")
        lessons = q("SELECT l.id,l.title,c.title c FROM lessons l JOIN courses c ON c.id=l.course ORDER BY c.id,module,l.id")
        def delete(kind, i): return form("/admin/delete", t, f'<input type="hidden" name="kind" value="{kind}"><input type="hidden" name="id" value="{i}"><label><input type="checkbox" required style="width:auto"> confirmar</label> ', "Remover")
        out = notice + "<h1>Administração</h1>"
        hid = lambda **d: "".join(f'<input type="hidden" name="{k}" value="{v}">' for k, v in d.items())
        orders = q("SELECT o.*,(SELECT 1 FROM users u WHERE u.login=o.email) has FROM orders o ORDER BY status!='pendente',id DESC")
        out += "<h2>Pagamentos</h2><p>Aprove somente depois de ver o Pix na sua conta. Envie o código apenas ao e-mail do pedido.</p>"
        out += table(["Pedido", "Aluno", "Plano", "Data", "Situação"], [[o["ref"], e(o["name"]) + "<br>" + e(o["email"]) + ("<br><b>Conta já existe</b>" if o["has"] else ""), e(o["plan"]) + " " + e(o["price"]), time.strftime("%d/%m/%Y", time.gmtime(o["created"])),
            form("/admin/approve", t, hid(id=o["id"]), "Aprovar") + form("/admin/reject", t, hid(id=o["id"]), "Recusar") if o["status"] == "pendente" else o["status"]] for o in orders])
        out += box("Novo plano", form("/admin/plan", t, field("name", "Nome") + field("price", "Preço (ex.: R$ 0,00)") + field("days", "Dias de acesso", "30", "number") + field("pix", "Instruções Pix (chave, copia e cola ou link da SLYZ Pay)", kind="area"), "Criar plano"))
        out += table(["Plano", ""], [[e(p["name"]) + " " + e(p["price"]), form("/admin/unplan", t, hid(id=p["id"]), "Desativar")] for p in q("SELECT * FROM plans WHERE active=1")])
        out += "<h2>Alunos e progresso</h2>"
        out += table(["Nome", "Usuário", "Progresso", "Conta"], [[e(s["name"]), e(s["login"]), progress(s["id"]), form("/admin/block", t, hid(id=s["id"]), "Desbloquear" if s["blocked"] else "Bloquear")] for s in students])
        out += box("Cadastrar aluno", form("/admin/student", t, field("name", "Nome") + field("login", "Usuário") + field("password", "Senha (mín. 8)", kind="password"), "Cadastrar"))
        out += box("Gerar código", form("/admin/code", t, f'<label>Aluno<select name="user" required>{opts(students,"name")}</select></label>' + field("days", "Validade em dias", "30", "number"), "Gerar código"))
        out += table(["Aluno", "Código", "Situação", ""], [[e(k["name"]), "…" + k["hint"], ("revogado" if k["revoked"] else "expirado" if k["exp"] < time.time() else "usado, ativo" if k["used"] else "aguardando uso") + " (até " + time.strftime("%d/%m/%Y", time.gmtime(k["exp"])) + ")", "" if k["revoked"] else form("/admin/revoke", t, f'<input type="hidden" name="id" value="{k["id"]}">', "Revogar")] for k in codes])
        out += "<h2>Cursos</h2>" + table(["Curso", ""], [[f'<a href="/admin/course/{c["id"]}">Editar {e(c["title"])}</a>', delete("courses", c["id"])] for c in courses])
        out += box("Novo curso", form("/admin/course", t, field("title", "Título") + field("about", "Descrição"), "Criar curso"))
        out += "<h2>Aulas</h2>" + table(["Aula", "Curso", ""], [[f'<a href="/admin/lesson/{l["id"]}">Editar {e(l["title"])}</a>', e(l["c"]), delete("lessons", l["id"])] for l in lessons])
        out += box("Nova aula", self.lesson_form(None, None, opts(courses, "title")))
        out += box("Novo material", form("/admin/material", t, f'<label>Curso<select name="course">{opts(courses,"title")}</select></label>' + field("title", "Título") + field("url", "Endereço https://", kind="url"), "Adicionar material"))
        out += table(["Material", ""], [[e(r["title"]), delete("materials", r["id"])] for r in q("SELECT * FROM materials")])
        self.page("Administração", out)

    def lesson_form(self, course, x, options=""):
        v = lambda k: x[k] if x else ""
        pick = f'<input type="hidden" name="course" value="{course}"><input type="hidden" name="id" value="{x["id"]}">' if x else f'<label>Curso<select name="course">{options}</select></label>'
        return form("/admin/lesson", self.user["csrf"], pick + field("module", "Módulo", v("module")) + field("title", "Título", v("title")) + field("body", "Texto", v("body"), "area") + field("example", "Exemplo prático seguro", v("example"), "area") + field("quiz", "Questionário: uma por linha, pergunta | certa | errada | errada", v("quiz"), "area", ""), "Salvar aula")

    def admin_post(self, path, f):
        act, notice = path.removeprefix("/admin/"), ""
        if act == "student":
            if len(f["password"]) < 8: raise Stop(400, "A senha precisa de 8 caracteres ou mais.")
            q("INSERT INTO users(name,login,pw) VALUES(?,?,?)", f["name"], f["login"].lower(), hash_pw(f["password"]))
        elif act == "code":
            if not one("SELECT 1 FROM users WHERE id=? AND admin=0", f["user"]): raise Stop(400, "Aluno inválido.")
            notice = self.new_code(f["user"], f["days"])
        elif act == "approve":
            o = one("SELECT * FROM orders WHERE id=? AND status='pendente'", f["id"])
            if not o: raise Stop(400, "Pedido já analisado.")
            u = one("SELECT * FROM users WHERE login=?", o["email"])
            if u and u["admin"]: raise Stop(400, "E-mail pertence a um administrador.")
            c = sqlite3.connect(DB, timeout=10)
            with c:
                won = c.execute("UPDATE orders SET status='aprovado',decided=? WHERE id=? AND status='pendente'", (time.time(), o["id"])).rowcount
            c.close()
            if not won: raise Stop(400, "Pedido já analisado.")
            uid = u["id"] if u else q("INSERT INTO users(name,login,pw) VALUES(?,?,?)", o["name"], o["email"], "00" * 16 + "$0")
            notice = f'<p>{e(o["ref"])} aprovado. Envie para {e(o["email"])}:</p>' + self.new_code(uid, o["days"])
        elif act == "reject":
            q("UPDATE orders SET status='recusado',decided=? WHERE id=? AND status='pendente'", time.time(), f["id"])
        elif act == "block":
            q("UPDATE users SET blocked=1-blocked WHERE id=? AND admin=0", f["id"])
            q("DELETE FROM sessions WHERE user=?", f["id"])
        elif act == "plan":
            q("INSERT INTO plans(name,price,days,pix) VALUES(?,?,?,?)", f["name"], f["price"], max(int(f["days"]), 1), f["pix"])
        elif act == "unplan":
            q("UPDATE plans SET active=0 WHERE id=?", f["id"])
        elif act == "revoke":
            q("UPDATE codes SET revoked=1 WHERE id=?", f["id"])
        elif act == "course":
            if f.get("id"): q("UPDATE courses SET title=?,about=? WHERE id=?", f["title"], f["about"], f["id"])
            else: q("INSERT INTO courses(title,about) VALUES(?,?)", f["title"], f["about"])
        elif act == "lesson":
            vals = [f["course"], f["module"], f["title"], f["body"], f["example"], f.get("quiz", "")]
            if any(line.strip() and not questions(line) for line in vals[5].splitlines()):
                raise Stop(400, "Cada pergunta precisa de: pergunta | certa | errada.")
            if f.get("id"): q("UPDATE lessons SET course=?,module=?,title=?,body=?,example=?,quiz=? WHERE id=?", *vals, f["id"])
            else: q("INSERT INTO lessons(course,module,title,body,example,quiz) VALUES(?,?,?,?,?,?)", *vals)
        elif act == "material":
            if not f["url"].startswith("https://"): raise Stop(400, "Use um endereço https://")
            q("INSERT INTO materials(course,title,url) VALUES(?,?,?)", f["course"], f["title"], f["url"])
        elif act == "delete" and f["kind"] in ("courses", "lessons", "materials"):
            q(f"DELETE FROM {f['kind']} WHERE id=?", f["id"])
        else:
            raise Stop(404, "Ação desconhecida.")
        if notice: return self.admin_get("/admin", notice)
        self.go("/admin")

if __name__ == "__main__":
    init()
    addr = (os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8000")))
    print(f"SLYZ Academy em http://{addr[0]}:{addr[1]}")
    ThreadingHTTPServer(addr, H).serve_forever()
