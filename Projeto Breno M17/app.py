from flask import Flask, render_template, request, redirect, url_for, session, flash
from models import *
from peewee import fn

app = Flask(__name__)
app.secret_key = "chave_secreta_projeto"


# --- Configuração da BD ---
@app.before_request
def before_request():
    db.connect()


@app.after_request
def after_request(response):
    db.close()
    return response


# --- Inicialização ---
# Cria tabelas e utilizador admin se não existirem [cite: 18]
def setup_inicial():
    # Cria as tabelas se elas não existirem (não apaga o ficheiro)
    criar_tabelas()

    # Criar Utilizador Admin se não existir [cite: 38]
    if not User.select().where(User.username == "admin").exists():
        User.create(username="admin", password="123", role="admin")

    # Criar Tipos de Vidro se não existirem [cite: 20, 27]
    if not TipoVidro.select().exists():
        TipoVidro.create(
            nome="Verde",
            preco_base=0.10,
            cor="Verde Garrafa",  # Campo obrigatório adicionado
            grau_qualidade="A",  # Campo obrigatório adicionado
        )
        TipoVidro.create(
            nome="Branco",
            preco_base=0.15,
            cor="Transparente",  # Campo obrigatório adicionado
            grau_qualidade="B",  # Campo obrigatório adicionado
        )

    # 3. Criar Pontos de Recolha (AGORA COM CONTACTO E TELEFONE)
    if not PontoRecolha.select().exists():
        # Rossio
        PontoRecolha.create(
            nome="Ecoponto Rossio",
            morada="Praça Dom Pedro IV, Lisboa",
            latitude=38.7138,
            longitude=-9.1394,
            pessoa_contacto="Sr. Silva",  # Campo obrigatório adicionado
            telefone="912345678",  # Campo obrigatório adicionado
        )

        # Escola
        PontoRecolha.create(
            nome="EP Bento Jesus Caraça",
            morada="Rua Vítor Cordon, Baixa Chiado",
            latitude=38.7089,
            longitude=-9.1413,
            pessoa_contacto="Secretaria",
            telefone="210987654",
        )

        # Cais do Sodré
        PontoRecolha.create(
            nome="Estação Cais do Sodré",
            morada="Praça do Duque de Terceira, Lisboa",
            latitude=38.7058,
            longitude=-9.1441,
            pessoa_contacto="Chefe de Estação",
            telefone="961234567",
        )
        print("Base de dados populada com sucesso!")


# Executar o setup
setup_inicial()


# --- Decorador de Segurança ---
# Adiciona isto antes de qualquer rota que precise de login
def login_required(f):
    def wrap(*args, **kwargs):
        if "user_id" not in session:
            flash("Acesso negado. Por favor, faça login.")
            return redirect(url_for("login"))
        return f(*args, **kwargs)

    wrap.__name__ = f.__name__
    return wrap


@app.before_request
def antes_de_cada_pedido():
    # Lista de rotas que NÃO precisam de login (login, registo e ficheiros estáticos)
    rotas_publicas = ["login", "register", "static"]

    if "user_id" not in session and request.endpoint not in rotas_publicas:
        return redirect(url_for("login"))


# --- Rotas ---


@app.route("/")
def index():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    # Busca todos os pontos de recolha para o mapa [cite: 20, 26]
    pontos = PontoRecolha.select()
    # Conta os lotes em stock para o dashboard [cite: 21, 28]
    total_lotes = LoteVidro.select().where(LoteVidro.estado == "Em Stock").count()

    return render_template("index.html", total_lotes=total_lotes, pontos_mapa=pontos)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.get_or_none(User.username == request.form["username"])
        if user and user.password == request.form["password"]:
            session["user_id"] = user.id
            session["role"] = user.role
            session["username"] = user.username  # LINHA OBRIGATÓRIA
            return redirect(url_for("index"))
        flash("Dados incorretos!")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# --- Rota de Registo (Novo Utilizador) ---
@app.route("/register", methods=["GET", "POST"])
def register():
    # Se o utilizador já estiver logado, não precisa de registar nova conta
    if "user_id" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        # Verificar se o nome de utilizador já existe para não dar erro de BD
        if User.select().where(User.username == username).exists():
            flash("Erro: Este nome de utilizador já está em uso.", "danger")
        else:
            # Criar novo utilizador como 'operador' por defeito
            User.create(username=username, password=password, role="operador")
            flash("Conta criada com sucesso! Já pode fazer login.", "success")
            return redirect(url_for("login"))

    return render_template("register.html")


# Rota para Registar um Novo Lote (Entrada de Vidro) [cite: 21]
@app.route("/novo_lote", methods=["GET", "POST"])
@login_required
def novo_lote():
    if session.get("role") != "admin":
        return redirect(url_for("index"))

    if request.method == "POST":
        peso_raw = request.form.get("peso")

        # VERIFICAÇÃO DE SEGURANÇA: Evita erro de sintaxe/conversão
        if not peso_raw or float(peso_raw) <= 0:
            flash("Erro: Deve inserir um peso válido superior a 0kg.", "danger")
            return redirect(url_for("novo_lote"))

        LoteVidro.create(
            tipo=request.form["tipo_id"],
            ponto=request.form["ponto_id"],
            peso_kg=float(peso_raw),
            estado="Em Stock",
        )
        flash("Lote registado com sucesso!", "success")
        return redirect(url_for("lista_lotes"))

    tipos = TipoVidro.select()
    pontos = PontoRecolha.select()
    return render_template("novo_lote.html", tipos=tipos, pontos=pontos)


