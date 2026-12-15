"""
Gerador de dados fictícios da Studio Aurora (agência de marketing digital, ~8 pessoas).

Gera três arquivos na mesma pasta deste script:
    - sample_transactions.csv   -> ~1.800 transações (24 meses realizados + 1 mês previsto)
    - sample_budget.csv         -> orçamento mensal por categoria
    - template_importacao.csv   -> modelo para o cliente preencher

Os resultados são reproduzíveis (seed fixa) e "realistas" de propósito:
    * sazonalidade com picos em março e novembro;
    * um pagamento de cliente que atrasa quase um mês;
    * um mês de caixa apertado (ago/2025) após queda de projetos;
    * a saída de um cliente grande (DeltaTech) a partir de set/2025;
    * uma despesa atípica (reforma do estúdio, jul/2026).

Uso:
    python data/generate_sample.py
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------- #
# Configuração geral
# --------------------------------------------------------------------------- #
SEED = 42
OUTPUT_DIR = Path(__file__).resolve().parent

FIRST_MONTH = date(2024, 12, 1)  # índice 0 = dez/2024
REALIZED_MONTHS = 24  # dez/2024 a nov/2026
FUTURE_MONTHS = 1  # dez/2026 (apenas lançamentos recorrentes, como "previsto")
REFERENCE_DATE = date(2026, 11, 30)  # "hoje" fictício: tudo depois é previsto
LAST_DATE = date(2026, 12, 31)

TIGHT_MONTH_INDEX = 8  # ago/2025
ATYPICAL_MONTH_INDEX = 19  # jul/2026
ATYPICAL_EXPENSE = 42_000.00
RAISE_START = date(2026, 1, 1)  # reajustes de contratos, salários e aluguel

SEASONALITY = {
    1: 0.85, 2: 0.90, 3: 1.25, 4: 1.00, 5: 1.00, 6: 0.95,
    7: 0.90, 8: 0.80, 9: 1.00, 10: 1.05, 11: 1.30, 12: 0.90,
}

NEVER = 10_000  # "sem data de término"


@dataclass(frozen=True)
class Client:
    name: str
    monthly_fee: float
    start: int  # índice do mês de início
    end: int = NEVER  # índice do primeiro mês SEM contrato


@dataclass(frozen=True)
class Employee:
    name: str
    role: str
    salary: float
    start: int = 0


CLIENTS = [
    Client("Alfa Contabilidade", 6500, 0),
    Client("Bella Moda", 4800, 0),
    Client("Clínica Vida Plena", 8400, 0),
    Client("DeltaTech Soluções", 12000, 0, end=9),  # churn a partir de set/2025
    Client("Escola Horizonte", 4100, 1),
    Client("Farmácia Popular Norte", 3600, 2),
    Client("Gráfica Rápida", 3000, 0, end=10),
    Client("Hotel Brisa Mar", 10000, 3),
    Client("Imobiliária Central", 6900, 5),
    Client("Jardim Sabor Restaurante", 3800, 6),
    Client("Kappa Engenharia", 9200, 8),
    Client("Loja Nova Era", 4500, 10),
]

# (cliente, índice do mês) -> dias de atraso no pagamento
LATE_PAYMENTS = {("Hotel Brisa Mar", 8): 27}

PROJECT_CLIENTS = [c.name for c in CLIENTS] + [
    "Padaria Trigo Dourado", "Studio Pilates Corpo", "Auto Center Veloz",
    "Construtora Pilar", "Ótica Visão Clara", "Pet Shop Amigo Fiel",
]
PROJECT_TYPES = [
    "Site institucional", "Campanha de lançamento", "Identidade visual",
    "Landing page", "Vídeo institucional", "Branding", "E-commerce",
]
CONSULTING_TYPES = ["Consultoria de marketing", "Mentoria de redes sociais", "Auditoria de SEO"]

EMPLOYEES = [
    Employee("Ana Souza", "Diretora Criativa", 8500),
    Employee("Bruno Lima", "Gestor de Tráfego", 5200),
    Employee("Carla Mendes", "Designer Sênior", 4600),
    Employee("Diego Alves", "Designer", 3200),
    Employee("Elisa Rocha", "Redatora", 3600),
    Employee("Felipe Costa", "Social Media", 2800),
    Employee("Gabriela Nunes", "Atendimento", 3000),
    Employee("Henrique Dias", "Desenvolvedor Web", 5600, start=6),
]

# (nome, valor, dia do mês, cobrado em dólar?)
SAAS_TOOLS = [
    ("Adobe Creative Cloud", 1890.00, 8, True),
    ("Google Workspace", 420.00, 8, False),
    ("Slack", 310.00, 12, True),
    ("Notion", 190.00, 12, True),
    ("Figma", 540.00, 15, True),
    ("Semrush", 690.00, 18, True),
    ("RD Station Marketing", 1150.00, 10, False),
    ("Canva Pro", 150.00, 20, False),
    ("Zoom", 220.00, 22, True),
    ("Hospedagem e Cloud", 380.00, 25, True),
]

FREELANCER_ROLES = ["Motion designer", "Redator", "Fotógrafo", "Videomaker", "Dev front-end", "Ilustrador"]
FREELANCER_NAMES = ["Lucas M.", "Paula R.", "Rafael T.", "Beatriz C.", "Thiago P.", "Marina S.", "João V."]
EQUIPMENT_ITEMS = ["Notebook", "Monitor 27\"", "Câmera mirrorless", "Tablet gráfico", "Iluminação de estúdio", "Microfone e áudio"]

# (descrição, mínimo, máximo)
OPERATIONAL_ITEMS = [
    ("Almoço com cliente", 90, 260),
    ("Material de escritório", 40, 380),
    ("Transporte / Uber", 25, 120),
    ("Café e copa", 60, 340),
    ("Correios e entregas", 20, 90),
    ("Manutenção e limpeza", 150, 480),
    ("Tarifas bancárias", 20, 95),
]

CHECKING = "Conta Corrente"
CARD = "Cartão Corporativo"
SAVINGS = "Reserva (CDB)"

# Categorias cujo orçamento acompanha o realizado (contratos e custos previsíveis)
FIXED_CATEGORIES = {
    "Retainers", "Folha de Pagamento", "Encargos Trabalhistas", "Impostos",
    "Aluguel e Condomínio", "Contas Fixas", "Serviços Contábeis", "Software e SaaS",
}
# Categorias cujo orçamento segue a sazonalidade da agência
SEASONAL_CATEGORIES = {"Projetos", "Consultorias", "Marketing e Anúncios", "Freelancers"}

# Alíquota estimada do Simples Nacional sobre as entradas do mês anterior
TAX_RATE = 0.085
PAYROLL_CHARGES_RATE = 0.12  # FGTS + provisões (Simples Nacional dispensa INSS patronal)


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def add_months(d: date, n: int) -> date:
    year, month0 = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(year, month0 + 1, 1)


def pick_day(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def next_business_day(d: date) -> date:
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def round_to(value: float, step: float = 50) -> float:
    return round(round(value / step) * step, 2)


def random_date(rng: np.random.Generator, month: date) -> date:
    day = int(rng.integers(1, 29))
    return next_business_day(pick_day(month.year, month.month, day))


class Ledger:
    """Acumula lançamentos e define o status pela data de referência."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, when: date, descricao: str, valor: float, tipo: str,
            categoria: str, conta: str = CHECKING) -> None:
        if when > LAST_DATE:  # parcelas que caem depois do horizonte são descartadas
            return
        self.rows.append({
            "data": when,
            "descricao": descricao,
            "valor": round(float(valor), 2),
            "tipo": tipo,
            "categoria": categoria,
            "conta": conta,
            "status": "realizado" if when <= REFERENCE_DATE else "previsto",
        })

    def revenue(self, when, descricao, valor, categoria, conta=CHECKING) -> None:
        self.add(when, descricao, valor, "entrada", categoria, conta)

    def expense(self, when, descricao, valor, categoria, conta=CHECKING) -> None:
        self.add(when, descricao, valor, "saida", categoria, conta)


