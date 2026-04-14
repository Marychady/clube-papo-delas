#!/usr/bin/env python3
"""
Clube Papo Delas - Backend Server
Uses only Python standard library (no Flask needed)
SQLite database for member registration, points approval, events
"""

import http.server
import json
import sqlite3
import os
import urllib.parse
from datetime import datetime

_dir = os.path.dirname(os.path.abspath(__file__))
# Use local dir if writable, otherwise use temp dir
try:
    _test = os.path.join(_dir, ".dbtest")
    open(_test, "w").close()
    os.remove(_test)
    DB_PATH = os.path.join(_dir, "clube_papo_delas.db")
except OSError:
    DB_PATH = os.path.join("/tmp", "clube_papo_delas.db")
PORT = int(os.environ.get("PORT", 8080))

LEVEL_THRESHOLDS = [
    {"name": "SÓCIA",       "min": 0},
    {"name": "ATIVA",       "min": 1000},
    {"name": "ENGAJADA",    "min": 3000},
    {"name": "EMBAIXADORA", "min": 7000},
]

def calc_nivel(pontos):
    nivel = "SÓCIA"
    for l in LEVEL_THRESHOLDS:
        if pontos >= l["min"]:
            nivel = l["name"]
    return nivel

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS membros (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        telefone TEXT NOT NULL,
        instagram TEXT DEFAULT '',
        profissao TEXT DEFAULT '',
        como_conheceu TEXT DEFAULT '',
        data_cadastro TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        pontos INTEGER DEFAULT 0,
        nivel TEXT DEFAULT 'SÓCIA',
        ativo INTEGER DEFAULT 1
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS inscricoes_eventos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        membro_id INTEGER,
        evento_titulo TEXT NOT NULL,
        evento_data TEXT NOT NULL,
        nome TEXT NOT NULL,
        email TEXT NOT NULL,
        telefone TEXT NOT NULL,
        data_inscricao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (membro_id) REFERENCES membros(id)
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS historico_pontos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        membro_id INTEGER NOT NULL,
        descricao TEXT NOT NULL,
        pontos INTEGER NOT NULL,
        data_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (membro_id) REFERENCES membros(id)
    )''')
    # Nova tabela: solicitações de pontos (pendente → aprovado/rejeitado)
    c.execute('''CREATE TABLE IF NOT EXISTS solicitacoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        membro_id INTEGER NOT NULL,
        membro_nome TEXT NOT NULL,
        membro_email TEXT NOT NULL,
        atividade TEXT NOT NULL,
        pontos INTEGER NOT NULL,
        prova TEXT DEFAULT '',
        status TEXT DEFAULT 'pendente',
        admin_nota TEXT DEFAULT '',
        data_solicitacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        data_resposta TIMESTAMP,
        FOREIGN KEY (membro_id) REFERENCES membros(id)
    )''')
    conn.commit()
    conn.close()

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

class APIHandler(http.server.SimpleHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == '/api/membros':
            self.handle_get_membros()
        elif path == '/api/inscricoes':
            self.handle_get_inscricoes()
        elif path == '/api/stats':
            self.handle_get_stats()
        elif path == '/api/perfil':
            email = qs.get('email', [None])[0]
            if email: self.handle_get_perfil(email)
            else: self.send_json(400, {"error": "Email obrigatório"})
        elif path == '/api/meus-eventos':
            email = qs.get('email', [None])[0]
            if email: self.handle_get_meus_eventos(email)
            else: self.send_json(400, {"error": "Email obrigatório"})
        elif path == '/api/meu-historico':
            email = qs.get('email', [None])[0]
            if email: self.handle_get_meu_historico(email)
            else: self.send_json(400, {"error": "Email obrigatório"})
        elif path == '/api/minhas-solicitacoes':
            email = qs.get('email', [None])[0]
            if email: self.handle_get_minhas_solicitacoes(email)
            else: self.send_json(400, {"error": "Email obrigatório"})
        elif path == '/api/solicitacoes':
            status = qs.get('status', ['pendente'])[0]
            self.handle_get_solicitacoes(status)
        elif path == '/admin':
            self.serve_admin_page()
        else:
            if path == '/':
                self.path = '/index.html'
            super().do_GET()

    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        data = json.loads(body.decode('utf-8'))

        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == '/api/cadastro':
            self.handle_cadastro(data)
        elif path == '/api/inscricao-evento':
            self.handle_inscricao_evento(data)
        elif path == '/api/login':
            self.handle_login(data)
        elif path == '/api/solicitar-pontos':
            self.handle_solicitar_pontos(data)
        elif path == '/api/aprovar-pontos':
            self.handle_aprovar_pontos(data)
        elif path == '/api/rejeitar-pontos':
            self.handle_rejeitar_pontos(data)
        elif path == '/api/pontuar':
            self.handle_pontuar(data)
        else:
            self.send_json(404, {"error": "Not found"})

    def do_DELETE(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path.startswith('/api/membros/'):
            try:
                membro_id = int(path.split('/')[-1])
                self.handle_delete_membro(membro_id)
            except ValueError:
                self.send_json(400, {"error": "ID inválido"})
        else:
            self.send_json(404, {"error": "Not found"})

    def send_json(self, code, data):
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False, default=str).encode('utf-8'))

    # ══════════════════════════════
    #  AUTH
    # ══════════════════════════════
    def handle_login(self, data):
        email = data.get('email', '').strip().lower()
        if not email:
            self.send_json(400, {"error": "Informe seu e-mail"})
            return
        conn = get_db()
        membro = conn.execute('SELECT * FROM membros WHERE email = ? AND ativo = 1', (email,)).fetchone()
        conn.close()
        if membro:
            self.send_json(200, {"success": True, "membro": dict(membro)})
        else:
            self.send_json(404, {"error": "E-mail não encontrado. Cadastre-se primeiro!"})

    # ══════════════════════════════
    #  PERFIL
    # ══════════════════════════════
    def handle_get_perfil(self, email):
        conn = get_db()
        membro = conn.execute('SELECT * FROM membros WHERE email = ? AND ativo = 1',
                              (email.strip().lower(),)).fetchone()
        conn.close()
        if membro: self.send_json(200, dict(membro))
        else: self.send_json(404, {"error": "Membro não encontrado"})

    def handle_get_meus_eventos(self, email):
        conn = get_db()
        rows = conn.execute('SELECT * FROM inscricoes_eventos WHERE email = ? ORDER BY evento_data ASC',
                            (email.strip().lower(),)).fetchall()
        conn.close()
        self.send_json(200, [dict(r) for r in rows])

    def handle_get_meu_historico(self, email):
        conn = get_db()
        membro = conn.execute('SELECT id FROM membros WHERE email = ?', (email.strip().lower(),)).fetchone()
        if not membro:
            conn.close()
            self.send_json(404, {"error": "Membro não encontrado"})
            return
        rows = conn.execute('SELECT * FROM historico_pontos WHERE membro_id = ? ORDER BY data_registro DESC LIMIT 50',
                            (membro['id'],)).fetchall()
        conn.close()
        self.send_json(200, [dict(r) for r in rows])

    # ══════════════════════════════
    #  SOLICITAÇÕES DE PONTOS (NOVO)
    # ══════════════════════════════
    def handle_solicitar_pontos(self, data):
        """Membro solicita pontos com prova — fica pendente até admin aprovar."""
        email = data.get('email', '').strip().lower()
        atividade = data.get('atividade', '').strip()
        pontos = int(data.get('pontos', 0))
        prova = data.get('prova', '').strip()

        if not email or not atividade or not pontos:
            self.send_json(400, {"error": "Campos obrigatórios: email, atividade, pontos"})
            return

        conn = get_db()
        membro = conn.execute('SELECT id, nome FROM membros WHERE email = ? AND ativo = 1', (email,)).fetchone()
        if not membro:
            conn.close()
            self.send_json(404, {"error": "Membro não encontrado"})
            return

        conn.execute(
            '''INSERT INTO solicitacoes (membro_id, membro_nome, membro_email, atividade, pontos, prova)
               VALUES (?, ?, ?, ?, ?, ?)''',
            (membro['id'], membro['nome'], email, atividade, pontos, prova)
        )
        conn.commit()
        conn.close()
        self.send_json(201, {"success": True, "message": "Solicitação enviada! Aguarde a análise do time Papo Delas."})

    def handle_get_minhas_solicitacoes(self, email):
        """Membro vê suas solicitações e status."""
        conn = get_db()
        rows = conn.execute(
            'SELECT * FROM solicitacoes WHERE membro_email = ? ORDER BY data_solicitacao DESC LIMIT 50',
            (email.strip().lower(),)
        ).fetchall()
        conn.close()
        self.send_json(200, [dict(r) for r in rows])

    def handle_get_solicitacoes(self, status):
        """Admin vê solicitações filtradas por status."""
        conn = get_db()
        if status == 'todas':
            rows = conn.execute('SELECT * FROM solicitacoes ORDER BY data_solicitacao DESC').fetchall()
        else:
            rows = conn.execute('SELECT * FROM solicitacoes WHERE status = ? ORDER BY data_solicitacao DESC',
                                (status,)).fetchall()
        conn.close()
        self.send_json(200, [dict(r) for r in rows])

    def handle_aprovar_pontos(self, data):
        """Admin aprova solicitação → credita pontos no perfil da membro."""
        sol_id = data.get('id')
        admin_nota = data.get('admin_nota', '').strip()

        conn = get_db()
        sol = conn.execute('SELECT * FROM solicitacoes WHERE id = ? AND status = "pendente"', (sol_id,)).fetchone()
        if not sol:
            conn.close()
            self.send_json(404, {"error": "Solicitação não encontrada ou já processada"})
            return

        # Credita pontos
        membro = conn.execute('SELECT id, pontos FROM membros WHERE id = ?', (sol['membro_id'],)).fetchone()
        novos_pontos = membro['pontos'] + sol['pontos']
        novo_nivel = calc_nivel(novos_pontos)

        conn.execute('UPDATE membros SET pontos = ?, nivel = ? WHERE id = ?',
                     (novos_pontos, novo_nivel, membro['id']))
        conn.execute('INSERT INTO historico_pontos (membro_id, descricao, pontos) VALUES (?, ?, ?)',
                     (membro['id'], sol['atividade'], sol['pontos']))
        conn.execute('UPDATE solicitacoes SET status = "aprovado", admin_nota = ?, data_resposta = ? WHERE id = ?',
                     (admin_nota, datetime.now().isoformat(), sol_id))
        conn.commit()
        conn.close()
        self.send_json(200, {"success": True, "message": f"Aprovado! +{sol['pontos']} estrelas para {sol['membro_nome']}"})

    def handle_rejeitar_pontos(self, data):
        """Admin rejeita solicitação com motivo."""
        sol_id = data.get('id')
        admin_nota = data.get('admin_nota', '').strip()

        conn = get_db()
        sol = conn.execute('SELECT * FROM solicitacoes WHERE id = ? AND status = "pendente"', (sol_id,)).fetchone()
        if not sol:
            conn.close()
            self.send_json(404, {"error": "Solicitação não encontrada ou já processada"})
            return

        conn.execute('UPDATE solicitacoes SET status = "rejeitado", admin_nota = ?, data_resposta = ? WHERE id = ?',
                     (admin_nota, datetime.now().isoformat(), sol_id))
        conn.commit()
        conn.close()
        self.send_json(200, {"success": True, "message": "Solicitação rejeitada"})

    # ══════════════════════════════
    #  PONTUAR DIRETO (mantido para admin)
    # ══════════════════════════════
    def handle_pontuar(self, data):
        email = data.get('email', '').strip().lower()
        descricao = data.get('descricao', '').strip()
        pontos = data.get('pontos', 0)
        if not email or not descricao or not pontos:
            self.send_json(400, {"error": "Campos obrigatórios: email, descricao, pontos"})
            return
        conn = get_db()
        membro = conn.execute('SELECT id, pontos FROM membros WHERE email = ? AND ativo = 1', (email,)).fetchone()
        if not membro:
            conn.close()
            self.send_json(404, {"error": "Membro não encontrado"})
            return
        novos_pontos = membro['pontos'] + int(pontos)
        novo_nivel = calc_nivel(novos_pontos)
        conn.execute('UPDATE membros SET pontos = ?, nivel = ? WHERE id = ?',
                     (novos_pontos, novo_nivel, membro['id']))
        conn.execute('INSERT INTO historico_pontos (membro_id, descricao, pontos) VALUES (?, ?, ?)',
                     (membro['id'], descricao, int(pontos)))
        conn.commit()
        conn.close()
        self.send_json(200, {"success": True, "pontos_total": novos_pontos, "nivel": novo_nivel})

    # ══════════════════════════════
    #  CADASTRO & EVENTOS
    # ══════════════════════════════
    def handle_cadastro(self, data):
        required = ['nome', 'email', 'telefone']
        for field in required:
            if not data.get(field, '').strip():
                self.send_json(400, {"error": f"Campo '{field}' é obrigatório"})
                return
        conn = get_db()
        try:
            conn.execute(
                '''INSERT INTO membros (nome, email, telefone, instagram, profissao, como_conheceu)
                   VALUES (?, ?, ?, ?, ?, ?)''',
                (data['nome'].strip(), data['email'].strip().lower(), data['telefone'].strip(),
                 data.get('instagram', '').strip(), data.get('profissao', '').strip(),
                 data.get('como_conheceu', '').strip())
            )
            conn.commit()
            self.send_json(201, {"success": True, "message": "Cadastro realizado com sucesso!"})
        except sqlite3.IntegrityError:
            self.send_json(409, {"error": "Este e-mail já está cadastrado"})
        finally:
            conn.close()

    def handle_inscricao_evento(self, data):
        conn = get_db()
        try:
            membro = conn.execute('SELECT id FROM membros WHERE email = ?',
                                  (data.get('email', '').strip().lower(),)).fetchone()
            membro_id = membro['id'] if membro else None
            conn.execute(
                '''INSERT INTO inscricoes_eventos (membro_id, evento_titulo, evento_data, nome, email, telefone)
                   VALUES (?, ?, ?, ?, ?, ?)''',
                (membro_id, data.get('evento_titulo', ''), data.get('evento_data', ''),
                 data['nome'].strip(), data['email'].strip().lower(), data['telefone'].strip())
            )
            conn.commit()
            self.send_json(201, {"success": True, "message": "Inscrição confirmada!"})
        except Exception as e:
            self.send_json(500, {"error": str(e)})
        finally:
            conn.close()

    # ══════════════════════════════
    #  ADMIN
    # ══════════════════════════════
    def handle_get_membros(self):
        conn = get_db()
        rows = conn.execute('SELECT * FROM membros ORDER BY data_cadastro DESC').fetchall()
        conn.close()
        self.send_json(200, [dict(row) for row in rows])

    def handle_get_inscricoes(self):
        conn = get_db()
        rows = conn.execute('SELECT * FROM inscricoes_eventos ORDER BY data_inscricao DESC').fetchall()
        conn.close()
        self.send_json(200, [dict(row) for row in rows])

    def handle_get_stats(self):
        conn = get_db()
        total_membros = conn.execute('SELECT COUNT(*) FROM membros WHERE ativo = 1').fetchone()[0]
        total_inscricoes = conn.execute('SELECT COUNT(*) FROM inscricoes_eventos').fetchone()[0]
        pendentes = conn.execute('SELECT COUNT(*) FROM solicitacoes WHERE status = "pendente"').fetchone()[0]
        hoje = datetime.now().strftime('%Y-%m-%d')
        novos_hoje = conn.execute('SELECT COUNT(*) FROM membros WHERE date(data_cadastro) = ?', (hoje,)).fetchone()[0]
        niveis = {}
        for row in conn.execute('SELECT nivel, COUNT(*) as cnt FROM membros WHERE ativo = 1 GROUP BY nivel'):
            niveis[row[0]] = row[1]
        conn.close()
        self.send_json(200, {
            "total_membros": total_membros,
            "total_inscricoes": total_inscricoes,
            "novos_hoje": novos_hoje,
            "pendentes": pendentes,
            "por_nivel": niveis
        })

    def handle_delete_membro(self, membro_id):
        conn = get_db()
        conn.execute('UPDATE membros SET ativo = 0 WHERE id = ?', (membro_id,))
        conn.commit()
        conn.close()
        self.send_json(200, {"success": True, "message": "Membro desativado"})

    def serve_admin_page(self):
        admin_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'admin.html')
        try:
            with open(admin_path, 'rb') as f:
                content = f.read()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.end_headers()
            self.wfile.write(content)
        except FileNotFoundError:
            self.send_json(404, {"error": "Admin page not found"})

    def log_message(self, format, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {args[0]}")

if __name__ == '__main__':
    init_db()
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    server = http.server.HTTPServer(('0.0.0.0', PORT), APIHandler)
    print(f"\n✦ Clube Papo Delas - Servidor rodando!")
    print(f"  Site:  http://localhost:{PORT}")
    print(f"  Admin: http://localhost:{PORT}/admin")
    print(f"  DB:    {DB_PATH}\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")
        server.server_close()
