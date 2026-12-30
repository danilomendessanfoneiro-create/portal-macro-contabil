import streamlit as st
import pandas as pd
import json
import os
import glob
import plotly.express as px

st.set_page_config(layout="wide", page_title="Portal BI - Macro Contábil")

# ---------------- VISUAL ----------------

colors = {
    "accent": "#38bdf8",
    "custos": "#475569",
    "texto": "white"
}

# ---------------- USUÁRIOS ----------------

usuarios_db = {
    "Danilo": {"senha": "ABCdef123!", "cnpj": "44796416000133", "nome": "Danilo"},
    "Tamara53786": {"senha": "ABCdef123!", "cnpj": "53786069000159", "nome": "Tamara"},
    "Edirsabino": {"senha": "ABCdef123!", "cnpj": "41721197000135", "nome": "Edir Sabino"},
    "GSPrest": {"senha": "ABCdef123!", "cnpj": "31958666000180", "nome": "GS Prest"},
    "HamiltonAdriano": {"senha": "ABCdef123!", "cnpj": "00000000000000", "nome": "Hamilton Adriano"},
    "Paulaes": {"senha": "ABCdef123!", "cnpj": "21805265000137", "nome": "Paula ES"},
    "Solution": {"senha": "ABCdef123!", "cnpj": "22834381000147", "nome": "Solution"},
    "Tptransporte": {"senha": "ABCdef123!", "cnpj": "59001330000144", "nome": "TP Transporte"},
    "Annenery": {"senha": "ABCdef123!", "cnpj": "33763792000105", "nome": "Annenery"}
}

# ---------------- FORMATADORES ----------------

def format_br(valor):
    if valor is None or pd.isna(valor):
        return "R$ 0,00"
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def format_pct(valor):
    if valor is None or pd.isna(valor):
        return "0,00%"
    return f"{valor*100:.2f}%".replace(".", ",")

def comp_br(c):
    return f"{c[4:6]}/{c[:4]}"

# ---------------- LEITOR JSON ROBUSTO ----------------

@st.cache_data(show_spinner=False)
def ler_json_arquivo(file, mtime):
    try:
        with open(file, "r", encoding="utf-8") as f:
            js = json.load(f)

        if isinstance(js, dict):
            res = js.get("result", js)
        elif isinstance(js, list):
            res = js
        else:
            res = []

        data = []
        if isinstance(res, list):
            data.extend(res)
        elif isinstance(res, dict):
            if "documentos" in res:
                data.extend(res["documentos"])
            elif "recibos" in res:
                data.extend(res["recibos"])
            elif "totais" in res:
                data.extend(res["totais"])
            else:
                data.append(res)

        df = pd.DataFrame(data)
        if not df.empty:
            df.columns = [c.split(".")[-1] for c in df.columns]
        return df
    except Exception:
        return pd.DataFrame()

def ler_pasta(path):
    files = glob.glob(path)
    dfs = []
    for f in files:
        mtime = os.path.getmtime(f)
        dfs.append(ler_json_arquivo(f, mtime))
    if dfs:
        return pd.concat(dfs, ignore_index=True)
    return pd.DataFrame()

# ---------------- PROCESSAMENTO ----------------