# --------------------------------------------------------------------------- #
# Entradas
# --------------------------------------------------------------------------- #
def add_revenues(ledger: Ledger, rng: np.random.Generator, idx: int, month: date,
                 future: bool, pay_days: dict[str, int]) -> None:
    season = SEASONALITY[month.month]
    raise_factor = 1.06 if month >= RAISE_START else 1.0

    # Retainers (recorrentes, também aparecem como "previsto" no mês futuro)
    for client in CLIENTS:
        if not (client.start <= idx < client.end):
            continue
        when = next_business_day(pick_day(month.year, month.month, pay_days[client.name]))
        when += timedelta(days=LATE_PAYMENTS.get((client.name, idx), 0))
        ledger.revenue(when, f"Retainer mensal - {client.name}",
                       round_to(client.monthly_fee * raise_factor, 10), "Retainers")

    if future:
        return

    # Projetos pontuais (metade deles parcelados em 50% + 50% após 30 dias)
    lam = (1.0 if idx == TIGHT_MONTH_INDEX else 3.8) * season
    for _ in range(int(rng.poisson(lam))):
        client = str(rng.choice(PROJECT_CLIENTS))
        kind = str(rng.choice(PROJECT_TYPES))
        total = round_to(float(np.clip(rng.lognormal(np.log(8500), 0.55), 3000, 35000)))
        start = random_date(rng, month)
        desc = f"Projeto {kind} - {client}"
        if rng.random() < 0.5 and total >= 4000:
            half = round_to(total / 2)
            ledger.revenue(start, f"{desc} (entrada 50%)", half, "Projetos")
            ledger.revenue(next_business_day(start + timedelta(days=30)),
                           f"{desc} (entrega 50%)", total - half, "Projetos")
        else:
            ledger.revenue(start, desc, total, "Projetos")

    # Consultorias avulsas
    for _ in range(int(rng.poisson(3.0 * (0.8 + 0.2 * season)))):
        client = str(rng.choice(PROJECT_CLIENTS))
        kind = str(rng.choice(CONSULTING_TYPES))
        ledger.revenue(random_date(rng, month), f"{kind} - {client}",
                       round_to(float(rng.uniform(600, 3200))), "Consultorias")

    # Rendimento da reserva
    ledger.revenue(next_business_day(pick_day(month.year, month.month, 28)),
                   "Rendimento CDB reserva", float(rng.uniform(180, 420)),
                   "Rendimentos", SAVINGS)


