"""Teste de ponta a ponta: python test.py"""
import os, re, tempfile, threading, urllib.request as u, http.cookiejar as cj
from urllib.parse import urlencode
os.environ.update(DB_PATH=tempfile.mktemp(), ADMIN_PASSWORD="senha-de-teste-123", ADMIN_USER="admin")
import app
app.H.log_message = lambda *a: None
app.init()
s = app.ThreadingHTTPServer(("127.0.0.1", 0), app.H)
threading.Thread(target=s.serve_forever, daemon=True).start()

def client():
    o = u.build_opener(u.HTTPCookieProcessor(cj.CookieJar()))
    def req(path, **data):
        try:
            r = o.open(f"http://127.0.0.1:{s.server_port}{path}", urlencode(data).encode() if data else None)
        except u.HTTPError as x:
            r = x
        return r.status, r.read().decode()
    return req

def csrf(html): return re.search(r'name="csrf" value="([^"]+)"', html)[1]

a, st, anon = client(), client(), client()
assert "Código de acesso" in anon("/course/1")[1]
assert anon("/login", login="admin", password="errada")[0] == 401
t = csrf(a("/login", login="admin", password="senha-de-teste-123")[1])
post = lambda path, **d: a(path, csrf=t, **d)
assert a("/admin/student", csrf="x", name="x")[0] == 403
assert "ana" in post("/admin/student", name="Ana <b>", login="ana", password="12345678")[1]
assert post("/admin/student", name="A", login="ana", password="12345678")[0] == 400
code = re.search(r"SLYZ-[0-9A-F]{16}", post("/admin/code", user=2, days=1)[1])[0]
page = st("/activate", code=code, password="12345678")[1]
assert "inativo" in client()("/activate", code=code, password="outra-senha")[1]
assert "Boas-vindas, Ana &lt;b&gt;" in page
sc = csrf(page)
assert st("/admin")[0] == 403
assert "0 de 1" in st("/lesson/1", csrf=sc, q0="errado")[1] or "0 de 1" in st("/course/1")[1]
assert "Aula concluída" in st("/lesson/1", csrf=sc, q0="Que o dado não foi alterado indevidamente")[1]
assert "1 de 9 aulas" in st("/")[1]
assert "A tríade CIA" in st("/done")[1]
post("/admin/course", title="Novo", about="x")
post("/admin/course", id=10, title="Editado", about="x")
post("/admin/lesson", course=10, module="M", title="Extra", body="b", example="e", quiz="")
assert "Extra" in st("/course/10")[1]
post("/admin/lesson", id=10, course=10, module="M", title="Extra 2", body="b", example="e")
assert "Extra 2" in st("/lesson/10")[1]
post("/admin/material", course=1, title="Guia", url="https://cartilha.cert.br/")
assert "Guia" in st("/materials")[1]
post("/admin/delete", kind="lessons", id=10)
assert st("/lesson/10")[0] == 404
post("/admin/revoke", id=1)
assert "Código de acesso" in st("/course/1")[1]
assert "inativo" in st("/login", login="ana", password="12345678")[1]
post("/admin/plan", name="Mensal", price="R$ 1,00", days=30, pix="chave-teste")
assert "chave-teste" in anon("/plans", plan=1, name="Bia", email="bia@x.com")[1]
assert anon("/admin")[1].count("Pedido") == 0
r = post("/admin/approve", id=1)[1]
new = re.search(r"SLYZ-[0-9A-F]{16}", r)[0]
assert post("/admin/approve", id=1)[0] == 400
bia = client()
assert "Boas-vindas, Bia" in bia("/activate", code=new, password="segredo-bia")[1]
assert "Boas-vindas" in client()("/login", login="bia@x.com", password="segredo-bia")[1]
post("/admin/block", id=3)
assert "Código de acesso" in bia("/course/1")[1]
for _ in range(9): last = anon("/activate", code="nada", password="12345678")[0]
assert last == 429
s.shutdown()
print("Todos os testes passaram.")