# Rota para o Admin gerir os tipos de vidro
# --- GESTÃO DE TIPOS (Com Verificação e Edição) ---
@app.route("/gestao_tipos", methods=["GET", "POST"])
@login_required
def gestao_tipos():
    if session.get("role") != "admin":
        return redirect(url_for("index"))

    if request.method == "POST":
        nome_novo = request.form["nome"].strip()

        # VERIFICAÇÃO: Impede duplicados
        existe = (
            TipoVidro.select()
            .where(fn.Lower(TipoVidro.nome) == nome_novo.lower())
            .exists()
        )

        if existe:
            flash(f"O tipo de vidro '{nome_novo}' já existe no sistema.", "warning")
        else:
            TipoVidro.create(
                nome=nome_novo,
                cor=request.form["cor"],
                grau_qualidade=request.form["qualidade"],
                preco_base=float(request.form["preco"]),
            )
            flash("Novo material adicionado!", "success")

    tipos = TipoVidro.select()
    return render_template("gestao_tipos.html", tipos=tipos)


@app.route("/editar_tipo/<int:id>", methods=["POST"])
@login_required
def editar_tipo(id):
    if session.get("role") == "admin":
        t = TipoVidro.get_by_id(id)
        t.preco_base = float(request.form["preco"])
        t.grau_qualidade = request.form["qualidade"]
        t.save()
        flash("Tipo atualizado!")
    return redirect(url_for("gestao_tipos"))


# --- LISTA E EDIÇÃO DE LOTES ---
@app.route("/lista_lotes")
@login_required
def lista_lotes():
    if session.get("role") != "admin":
        return redirect(url_for("index"))
    # Requisito: Visualizar lotes (peso, tipo, origem)
    lotes = LoteVidro.select().order_by(LoteVidro.data_recolha.desc())
    return render_template("lista_lotes.html", lotes=lotes)


@app.route("/editar_lote/<int:id>", methods=["POST"])
@login_required
def editar_lote(id):
    if session.get("role") == "admin":
        lote = LoteVidro.get_by_id(id)
        lote.peso_kg = float(request.form["peso"])
        lote.estado = request.form["estado"]
        lote.save()
        flash("Lote atualizado com sucesso!")
    return redirect(url_for("lista_lotes"))

# --- ROTA DE NOVA VENDA (COM SINCRONIZAÇÃO AUTOMÁTICA) ---
@app.route('/nova_venda', methods=['GET', 'POST'])
@login_required
def nova_venda():
    user_atual_nome = session['username']
    user_atual_role = session['role'] # 'admin' ou 'operador'

    # Determinar a etiqueta com base no cargo
    label = "Admin" if user_atual_role == 'admin' else "Cliente"
    
    # 1. SINCRONIZAÇÃO do utilizador atual
    cliente_logado, _ = Cliente.get_or_create(
        nome=user_atual_nome, 
        defaults={'nif':'999999990', 'empresa': label}
    )

    if request.method == 'POST':
        if session['role'] == 'admin':
            cliente_id = request.form.get('cliente_id')
        else:
            cliente_id = cliente_logado.id
            
        if not cliente_id:
            flash("Erro: Cliente não identificado.", "danger")
            return redirect(url_for('nova_venda'))

        enc = Encomenda.create(cliente=cliente_id, criado_por=session['user_id'])
        return redirect(url_for('gerir_encomenda', id=enc.id))

    # 2. PREPARAR DROPDOWN (Apenas para Admin)
    clientes = []
    if session['role'] == 'admin':
        # Sincronizar todos os outros Users existentes para garantir que aparecem
        for u in User.select():
            u_label = "Admin" if u.role == 'admin' else "Cliente"
            Cliente.get_or_create(
                nome=u.username, 
                defaults={'nif':'999999990', 'empresa': u_label}
            )
        
        clientes = Cliente.select().order_by(Cliente.nome)
    
    stock = (TipoVidro.select(TipoVidro, fn.SUM(LoteVidro.peso_kg).alias('total'))
            .join(LoteVidro, JOIN.LEFT_OUTER)
            .where(LoteVidro.estado == 'Em Stock')
            .group_by(TipoVidro.id))
            
    return render_template('nova_venda.html', clientes=clientes, stock=stock, cliente_logado=cliente_logado)

# Rota para o botão "+ Novo Cliente" do Admin
@app.route('/criar_cliente_rapido', methods=['POST'])
@login_required
def criar_cliente_rapido():
    if session.get('role') == 'admin':
        nome = request.form.get('novo_nome')
        # Todas as novas contas manuais são Clientes por definição
        Cliente.get_or_create(
            nome=nome, 
            nif=request.form.get('novo_nif'), 
            defaults={'empresa': 'Cliente'}
        )
        flash("Novo cliente registado!", "success")
    return redirect(url_for('nova_venda'))