# --------------------------------------------------------------------------- #
# Saídas
# --------------------------------------------------------------------------- #
def add_payroll(ledger: Ledger, idx: int, month: date) -> None:
    raise_factor = 1.05 if month >= RAISE_START else 1.0
    payroll = 0.0
    thirteenth = 0.0

    for emp in EMPLOYEES:
        if idx < emp.start:
            continue
        salary = round(emp.salary * raise_factor, 2)
        payroll += salary
        ledger.expense(next_business_day(pick_day(month.year, month.month, 5)),
                       f"Salário - {emp.name} ({emp.role})", salary, "Folha de Pagamento")
        if month.month == 12:
            thirteenth += salary
            ledger.expense(pick_day(month.year, 12, 20), f"13º salário - {emp.name}",
                           salary, "Folha de Pagamento")

    ledger.expense(next_business_day(pick_day(month.year, month.month, 20)),
                   "FGTS e INSS patronal", (payroll + thirteenth) * PAYROLL_CHARGES_RATE,
                   "Encargos Trabalhistas")


def add_fixed_costs(ledger: Ledger, rng: np.random.Generator, idx: int, month: date) -> None:
    y, m = month.year, month.month
    rent_factor = 1.045 if month >= RAISE_START else 1.0

    ledger.expense(next_business_day(pick_day(y, m, 5)), "Aluguel sala comercial",
                   round(4800 * rent_factor, 2), "Aluguel e Condomínio")
    ledger.expense(next_business_day(pick_day(y, m, 10)), "Condomínio", 780.00, "Aluguel e Condomínio")
    ledger.expense(next_business_day(pick_day(y, m, 12)), "Energia elétrica",
                   float(rng.uniform(380, 620)), "Contas Fixas")
    ledger.expense(next_business_day(pick_day(y, m, 15)), "Internet fibra", 289.90, "Contas Fixas")
    ledger.expense(next_business_day(pick_day(y, m, 15)), "Telefonia", 199.90, "Contas Fixas")
    ledger.expense(next_business_day(pick_day(y, m, 10)), "Honorários contábeis", 950.00, "Serviços Contábeis")

    if idx == TIGHT_MONTH_INDEX:  # mês apertado: despesas anuais concentradas
        ledger.expense(pick_day(y, m, 18), "IPTU e seguro anual do escritório", 6500.00, "Contas Fixas")

    for name, base, day, in_usd in SAAS_TOOLS:
        value = base * (float(rng.normal(1.0, 0.03)) if in_usd else 1.0)
        ledger.expense(next_business_day(pick_day(y, m, day)), f"Assinatura {name}",
                       value, "Software e SaaS", CARD)


