
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import timedelta
import sqlite3

app = Flask(__name__)
app.secret_key = "sgl_chave_secreta"
app.permanent_session_lifetime = timedelta(days=30)

BANCO = "sgl.db"


def conectar():
    conexao = sqlite3.connect(BANCO)
    conexao.row_factory = sqlite3.Row
    return conexao


def criar_tabelas():
    conexao = conectar()

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT NOT NULL UNIQUE,
            senha TEXT NOT NULL
        )
    """)

    conexao.execute("""
        CREATE TABLE IF NOT EXISTS veiculos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            modelo TEXT NOT NULL,
            placa TEXT NOT NULL UNIQUE,
            cor TEXT NOT NULL,
            cpf TEXT NOT NULL,
            telefone TEXT NOT NULL,
            vaga TEXT UNIQUE,
            status TEXT DEFAULT 'EM ESPERA'
        )
    """)

    conexao.commit()
    conexao.close()


# =========================
# SISTEMA DE VEÍCULOS
# =========================

class Veiculo:
    def __init__(self, nome, modelo, placa, cor, cpf, telefone,
                 vaga=None, status="EM ESPERA"):
        self.nome = nome
        self.modelo = modelo
        self.placa = placa
        self.cor = cor
        self.cpf = cpf
        self.telefone = telefone
        self.vaga = vaga
        self.status = status


class Sistema:

    def cadastrar_veiculo(self, nome, modelo, placa, cor, cpf, telefone):

        placa = placa.upper().strip()

        if self.buscar_por_placa(placa):
            return False, f"A placa {placa} já está cadastrada!"

        conexao = conectar()

        vagas = ["A1", "A2", "A3", "A4"]

        vagas_ocupadas = [
            linha["vaga"]
            for linha in conexao.execute(
                "SELECT vaga FROM veiculos"
            ).fetchall()
        ]

        vaga_livre = None

        for vaga in vagas:
            if vaga not in vagas_ocupadas:
                vaga_livre = vaga
                break

        if vaga_livre is None:
            conexao.close()
            return False, "Todas as vagas estão ocupadas!"

        conexao.execute("""
            INSERT INTO veiculos
            (nome, modelo, placa, cor, cpf, telefone, vaga, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            nome, modelo, placa, cor, cpf, telefone,
            vaga_livre, "EM ESPERA"
        ))

        conexao.commit()
        conexao.close()

        return True, f"Veículo cadastrado na vaga {vaga_livre}!"

    def listar_veiculos(self):
        conexao = conectar()

        registros = conexao.execute(
            "SELECT * FROM veiculos ORDER BY vaga"
        ).fetchall()

        conexao.close()

        veiculos = []

        for registro in registros:
            veiculos.append(Veiculo(
                registro["nome"],
                registro["modelo"],
                registro["placa"],
                registro["cor"],
                registro["cpf"],
                registro["telefone"],
                registro["vaga"],
                registro["status"]
            ))

        return veiculos

    def buscar_por_placa(self, placa):
        conexao = conectar()

        registro = conexao.execute(
            "SELECT * FROM veiculos WHERE placa = ?",
            (placa.upper().strip(),)
        ).fetchone()

        conexao.close()

        if registro is None:
            return None

        return Veiculo(
            registro["nome"],
            registro["modelo"],
            registro["placa"],
            registro["cor"],
            registro["cpf"],
            registro["telefone"],
            registro["vaga"],
            registro["status"]
        )

    def remover_veiculo(self, placa):
        conexao = conectar()

        resultado = conexao.execute(
            "DELETE FROM veiculos WHERE placa = ?",
            (placa.upper().strip(),)
        )

        conexao.commit()
        conexao.close()

        if resultado.rowcount == 0:
            return False, "Veículo não encontrado!"

        return True, "Veículo removido com sucesso!"

    def atualizar_status(self, placa, status):
        status_validos = ["EM ESPERA", "EM ANDAMENTO", "PRONTO"]

        if status not in status_validos:
            return False

        conexao = conectar()

        resultado = conexao.execute(
            "UPDATE veiculos SET status = ? WHERE placa = ?",
            (status, placa.upper().strip())
        )

        conexao.commit()
        conexao.close()

        return resultado.rowcount > 0


sistema = Sistema()


# =========================
# LOGIN
# =========================