def carregar_dados(cnpj, comp):
    pasta = "dados_powerbi"

    df_f = ler_pasta(os.path.join(pasta, "notas_detalhe", f"*{cnpj}_{comp}.json"))
    df_d = ler_pasta(os.path.join(pasta, "folha_recibos_totais", f"*{cnpj}_{comp}.json"))
    df_a = ler_pasta(os.path.join(pasta, "resumo_apuracao", f"*{cnpj}_{comp}.json"))
    df_t = ler_pasta(os.path.join(pasta, "totais_faturamento", f"*{cnpj}_{comp}.json"))

    vals = {"fat": 0.0, "ent": 0.0, "fgts": 0.0, "inss": 0.0, "sn": 0.0, "f_liq": 0.0, "f_tot": 0.0}

    if not df_f.empty and "tipoMovimento" in df_f.columns:
        df_f["valorTotal"] = pd.to_numeric(df_f.get("valorTotal", 0), errors="coerce").fillna(0)
        vals["fat"] = float(df_f[df_f["tipoMovimento"].isin(["Prestado", "Saída"])]["valorTotal"].sum())
        vals["ent"] = float(df_f[df_f["tipoMovimento"].isin(["Entrada", "Tomado"])]["valorTotal"].sum())

    if vals["fat"] == 0 and not df_t.empty:
        df_t["valorTotal"] = pd.to_numeric(df_t.get("valorTotal", 0), errors="coerce").fillna(0)
        if "situacao" in df_t.columns:
            df_t = df_t[df_t["situacao"] == "Emitido"]
        if "tipoMovimento" in df_t.columns:
            vals["fat"] = float(df_t[df_t["tipoMovimento"].isin(["Prestado", "Saída"])]["valorTotal"].sum())
            vals["ent"] = float(df_t[df_t["tipoMovimento"].isin(["Entrada", "Tomado"])]["valorTotal"].sum())

    if not df_d.empty:
        vals["f_liq"] = float(pd.to_numeric(df_d.get("totalLiquido", 0), errors="coerce").fillna(0).sum())
        vals["fgts"] = float(pd.to_numeric(df_d.get("valorFGTS", 0), errors="coerce").fillna(0).sum())
        vals["inss"] = float(pd.to_numeric(df_d.get("INSSSegurado", 0), errors="coerce").fillna(0).sum())
        vals["f_tot"] = float(pd.to_numeric(df_d.get("totalProventos", 0), errors="coerce").fillna(0).sum())

    if not df_a.empty:
        try:
            vals["sn"] = float(pd.to_numeric(df_a.get("TOTAL_APURADO", 0), errors="coerce").fillna(0).sum())
        except Exception:
            vals["sn"] = 0.0

    # Resultado agora subtrai o Simples Nacional (sn)
    vals["res"] = vals["fat"] - (vals["ent"] + vals["f_liq"] + vals["inss"] + vals["fgts"] + vals["sn"])
    vals["al_fgts"] = vals["fgts"] / vals["f_tot"] if vals["f_tot"] > 0 else 0
    vals["al_inss"] = vals["inss"] / vals["f_tot"] if vals["f_tot"] > 0 else 0
    vals["al_sn"] = vals["sn"] / vals["fat"] if vals["fat"] > 0 else 0

    return vals, df_f, df_d


def carregar_dados_anuais(cnpj, comps):
    totais = {"fat": 0.0, "ent": 0.0, "fgts": 0.0, "inss": 0.0, "sn": 0.0, "f_liq": 0.0, "f_tot": 0.0, "res": 0.0}
    dfs_f = []
    dfs_d = []
    linhas_mensais = []

    for c in comps:
        v, df_f_m, df_d_m = carregar_dados(cnpj, c)
        for k in ["fat", "ent", "fgts", "inss", "sn", "f_liq", "f_tot", "res"]:
            totais[k] += v[k]

        if not df_f_m.empty:
            dfs_f.append(df_f_m)
        if not df_d_m.empty:
            dfs_d.append(df_d_m)

        linhas_mensais.append({
            "Competência": comp_br(c),
            "Faturamento": v["fat"],
            "Entradas": v["ent"],
            "Folha Líquida": v["f_liq"],
            "FGTS": v["fgts"],
            "INSS": v["inss"],
            "Simples Nacional": v["sn"],
            "Folha Total": v["f_tot"],
            "Resultado": v["res"]
        })

    totais["al_fgts"] = totais["fgts"] / totais["f_tot"] if totais["f_tot"] > 0 else 0
    totais["al_inss"] = totais["inss"] / totais["f_tot"] if totais["f_tot"] > 0 else 0
    totais["al_sn"] = totais["sn"] / totais["fat"] if totais["fat"] > 0 else 0

    df_f_anual = pd.concat(dfs_f, ignore_index=True) if dfs_f else pd.DataFrame()
    df_d_anual = pd.concat(dfs_d, ignore_index=True) if dfs_d else pd.DataFrame()
    df_evolucao = pd.DataFrame(linhas_mensais)

    return totais, df_f_anual, df_d_anual, df_evolucao