def add_variable_costs(ledger: Ledger, rng: np.random.Generator, idx: int, month: date) -> None:
    season = SEASONALITY[month.month]

    # Anúncios
    for _ in range(int(rng.integers(4, 7))):
        platform = str(rng.choice(["Google Ads", "Meta Ads", "LinkedIn Ads"], p=[0.45, 0.40, 0.15]))
        ledger.expense(random_date(rng, month), f"{platform} - campanha própria",
                       round_to(float(rng.uniform(400, 1800)) * season ** 0.5, 10),
                       "Marketing e Anúncios", CARD)

    # Freelancers
    for _ in range(int(rng.poisson(3.5 * season))):
        role = str(rng.choice(FREELANCER_ROLES))
        name = str(rng.choice(FREELANCER_NAMES))
        ledger.expense(random_date(rng, month), f"Freelancer {role} - {name}",
                       round_to(float(rng.uniform(500, 3500))), "Freelancers")

    # Equipamentos (eventuais) e a despesa atípica
    if rng.random() < 0.20:
        ledger.expense(random_date(rng, month), f"Compra de {rng.choice(EQUIPMENT_ITEMS)}",
                       round_to(float(rng.uniform(1500, 9000)), 10), "Equipamentos e Estrutura", CARD)
    if idx == ATYPICAL_MONTH_INDEX:
        ledger.expense(pick_day(month.year, month.month, 14), "Reforma e mobiliário do estúdio",
                       ATYPICAL_EXPENSE, "Equipamentos e Estrutura")

    # Despesas operacionais do dia a dia
    for _ in range(int(rng.integers(16, 26))):
        desc, low, high = OPERATIONAL_ITEMS[int(rng.integers(0, len(OPERATIONAL_ITEMS)))]
        account = CHECKING if desc == "Tarifas bancárias" or rng.random() < 0.4 else CARD
        ledger.expense(random_date(rng, month), desc,
                       round(float(rng.uniform(low, high)), 2), "Despesas Operacionais", account)


def add_taxes(ledger: Ledger, months: list[date]) -> None:
    """Simples Nacional: percentual das entradas do mês anterior, pago no dia 20."""
    inflow_by_month: dict[tuple[int, int], float] = defaultdict(float)
    for row in ledger.rows:
        if row["tipo"] == "entrada":
            inflow_by_month[(row["data"].year, row["data"].month)] += row["valor"]

    for month in months:
        prev = add_months(month, -1)
        base = inflow_by_month.get((prev.year, prev.month)) or 38_000.0
        ledger.expense(next_business_day(pick_day(month.year, month.month, 20)),
                       "Simples Nacional (DAS)", base * TAX_RATE, "Impostos")


# --------------------------------------------------------------------------- #
# Montagem dos datasets
# --------------------------------------------------------------------------- #
def build_transactions(rng: np.random.Generator) -> pd.DataFrame:
    months = [add_months(FIRST_MONTH, i) for i in range(REALIZED_MONTHS + FUTURE_MONTHS)]
    pay_days = {c.name: int(rng.integers(5, 16)) for c in CLIENTS}
    ledger = Ledger()

    for idx, month in enumerate(months):
        future = month > REFERENCE_DATE
        add_revenues(ledger, rng, idx, month, future, pay_days)
        add_payroll(ledger, idx, month)
        add_fixed_costs(ledger, rng, idx, month)
        if not future:
            add_variable_costs(ledger, rng, idx, month)

    add_taxes(ledger, months)

    df = pd.DataFrame(ledger.rows)
    df["data"] = pd.to_datetime(df["data"])
    return df.sort_values(["data", "tipo", "descricao"], kind="stable").reset_index(drop=True)


