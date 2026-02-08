from peewee import *
import datetime

# Cria a base de dados num ficheiro local
db = SqliteDatabase('vidro.db')

class BaseModel(Model):
    class Meta:
        database = db

# Tabela de Utilizadores (Admin/Operador) [cite: 38]
class User(BaseModel):
    username = CharField(unique=True)
    password = CharField()
    role = CharField() # 'admin' ou 'operador'

# Tabelas Base [cite: 26, 27, 29]
class PontoRecolha(BaseModel):
    nome = CharField()
    morada = CharField()
    latitude = FloatField()   # Novo campo
    longitude = FloatField()  # Novo campo
    pessoa_contacto = CharField(null=True) # Exigido [cite: 26]
    telefone = CharField(null=True)        # Exigido [cite: 26]
    
class TipoVidro(BaseModel):
    nome = CharField()
    cor = CharField()            # Exigido [cite: 27]
    grau_qualidade = CharField() # Exigido [cite: 27]
    preco_base = FloatField() # Adicionei preço base para facilitar calculos

class Cliente(BaseModel):
    nome = CharField()
    empresa = CharField(null=True) # Exigido [cite: 29]
    nif = CharField()
    email = CharField(null=True)   # Exigido [cite: 29]
    telefone = CharField(null=True)# Exigido [cite: 29]


# Gestão de Stock (Lotes) [cite: 21, 28]
class LoteVidro(BaseModel):
    tipo = ForeignKeyField(TipoVidro, backref='lotes')
    ponto = ForeignKeyField(PontoRecolha, backref='lotes')
    peso_kg = FloatField()
    data_recolha = DateField(default=datetime.date.today)
    estado = CharField(default='Em Stock') # 'Em Stock', 'Vendido'

# Gestão de Vendas (Encomendas) [cite: 30, 31]
class Encomenda(BaseModel):
    cliente = ForeignKeyField(Cliente, backref='encomendas')
    criado_por = ForeignKeyField(User, backref='minhas_encomendas') # Quem fez a venda
    data = DateField(default=datetime.date.today)
    valor_total = FloatField(default=0.0)
    estado = CharField(default='Aberta') # 'Aberta', 'Fechada/Faturada'

class ItemEncomenda(BaseModel):
    encomenda = ForeignKeyField(Encomenda, backref='itens')
    lote = ForeignKeyField(LoteVidro)
    peso = FloatField()
    preco_unitario = FloatField()
    total_linha = FloatField()

def criar_tabelas():
    with db:
        db.create_tables([User, PontoRecolha, TipoVidro, Cliente, LoteVidro, Encomenda, ItemEncomenda])