# ---------------- LOGIN ----------------

if "auth" not in st.session_state:
    st.session_state.auth = False

if not st.session_state.auth:
    st.title("Portal Macro Contábil")
    user_input = st.text_input("Usuário")
    senha_input = st.text_input("Senha", type="password")

    if st.button("Entrar"):
        if user_input in usuarios_db and usuarios_db[user_input]["senha"] == senha_input:
            st.session_state.auth = True
            st.session_state.user = usuarios_db[user_input]
            st.rerun()
        else:
            st.error("Usuário ou senha inválidos")
    st.stop()

# ---------------- DASHBOARD ----------------

user = st.session_state.user

with st.sidebar:
    st.title("Macro Contábil")
    st.write(f"Bem-vindo **{user['nome']}**")
    comps = ["202601","202602","202603","202604","202605","202606","202607","202608","202609","202610","202611","202612"]
    comp = st.selectbox("Competência (Aba Mensal)", comps, format_func=lambda x: comp_br(x))
    if st.button("Sair"):
        st.session_state.auth = False
        st.rerun()

st.title(user["nome"])

aba_mensal, aba_anual = st.tabs(["📅 Resultado Mensal", "📊 Resultado Anual (2026)"])

# ---------------- ABA 1: MENSAL ----------------
with aba_mensal:
    dados, df_f, df_d = carregar_dados(user["cnpj"], comp)

    st.subheader(f"Análise Contábil Preliminar — {comp_br(comp)}")

    # MÉTRICAS
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Faturamento", format_br(dados["fat"]))
    c2.metric("Entradas", format_br(dados["ent"]))
    c3.metric("Folha Líquida", format_br(dados["f_liq"]))
    c4.metric("Resultado", format_br(dados["res"]))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("FGTS", format_br(dados["fgts"]), format_pct(dados["al_fgts"]))
    c2.metric("INSS", format_br(dados["inss"]), format_pct(dados["al_inss"]))
    c3.metric("Simples Nacional", format_br(dados["sn"]), format_pct(dados["al_sn"]))
    c4.metric("Folha Total", format_br(dados["f_tot"]))

    st.divider()

    # CUSTOS
    st.subheader("Composição de Custos")
    custos = pd.DataFrame({
        "Categoria": ["Compras", "Folha", "Impostos"],
        "Valor": [dados["ent"], dados["f_tot"], dados["sn"]]
    })
    custos["valor_fmt"] = custos["Valor"].apply(format_br)
    fig = px.pie(custos, values="Valor", names="Categoria", hole=0.45)
    fig.update_traces(text=custos["valor_fmt"], textposition="inside")
    fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font_color="white", height=420)
    st.plotly_chart(fig, use_container_width=True, key="pie_mensal")

    st.divider()

    # FORNECEDORES E CLIENTES
    col1, col2 = st.columns([1.3, 1])

    with col1:
        st.subheader("Maiores Fornecedores")
        if not df_f.empty and "tipoMovimento" in df_f.columns:
            df_forn = df_f[df_f["tipoMovimento"].isin(["Entrada", "Tomado"])]
            df_forn = df_forn.sort_values("valorTotal", ascending=False)

            for _, row in df_forn.iterrows():
                fornecedor = row.get("razaoSocialClienteFornecedor", "Fornecedor")
                valor_nf = row.get("valorTotal", 0)
                nf = row.get("numero", "")

                with st.expander(f"📄 NF {nf} | {fornecedor} | {format_br(valor_nf)}"):
                    if "itens" in row and isinstance(row["itens"], list):
                        df_itens = pd.DataFrame(row["itens"])
                        
                        if not df_itens.empty:
                            df_itens.columns = [c.split(".")[-1] for c in df_itens.columns]

                            # --- BUSCA INTELIGENTE DE COLUNAS (ATUALIZADO PARA SERVIÇOS) ---
                            for c_desc in ["descricao", "xProd", "nome", "item", "servico", "descricaoProduto", "descricaoServico", "nomeServico"]:
                                if c_desc in df_itens.columns:
                                    df_itens = df_itens.rename(columns={c_desc: "DESC_FINAL"})
                                    break
                            
                            for c_qtd in ["quantidade", "qCom", "qtd", "unidades"]:
                                if c_qtd in df_itens.columns:
                                    df_itens = df_itens.rename(columns={c_qtd: "QTD_FINAL"})
                                    break

                            for c_uni in ["valorUnitario", "vUnCom", "precoUnitario", "valor_unitario"]:
                                if c_uni in df_itens.columns:
                                    df_itens = df_itens.rename(columns={c_uni: "VLR_UNIT_FINAL"})
                                    break

                            for c_tot in ["valorTotal", "vProd", "valor_total", "totalItem", "valorItem"]:
                                if c_tot in df_itens.columns:
                                    df_itens = df_itens.rename(columns={c_tot: "VLR_TOT_FINAL"})
                                    break

                            mapeamento = {
                                "DESC_FINAL": "Descrição",
                                "QTD_FINAL": "Qtd",
                                "VLR_UNIT_FINAL": "Vlr. Unitário",
                                "VLR_TOT_FINAL": "Vlr. Total"
                            }

                            cols_finais = [c for c in mapeamento.keys() if c in df_itens.columns]
                            df_exibir = df_itens[cols_finais].copy()
                            df_exibir.rename(columns=mapeamento, inplace=True)

                            st.dataframe(df_exibir, use_container_width=True, hide_index=True)
                        else:
                            st.info("Itens não detalhados nesta nota.")

    with col2:
        st.subheader("Maiores Clientes")
        if not df_f.empty and "razaoSocialClienteFornecedor" in df_f.columns:
            df_cli = df_f[df_f["tipoMovimento"].isin(["Prestado", "Saída"])]
            top_cli = df_cli.groupby("razaoSocialClienteFornecedor")["valorTotal"].sum().reset_index()
            top_cli = top_cli.sort_values("valorTotal").tail(8)

            fig = px.bar(top_cli, x="valorTotal", y="razaoSocialClienteFornecedor", orientation="h",
                         text=top_cli["valorTotal"].apply(format_br), color_discrete_sequence=[colors["accent"]])
            fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font_color="white", height=400)
            st.plotly_chart(fig, use_container_width=True, key="bar_cli_mensal")

    st.divider()

    # FOLHA
    st.subheader("Folha de Pagamento")
    if not df_d.empty:
        nome_col = "nome" if "nome" in df_d.columns else "nomeTrabalhador"
        cols_folha = [nome_col, "tipoRecibo", "totalProventos", "totalLiquido"]
        cols_existentes = [c for c in cols_folha if c in df_d.columns]
        df_view = df_d[cols_existentes].copy()
        
        mapeamento_folha = {
            nome_col: "Nome",
            "tipoRecibo": "Função/Recibo",
            "totalProventos": "Salário Bruto",
            "totalLiquido": "Salário Líquido"
        }
        df_view.rename(columns=mapeamento_folha, inplace=True)

        st.dataframe(
            df_view.style.format({
                "Salário Bruto": format_br,
                "Salário Líquido": format_br
            }),
            use_container_width=True,
            hide_index=True
        )