@app.route("/", methods=["GET", "POST"])
def index():

    # Se já estiver conectado, vai direto para a garagem
    if request.method == "GET" and "usuario_id" in session:
        return redirect(url_for("garagem"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        lembrar = request.form.get("lembrar")

        conexao = conectar()

        usuario = conexao.execute(
            "SELECT * FROM usuarios WHERE email = ?",
            (email,)
        ).fetchone()

        conexao.close()

        if usuario and check_password_hash(usuario["senha"], senha):

            session.clear()

            # Define se a sessão será permanente
            session.permanent = (lembrar == "sim")

            session["usuario_id"] = usuario["id"]
            session["usuario_email"] = usuario["email"]

            return redirect(url_for("garagem"))

        flash("E-mail ou senha incorretos!", "erro")

    return render_template("login.html")



# =========================
# CADASTRO DE USUÁRIO
# =========================

@app.route("/cadastro", methods=["GET", "POST"])
def cadastro():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        confirmar = request.form.get("confirmar_senha", "")

        if senha != confirmar:
            flash("As senhas não são iguais!", "erro")
            return redirect(url_for("cadastro"))

        conexao = conectar()

        try:
            senha_protegida = generate_password_hash(senha)

            conexao.execute(
                "INSERT INTO usuarios (email, senha) VALUES (?, ?)",
                (email, senha_protegida)
            )

            conexao.commit()
            flash("Cadastro realizado com sucesso!", "sucesso")
            return redirect(url_for("index"))

        except sqlite3.IntegrityError:
            flash("Esse e-mail já está cadastrado!", "erro")

        finally:
            conexao.close()

    return render_template("cadastro_pessoa.html")


# =========================
# ESQUECI MINHA SENHA
# =========================

@app.route("/esqueci-senha", methods=["GET", "POST"])
def esqueci_senha():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        confirmar = request.form.get("confirmar_senha", "")

        if senha != confirmar:
            flash("As senhas não são iguais!", "erro")
            return redirect(url_for("esqueci_senha"))

        conexao = conectar()

        usuario = conexao.execute(
            "SELECT * FROM usuarios WHERE email = ?",
            (email,)
        ).fetchone()

        if usuario:
            senha_protegida = generate_password_hash(senha)

            conexao.execute(
                "UPDATE usuarios SET senha = ? WHERE email = ?",
                (senha_protegida, email)
            )

            conexao.commit()
            conexao.close()

            flash("Senha alterada com sucesso!", "sucesso")
            return redirect(url_for("index"))

        conexao.close()

        flash("E-mail não encontrado!", "erro")

    return render_template("esqueci_senha.html")


# =========================
# GARAGEM
# =========================

@app.route("/garagem")
def garagem():
    veiculos = sistema.listar_veiculos()
    return render_template("garagem.html", veiculos=veiculos)


# =========================
# CADASTRAR CARRO
# =========================

@app.route("/cadastrar-carro", methods=["GET", "POST"])
def cadastrar_carro():

    if request.method == "POST":

        nome = request.form.get("nome", "").strip()
        modelo = request.form.get("modelo", "").strip()
        placa = request.form.get("placa", "").strip()
        cor = request.form.get("cor", "").strip()
        cpf = request.form.get("cpf", "").strip()
        telefone = request.form.get("telefone", "").strip()

        if not all([nome, modelo, placa, cor, cpf, telefone]):
            flash("Preencha todos os campos!", "erro")
            return redirect(url_for("cadastrar_carro"))

        sucesso, mensagem = sistema.cadastrar_veiculo(
            nome, modelo, placa, cor, cpf, telefone
        )

        flash(mensagem, "sucesso" if sucesso else "erro")

        if sucesso:
            return redirect(url_for("garagem"))

        return redirect(url_for("cadastrar_carro"))

    return render_template("cadastrar_carro.html")


# =========================
# BUSCAR VEÍCULO
# =========================

@app.route("/buscar")
def buscar():

    placa = request.args.get("placa", "").strip()
    veiculo = sistema.buscar_por_placa(placa) if placa else None

    return render_template(
        "garagem.html",
        veiculos=[veiculo] if veiculo else [],
        busca=placa
    )


# =========================
# REMOVER VEÍCULO
# =========================

@app.route("/remover/<placa>", methods=["POST"])
def remover(placa):

    sucesso, mensagem = sistema.remover_veiculo(placa)

    flash(mensagem, "sucesso" if sucesso else "erro")

    return redirect(url_for("garagem"))


# =========================
# ATUALIZAR STATUS
# =========================

@app.route("/atualizar-status/<placa>", methods=["POST"])
def atualizar_status(placa):

    status = request.form.get("status")
    sucesso = sistema.atualizar_status(placa, status)

    if sucesso:
        flash("Status atualizado!", "sucesso")
    else:
        flash("Não foi possível atualizar o status.", "erro")

    return redirect(url_for("garagem"))


@app.route("/sair")
def sair():
    session.clear()
    return redirect(url_for("index"))


if __name__ == "__main__":
    criar_tabelas()
    app.run(debug=True)