# Rota para Adicionar Itens à Encomenda
@app.route("/encomenda/<id>", methods=["GET", "POST"])
@login_required
def gerir_encomenda(id):
    encomenda = Encomenda.get_by_id(id)

    if request.method == "POST":
        tipo_id = request.form.get("tipo_id")
        peso_raw = request.form.get("peso")

        # VERIFICAÇÃO DE SEGURANÇA: Impede erro se o dropdown estiver vazio ou peso for 0
        if not tipo_id or not peso_raw or float(peso_raw) <= 0:
            flash("Erro: Selecione um material e insira um peso válido!", "danger")
            return redirect(url_for("gerir_encomenda", id=id))

        peso_desejado = float(peso_raw)

        # 1. Verificar quanto temos no total desse tipo
        lotes_disponiveis = (
            LoteVidro.select()
            .where((LoteVidro.tipo == tipo_id) & (LoteVidro.estado == "Em Stock"))
            .order_by(LoteVidro.id)
        )  # FIFO: Vende os mais antigos primeiro

        total_em_stock = sum(l.peso_kg for l in lotes_disponiveis)

        if peso_desejado > total_em_stock:
            flash(f"Erro: Stock insuficiente. Só tens {total_em_stock}kg desse tipo.")
        else:
            peso_falta_retirar = peso_desejado
            tipo_obj = TipoVidro.get_by_id(tipo_id)

            # 2. Algoritmo de Abate de Stock
            for lote in lotes_disponiveis:
                if peso_falta_retirar <= 0:
                    break

                quantidade_a_tirar_deste_lote = 0

                if lote.peso_kg >= peso_falta_retirar:
                    # Este lote tem tudo o que precisamos
                    quantidade_a_tirar_deste_lote = peso_falta_retirar
                    lote.peso_kg -= peso_falta_retirar
                    peso_falta_retirar = 0
                else:
                    # Este lote não chega, levamos tudo e passamos ao próximo
                    quantidade_a_tirar_deste_lote = lote.peso_kg
                    peso_falta_retirar -= lote.peso_kg
                    lote.peso_kg = 0

                # Se o lote ficou a zero, marcamos como vendido
                if lote.peso_kg == 0:
                    lote.estado = "Vendido"
                lote.save()

                # Regista o item na encomenda
                ItemEncomenda.create(
                    encomenda=encomenda,
                    lote=lote,  # Associamos ao lote de onde tirámos
                    tipo_vidro=tipo_obj,  # IMPORTANTE: Adicionar este campo ao ItemEncomenda se não existir, ou ignorar
                    peso=quantidade_a_tirar_deste_lote,
                    preco_unitario=tipo_obj.preco_base,
                    total_linha=quantidade_a_tirar_deste_lote * tipo_obj.preco_base,
                )

            # Atualiza o valor total da encomenda
            encomenda.valor_total += peso_desejado * tipo_obj.preco_base
            encomenda.save()
            flash("Vidro adicionado com sucesso!")

    # Query para o Dropdown Agrupado (Soma os pesos por tipo)
    tipos_com_stock = (
        TipoVidro.select(TipoVidro, fn.SUM(LoteVidro.peso_kg).alias("total_kg"))
        .join(LoteVidro)
        .where(LoteVidro.estado == "Em Stock")
        .group_by(TipoVidro.id)
    )

    return render_template(
        "gerir_encomenda.html", encomenda=encomenda, tipos_disponiveis=tipos_com_stock
    )


# --- Histórico de Encomendas ---
@app.route("/historico")
@login_required
def historico():
    # 1. Começamos com uma query base (todas as encomendas)
    query = Encomenda.select()

    # 2. Lógica para ADMIN
    if session["role"] == "admin":
        cliente_id = request.args.get("cliente")

        # Só filtramos se o cliente_id existir e não for vazio
        if cliente_id and cliente_id != "":
            try:
                # Convertemos para inteiro para garantir compatibilidade com a BD
                query = query.where(Encomenda.cliente == int(cliente_id))
            except ValueError:
                pass  # Se der erro na conversão, ignora o filtro

    # 3. Lógica para OPERADOR (Vê apenas as suas)
    else:
        query = query.where(Encomenda.criado_por == session["user_id"])

    # 4. Ordenação final (mais recente primeiro)
    encomendas = query.order_by(Encomenda.data.desc())

    # 5. Buscar clientes para o dropdown
    clientes = Cliente.select()

    return render_template("historico.html", encomendas=encomendas, clientes=clientes)


# Fatura Simples [cite: 32]
@app.route("/fatura/<id>")
def fatura(id):
    encomenda = Encomenda.get_by_id(id)
    return render_template("fatura.html", encomenda=encomenda)


if __name__ == "__main__":
    app.run(debug=True)

    # https://www.youtube.com/watch?v=fJixdxPOz-E