def build_budget(transactions: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Orçamento mensal por categoria (planejado, não igual ao realizado)."""
    df = transactions.copy()
    df["mes"] = df["data"].dt.strftime("%Y-%m")
    all_months = [add_months(FIRST_MONTH, i).strftime("%Y-%m")
                  for i in range(REALIZED_MONTHS + FUTURE_MONTHS)]

    monthly = (df.groupby(["mes", "categoria"])["valor"].sum()
                 .unstack(fill_value=0.0).reindex(all_months, fill_value=0.0))
    realized = monthly.iloc[:REALIZED_MONTHS]

    rows = []
    for categoria in monthly.columns:
        # Média sem o maior mês, para um evento atípico não distorcer o planejamento
        values = realized[categoria].sort_values().iloc[:-1]
        baseline = float(values.mean())

        for mes in all_months:
            actual = float(monthly.at[mes, categoria])
            month_no = int(mes[5:])
            if categoria in FIXED_CATEGORIES:
                planned = actual * float(rng.normal(1.0, 0.015))
            elif categoria in SEASONAL_CATEGORIES:
                planned = baseline * SEASONALITY[month_no] * float(rng.uniform(0.92, 1.08))
            else:
                planned = baseline * float(rng.uniform(0.90, 1.10))

            planned = round_to(planned, 50)
            if planned > 0:
                rows.append({"mes": mes, "categoria": categoria, "valor_orcado": planned})

    return pd.DataFrame(rows).sort_values(["mes", "categoria"]).reset_index(drop=True)


TEMPLATE_CONTENT = (
    "data;descricao;valor;tipo;categoria;conta;status\n"
    "15/03/2026;Pagamento cliente Alfa;4500,00;entrada;Serviços;Conta Corrente;realizado\n"
    "16/03/2026;Assinatura Google Workspace;420,00;saida;Software;Cartão Corporativo;realizado\n"
    "20/03/2026;Aluguel do escritório;4800,00;saida;Aluguel;Conta Corrente;realizado\n"
    "05/04/2026;Projeto site Bella Moda;7500,00;entrada;;Conta Corrente;previsto\n"
    "10/04/2026;Honorários contábeis;950,00;saida;;Conta Corrente;previsto\n"
)


# --------------------------------------------------------------------------- #
# Execução
# --------------------------------------------------------------------------- #
def main() -> None:
    rng = np.random.default_rng(SEED)
    transactions = build_transactions(rng)
    budget = build_budget(transactions, rng)

    tx_path = OUTPUT_DIR / "sample_transactions.csv"
    budget_path = OUTPUT_DIR / "sample_budget.csv"
    template_path = OUTPUT_DIR / "template_importacao.csv"

    out = transactions.copy()
    out["data"] = out["data"].dt.strftime("%Y-%m-%d")
    out.to_csv(tx_path, index=False, float_format="%.2f", encoding="utf-8")
    budget.to_csv(budget_path, index=False, float_format="%.2f", encoding="utf-8")
    # utf-8-sig + ";" + vírgula decimal: abre direto no Excel em português
    template_path.write_text(TEMPLATE_CONTENT, encoding="utf-8-sig")

    signed = transactions["valor"].where(transactions["tipo"] == "entrada", -transactions["valor"])
    realized = transactions["status"] == "realizado"
    cumulative = signed[realized].groupby(transactions.loc[realized, "data"]).sum().cumsum()

    print(f"Transações: {len(transactions):,} "
          f"({transactions['data'].min():%d/%m/%Y} a {transactions['data'].max():%d/%m/%Y})")
    print(f"  realizadas: {int(realized.sum()):,} | previstas: {int((~realized).sum()):,}")
    for tipo in ("entrada", "saida"):
        total = transactions.loc[realized & (transactions["tipo"] == tipo), "valor"].sum()
        print(f"  total {tipo}s realizadas: R$ {total:,.2f}")
    print(f"  menor saldo acumulado (sem saldo inicial): R$ {cumulative.min():,.2f} em {cumulative.idxmin():%d/%m/%Y}")
    print(f"Orçamento: {len(budget):,} linhas")
    print(f"Arquivos gerados em: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