# ---------------- ABA 2: ANUAL ----------------
with aba_anual:
    dados_anual, df_f_anual, df_d_anual, df_evolucao = carregar_dados_anuais(user["cnpj"], comps)

    st.subheader("Consolidado Anual — 2026")

    # MÉTRICAS ANUAIS
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Faturamento Anual", format_br(dados_anual["fat"]))
    c2.metric("Entradas Anuais", format_br(dados_anual["ent"]))
    c3.metric("Folha Líquida Anual", format_br(dados_anual["f_liq"]))
    c4.metric("Resultado Anual", format_br(dados_anual["res"]))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("FGTS Anual", format_br(dados_anual["fgts"]), format_pct(dados_anual["al_fgts"]))
    c2.metric("INSS Anual", format_br(dados_anual["inss"]), format_pct(dados_anual["al_inss"]))
    c3.metric("Simples Nacional Anual", format_br(dados_anual["sn"]), format_pct(dados_anual["al_sn"]))
    c4.metric("Folha Total Anual", format_br(dados_anual["f_tot"]))

    st.divider()

    # EVOLUÇÃO MENSAL
    st.subheader("Evolução Mensal (Faturamento x Resultado)")
    df_ev_plot = df_evolucao[(df_evolucao["Faturamento"] > 0) | (df_evolucao["Entradas"] > 0) | (df_evolucao["Folha Total"] > 0) | (df_evolucao["Simples Nacional"] > 0)]
    if not df_ev_plot.empty:
        fig_ev = px.bar(
            df_ev_plot,
            x="Competência",
            y=["Faturamento", "Resultado"],
            barmode="group",
            color_discrete_map={"Faturamento": colors["accent"], "Resultado": "#10b981"}
        )
        fig_ev.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font_color="white", height=400)
        st.plotly_chart(fig_ev, use_container_width=True, key="bar_ev_anual")

        with st.expander("📋 Ver Tabela Consolidada Mês a Mês"):
            st.dataframe(
                df_evolucao.style.format({
                    "Faturamento": format_br,
                    "Entradas": format_br,
                    "Folha Líquida": format_br,
                    "FGTS": format_br,
                    "INSS": format_br,
                    "Simples Nacional": format_br,
                    "Folha Total": format_br,
                    "Resultado": format_br
                }),
                use_container_width=True,
                hide_index=True
            )
    else:
        st.info("Ainda não há dados carregados para os meses de 2026.")

    st.divider()

    # COMPOSIÇÃO DE CUSTOS ANUAL
    st.subheader("Composição de Custos Anual")
    custos_anual = pd.DataFrame({
        "Categoria": ["Compras", "Folha", "Impostos"],
        "Valor": [dados_anual["ent"], dados_anual["f_tot"], dados_anual["sn"]]
    })
    custos_anual["valor_fmt"] = custos_anual["Valor"].apply(format_br)
    fig_pie_anual = px.pie(custos_anual, values="Valor", names="Categoria", hole=0.45)
    fig_pie_anual.update_traces(text=custos_anual["valor_fmt"], textposition="inside")
    fig_pie_anual.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font_color="white", height=420)
    st.plotly_chart(fig_pie_anual, use_container_width=True, key="pie_anual")

    st.divider()

    # MAIORES FORNECEDORES E CLIENTES NO ANO
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Maiores Fornecedores no Ano")
        if not df_f_anual.empty and "razaoSocialClienteFornecedor" in df_f_anual.columns and "tipoMovimento" in df_f_anual.columns:
            df_forn_anual = df_f_anual[df_f_anual["tipoMovimento"].isin(["Entrada", "Tomado"])]
            top_forn_anual = df_forn_anual.groupby("razaoSocialClienteFornecedor")["valorTotal"].sum().reset_index()
            top_forn_anual = top_forn_anual.sort_values("valorTotal").tail(10)

            fig_forn_a = px.bar(
                top_forn_anual, x="valorTotal", y="razaoSocialClienteFornecedor", orientation="h",
                text=top_forn_anual["valorTotal"].apply(format_br), color_discrete_sequence=[colors["custos"]]
            )
            fig_forn_a.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font_color="white", height=400)
            st.plotly_chart(fig_forn_a, use_container_width=True, key="bar_forn_anual")

    with col2:
        st.subheader("Maiores Clientes no Ano")
        if not df_f_anual.empty and "razaoSocialClienteFornecedor" in df_f_anual.columns and "tipoMovimento" in df_f_anual.columns:
            df_cli_anual = df_f_anual[df_f_anual["tipoMovimento"].isin(["Prestado", "Saída"])]
            top_cli_anual = df_cli_anual.groupby("razaoSocialClienteFornecedor")["valorTotal"].sum().reset_index()
            top_cli_anual = top_cli_anual.sort_values("valorTotal").tail(10)

            fig_cli_a = px.bar(
                top_cli_anual, x="valorTotal", y="razaoSocialClienteFornecedor", orientation="h",
                text=top_cli_anual["valorTotal"].apply(format_br), color_discrete_sequence=[colors["accent"]]
            )
            fig_cli_a.update_layout(plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)", font_color="white", height=400)
            st.plotly_chart(fig_cli_a, use_container_width=True, key="bar_cli_anual")
