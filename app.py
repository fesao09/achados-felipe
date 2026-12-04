# -*- coding: utf-8 -*-
"""
Achados do Felipe - Dashboard Oficial (app.py)
Autor: Felipe de Oliveira Gonçalves (@achadosfelipe01)
Persistência em Nuvem via GitHub API + Controle por Canal + Estúdio de Vídeo Híbrido
"""

import base64
import io
import json
import os
import re
import tempfile
import pandas as pd
import streamlit as st

try:
  import requests
except Exception:
  requests = None

# Dependências opcionais para o Estúdio de Vídeo Local (custo zero)
PIL_DISPONIVEL = False
try:
  from PIL import Image, ImageDraw, ImageFont, ImageOps

  PIL_DISPONIVEL = True
except Exception:
  pass

MOVIEPY_DISPONIVEL = False
try:
  import numpy as np

  try:
    from moviepy import VideoClip
  except Exception:
    from moviepy.editor import VideoClip
  MOVIEPY_DISPONIVEL = True
except Exception:
  pass


# --- CONFIGURAÇÃO DA PÁGINA E CSS ---
st.set_page_config(
    page_title="Achados do Felipe",
    page_icon="🔎",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .main { background-color: #121212; color: #ffffff; }
    h1, h2, h3 { color: #FF4500 !important; }
    
    .stButton>button { 
        background: linear-gradient(90deg, #FF7F50 0%, #FF4500 100%) !important; 
        color: white !important; 
        border: none !important; 
        border-radius: 8px !important; 
        font-weight: bold; 
    }
    .stButton>button:hover { opacity: 0.8 !important; }
    
    .card { background-color: #282828; padding: 15px; border-radius: 12px; margin-bottom: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); border-left: 5px solid #FF4500; }
    [data-testid="collapsedControl"] { display: none; }
    
    .banner-container {
        display: flex;
        flex-direction: column;
        justify-content: center;
        align-items: center;
        width: 100%;
        text-align: center;
        margin-bottom: 10px;
    }
    .banner-container img {
        max-width: 500px !important;
        width: 100% !important;
        border-radius: 10px;
        height: auto !important;
    }
    .app-title {
        font-size: 28px;
        font-weight: bold;
        color: #FF4500;
        margin-top: 10px;
        margin-bottom: 0px;
    }
    .app-subtitle {
        color: #FF7F50;
        font-size: 14px;
        margin-top: -5px;
    }
    </style>
""",
    unsafe_allow_html=True,
)

# --- PERSISTÊNCIA EM NUVEM (GITHUB API) ---
GITHUB_TOKEN = st.secrets.get("GITHUB_TOKEN", "").strip()
GITHUB_REPO = st.secrets.get("GITHUB_REPO", "").strip()
GITHUB_BRANCH = st.secrets.get("GITHUB_BRANCH", "main").strip()
DB_JSON_FILE = "banco_achados.json"
CEREBRO_FILE = "cerebro_v3.json"

NUVEM_ATIVA = bool(GITHUB_TOKEN and GITHUB_REPO and requests is not None)


def _github_headers():
  return {
      "Authorization": f"token {GITHUB_TOKEN}",
      "Accept": "application/vnd.github.v3+json",
  }


def ler_json_nuvem(caminho_arquivo, padrao):
  """Lê JSON diretamente do GitHub (se configurado) ou fallback local."""
  if NUVEM_ATIVA:
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{caminho_arquivo}?ref={GITHUB_BRANCH}"
    try:
      resp = requests.get(url, headers=_github_headers(), timeout=8)
      if resp.status_code == 200:
        conteudo_b64 = resp.json().get("content", "")
        texto = base64.b64decode(conteudo_b64).decode("utf-8")
        dados = json.loads(texto)
        with open(caminho_arquivo, "w", encoding="utf-8") as f:
          json.dump(dados, f, indent=2, ensure_ascii=False)
        return dados
    except Exception:
      pass

  if os.path.exists(caminho_arquivo):
    try:
      with open(caminho_arquivo, "r", encoding="utf-8") as f:
        return json.load(f)
    except Exception:
      pass
  return padrao


def salvar_json_nuvem(caminho_arquivo, dados, mensagem_commit="Sync dados app"):
  """Salva localmente e faz commit automático no GitHub."""
  with open(caminho_arquivo, "w", encoding="utf-8") as f:
    json.dump(dados, f, indent=2, ensure_ascii=False)

  if not NUVEM_ATIVA:
    return False

  url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{caminho_arquivo}"
  try:
    sha = None
    get_resp = requests.get(
        f"{url}?ref={GITHUB_BRANCH}", headers=_github_headers(), timeout=8
    )
    if get_resp.status_code == 200:
      sha = get_resp.json().get("sha")

    conteudo_str = json.dumps(dados, indent=2, ensure_ascii=False)
    conteudo_b64 = base64.b64encode(conteudo_str.encode("utf-8")).decode("utf-8")

    payload = {
        "message": mensagem_commit,
        "content": conteudo_b64,
        "branch": GITHUB_BRANCH,
    }
    if sha:
      payload["sha"] = sha

    put_resp = requests.put(
        url, headers=_github_headers(), json=payload, timeout=10
    )
    return put_resp.status_code in (200, 201)
  except Exception:
    return False


def carregar_banco(forcar_nuvem=False):
  padrao = {"produtos": [], "conteudos": []}
  if "db_cache" not in st.session_state or forcar_nuvem:
    dados = ler_json_nuvem(DB_JSON_FILE, padrao)
    if "produtos" not in dados:
      dados["produtos"] = []
    if "conteudos" not in dados:
      dados["conteudos"] = []
    st.session_state["db_cache"] = dados
  return st.session_state["db_cache"]


def salvar_banco(dados, msg="Atualiza banco_achados.json"):
  st.session_state["db_cache"] = dados
  ok = salvar_json_nuvem(DB_JSON_FILE, dados, mensagem_commit=msg)
  if NUVEM_ATIVA and not ok:
    st.warning("⚠️ Salvo localmente, mas falhou ao sincronizar com o GitHub.")


def carregar_cerebro(forcar_nuvem=False):
  padrao = {
      "configuracao_geral": {
          "versao": "27.0",
          "objetivo": (
              "Matriz de inteligência de conteúdo contextual, controle por canal"
              " e estúdio híbrido"
          ),
      },
      "categorias_e_regras": {
          "Utilidades para Casa": {
              "tags_obrigatorias": [
                  "#achados",
                  "#utilidadesdomesticas",
                  "#casa",
              ],
          }
      },
  }
  if "cerebro_cache" not in st.session_state or forcar_nuvem:
    dados = ler_json_nuvem(CEREBRO_FILE, padrao)
    if "categorias_e_regras" not in dados:
      dados["categorias_e_regras"] = padrao["categorias_e_regras"]
    st.session_state["cerebro_cache"] = dados
  return st.session_state["cerebro_cache"]


def salvar_cerebro(dados):
  st.session_state["cerebro_cache"] = dados
  salvar_json_nuvem(
      CEREBRO_FILE, dados, mensagem_commit="Atualiza cerebro_v3.json"
  )


# --- CABEÇALHO ---
st.markdown('<div class="banner-container">', unsafe_allow_html=True)
try:
  if os.path.exists("banner.jpg"):
    st.image("banner.jpg")
  elif os.path.exists("banner.png"):
    st.image("banner.png")
except Exception:
  pass

st.markdown(
    '<p class="app-title">🔎 Central Achados do Felipe</p>',
    unsafe_allow_html=True,
)
st.markdown(
    '<p class="app-subtitle">Sua Máquina de Conteúdo e Automação Híbrida</p>',
    unsafe_allow_html=True,
)
st.markdown("</div>", unsafe_allow_html=True)

col_status, col_sync = st.columns([4, 1])
with col_status:
  if NUVEM_ATIVA:
    st.caption(
        f"☁️ Banco persistente conectado ao GitHub (`{GITHUB_REPO}`) — seus"
        " dados não somem na hibernação."
    )
  else:
    st.caption(
        "⚠️ Modo local ativo: configure `GITHUB_TOKEN` e `GITHUB_REPO` nos"
        " Secrets para não perder dados na hibernação."
    )
with col_sync:
  if NUVEM_ATIVA and st.button("🔄 Recarregar Nuvem"):
    carregar_banco(forcar_nuvem=True)
    carregar_cerebro(forcar_nuvem=True)
    st.rerun()

st.markdown("---")

menu = st.radio(
    "Navegação Rápida",
    [
        "🎬 Gerar",
        "📋 Pendentes",
        "🎥 Estúdio Mídia",
        "📦 Catálogo",
        "🧠 Treinamento",
        "🧬 Auto-Evolução",
        "📊 Dashboard",
    ],
    horizontal=True,
)
st.markdown("---")


# --- CONFIGURAÇÃO DA IA (GEMINI) ---
IA_DISPONIVEL = False
client = None
try:
  from google import genai

  api_key = st.secrets.get("GEMINI_API_KEY", "")
  if api_key:
    client = genai.Client(api_key=api_key.strip())
    IA_DISPONIVEL = True
except Exception:
  pass


# --- DETECTOR DE PLATAFORMA POR LINK ---
def detectar_plataforma(url):
  u = (url or "").lower()
  if "tiktok.com" in u:
    return "TikTok Shop"
  if "shopee.com" in u:
    return "Shopee"
  if "mercadolivre.com" in u or "meli.la" in u:
    return "Mercado Livre"
  if "amazon.com" in u or "amzn.to" in u:
    return "Amazon"
  return "Loja Oficial"


# --- LEITURA RÁPIDA DE TÍTULO VIA LINK ---
def tentar_extrair_titulo_por_url(url):
  if not url or not url.startswith("http") or requests is None:
    return ""
  try:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        )
    }
    resp = requests.get(url, headers=headers, timeout=5, allow_redirects=True)
    if resp.status_code == 200 and resp.text:
      html = resp.text
      og_match = re.search(
          r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
          html,
          flags=re.IGNORECASE,
      )
      if og_match:
        titulo = og_match.group(1).strip()
        if titulo and titulo.lower() not in [
            "tiktok",
            "make your day",
            "shopee brasil",
        ]:
          return titulo

      title_match = re.search(
          r"<title[^>]*>([^<]+)</title>", html, flags=re.IGNORECASE
      )
      if title_match:
        titulo = title_match.group(1).strip()
        titulo = re.sub(r"\s*\|\s*TikTok.*$", "", titulo, flags=re.IGNORECASE)
        if titulo and titulo.lower() not in ["tiktok", "make your day"]:
          return titulo
  except Exception:
    pass
  return ""


# --- AJUSTES DE PROMPT DE VÍDEO (PT-BR + SEM ALUCINAÇÃO DE PELÍCULA) ---
REGRA_PTBR_VIDEO = (
    "Any on-screen text, labels, UI elements, or spoken narration/voiceover"
    " must be strictly in natural Brazilian Portuguese (pt-BR)."
)


def finalizar_prompt_video(prompt_bruto):
  """Evita alucinação de película em tampas/traseiras e garante pt-BR em falas/textos."""
  p = (prompt_bruto or "").strip()
  p = re.sub(
      r",?\s*peeling off (the )?protective film",
      "",
      p,
      flags=re.IGNORECASE,
  )
  if "brazilian portuguese" not in p.lower() and "pt-br" not in p.lower():
    p = p.rstrip(".") + ". " + REGRA_PTBR_VIDEO
  return p


def traduzir_prompt_para_ptbr(prompt_en):
  """Gera tradução clara do prompt em inglês para português do Brasil."""
  p_en = (prompt_en or "").strip()
  if not p_en:
    return ""
  if IA_DISPONIVEL:
    for modelo_nome in ["gemini-2.5-flash", "gemini-2.0-flash"]:
      try:
        res = client.models.generate_content(
            model=modelo_nome,
            contents=(
                "Traduza o prompt de vídeo abaixo para um português do Brasil"
                " natural e direto, mantendo os termos técnicos de câmera"
                " ou cenas de forma clara para o criador entender o que vai"
                " acontecer no vídeo. Responda APENAS com a tradução:\n\n"
                + p_en
            ),
        ).text.strip()
        if res:
          return res
      except Exception:
        continue
  return (
      "Tradução resumida (modo offline): Vídeo vertical 9:16 com estética"
      " UGC realista, foco no uso/movimento contínuo do produto no dia a"
      " dia, sem película falsa ou giro indevido, e com textos/narração em"
      " português do Brasil (pt-BR)."
  )


def refazer_prompt_com_ajuste(
    prompt_atual, traducao_atual, instrucao_ajuste, nome_longo
):
  """Refaz o prompt em inglês e a tradução em pt-BR aplicando o ajuste pedido pelo usuário."""
  ajuste = (instrucao_ajuste or "").strip()
  if not ajuste:
    return prompt_atual, traducao_atual
  if IA_DISPONIVEL:
    for modelo_nome in ["gemini-2.5-flash", "gemini-2.0-flash"]:
      try:
        res = client.models.generate_content(
            model=modelo_nome,
            contents=f"""Você é um diretor de cena especialista em prompts de vídeo UGC (9:16).
Produto: {nome_longo}
Prompt atual em inglês:
{prompt_atual}

Ajuste solicitado pelo criador:
{ajuste}

Regras:
- Mantenha o prompt final em inglês, claro e pronto para geradores de vídeo (como Google Flow).
- Nunca inclua "peeling off protective film" nem tela em tampa traseira.
- Garanta movimento contínuo e natural (nunca slide estático).
- Garanta no final: "Any on-screen text, labels, UI elements, or spoken narration/voiceover must be strictly in Brazilian Portuguese (pt-BR)."
- Em seguida, forneça a tradução completa e natural em Português do Brasil.

Responda EXATAMENTE neste formato:
PROMPT_EN: ...
TRADUCAO_PT: ...""",
        ).text
        p_en = prompt_atual
        t_pt = traducao_atual
        modo = None
        for linha in res.split("\n"):
          s = linha.strip()
          if s.upper().startswith("PROMPT_EN:"):
            modo = "en"
            p_en = s.split(":", 1)[1].strip()
          elif s.upper().startswith("TRADUCAO_PT:"):
            modo = "pt"
            t_pt = s.split(":", 1)[1].strip()
          elif modo == "en" and s:
            p_en += " " + s
          elif modo == "pt" and s:
            t_pt += " " + s
        p_en_limpo = finalizar_prompt_video(p_en)
        return p_en_limpo, t_pt
      except Exception:
        continue

  p_fallback = finalizar_prompt_video(
      f"{prompt_atual} Adjustment requested: {ajuste}."
  )
  t_fallback = traduzir_prompt_para_ptbr(p_fallback)
  return p_fallback, t_fallback


# --- MONTADOR DE LEGENDA SHOPEE VÍDEO (<= 150 CHARS, SEM LINK, COM HASHTAGS) ---
def montar_legenda_shopee_video(nome_curto, beneficio_curto, tags_lista):
  """
  Monta legenda curta e chamativa para Shopee Vídeo (sem URL, pois o produto já vai no vídeo)
  com hashtags relevantes até no máximo 150 caracteres.
  """
  limite = 150
  tags_padrao = [
      "#achadosshopee",
      "#shopeebrasil",
      "#achadinhos",
      "#ofertas",
      "#dicasdecompras",
  ]
  tags_unicas = []
  for t in tags_lista + tags_padrao:
    t_limpa = t.strip()
    if t_limpa.startswith("#") and t_limpa.lower() not in [
        x.lower() for x in tags_unicas
    ]:
      tags_unicas.append(t_limpa)

  base_texto = (
      f"{beneficio_curto.strip()} 👇"
      if beneficio_curto
      else f"Olha esse {nome_curto} na sacolinha 👇"
  )
  if len(base_texto) > 110:
    base_texto = f"{nome_curto[:45].strip()} na sacolinha 👇"

  texto_final = base_texto
  for tag in tags_unicas:
    candidato = f"{texto_final} {tag}"
    if len(candidato) <= limite:
      texto_final = candidato
    else:
      break

  return texto_final[:limite].strip()


# --- EXTRATOR DE ATRIBUTOS E CONTEXTO POR TIPO DE PRODUTO ---
def limpar_e_extrair_shopee(texto_bruto, titulo_manual=""):
  link_puro = ""
  for p in texto_bruto.split():
    if p.startswith("http"):
      link_puro = p.rstrip(".,;)")
      break

  nome_puro = texto_bruto
  if "Dê uma olhada em " in nome_puro:
    nome_puro = nome_puro.split("Dê uma olhada em ")[1]
  if " por R$" in nome_puro:
    nome_puro = nome_puro.split(" por R$")[0]
  nome_puro = (
      nome_puro.replace("Compre na Shopee agora!", "")
      .replace(link_puro, "")
      .strip()
  )

  if titulo_manual and titulo_manual.strip():
    nome_puro = titulo_manual.strip()
  elif (not nome_puro or nome_puro.startswith("http")) and link_puro:
    titulo_auto = tentar_extrair_titulo_por_url(link_puro)
    if titulo_auto:
      nome_puro = titulo_auto
    else:
      nome_puro = "Achado do Link (Ajuste o título se quiser)"

  if not link_puro:
    link_puro = texto_bruto.strip()

  t_lower = nome_puro.lower()

  if any(
      k in t_lower
      for k in [
          "tênis",
          "tenis",
          "fila",
          "olympikus",
          "sneaker",
          "calçado",
          "calcado",
          "camiseta",
          "camisa",
          "calça",
          "calca",
          "jaqueta",
          "moletom",
          "vestuário",
          "vestuario",
          "roupa",
          "short",
      ]
  ):
    angulo_copy = "conforto, leveza e uso real na rotina"
    frase_destaque = (
        "Leveza e caimento prático para encarar a rotina, treino ou caminhada."
    )
    beneficio_curto = "Leve, confortável e fácil de encaixar na rotina"
    insight_formato = (
        "🎬 FORMATO IDEAL: VÍDEO VIRAL DE EXPERIMENTAÇÃO (Uso real em"
        " movimento, mantendo 100% da aparência original)."
    )
    prompt_base_ia = (
        "Vertical 9:16 UGC video for TikTok showing a person wearing the exact"
        f" {nome_puro[:45]} from the reference while walking naturally on a"
        " clean sidewalk and stepping into daily routine on a bright morning."
        " Keep the exact product design, colors, stitching, logos, and shape"
        " identical with zero alteration. Smooth natural camera tracking,"
        " realistic daylight, authentic everyday lifestyle vibe, crisp focus,"
        " no misleading claims. "
        + REGRA_PTBR_VIDEO
    )
    aviso_seguranca = (
        "Vestuário/Calçado: focar em experimentação real no dia a dia,"
        " conforto na rotina e fidelidade visual do item, sem promessas"
        " médicas."
    )
  elif any(
      k in t_lower
      for k in [
          "principia",
          "sérum",
          "serum",
          "ácido",
          "acido",
          "niacinamida",
          "retinol",
          "protetor solar",
          "pele",
          "skincare",
          "creamy",
          "cerave",
      ]
  ):
    angulo_copy = "textura leve, absorção rápida e rotina prática"
    frase_destaque = (
        "Textura leve que absorve rápido e encaixa fácil na rotina diária de"
        " cuidados com a pele."
    )
    beneficio_curto = "Textura leve que absorve rápido na rotina"
    insight_formato = (
        "📸 FORMATO IDEAL: VÍDEO DE ROTINA OU CARROSSEL (Textura e aplicação"
        " real, sem promessas clínicas)."
    )
    prompt_base_ia = (
        f"Vertical 9:16 UGC product video of {nome_puro[:45]} on a clean"
        " minimalist bathroom counter, soft natural morning light,"
        " authentic texture close-up, calm daily skincare routine aesthetic,"
        " keeping packaging identical, no medical claims. "
        + REGRA_PTBR_VIDEO
    )
    aviso_seguranca = (
        "Skincare/Dermocosmético: PROIBIDO prometer cura, tratamento de"
        " acne/manchas ou efeito clínico garantido para evitar violação no"
        " TikTok."
    )
  elif any(
      k in t_lower
      for k in [
          "macbook",
          "notebook",
          "laptop",
          "controle",
          "xbox",
          "playstation",
          "joystick",
          "gamer",
          "console",
      ]
  ):
    angulo_copy = "pegada firme, resposta rápida e uso fluido no dia a dia"
    frase_destaque = (
        "Resposta rápida, acabamento caprichado e praticidade real no uso"
        " diário."
    )
    beneficio_curto = "Prático, rápido e pronto pro uso diário"
    insight_formato = (
        "🎬 FORMATO IDEAL: DOIS CORTES LIMPOS (1º traseira/uso no teclado,"
        " 2º visão parcial da tela, sem giro mágico nem película)."
    )
    prompt_base_ia = (
        "Vertical 9:16 UGC style video, natural daylight, captured on a"
        " smartphone camera. Two clean cuts in a modern workspace: first cut"
        f" shows the sleek back lid and profile of {nome_puro[:35]} on a"
        " desk with a person seated calmly behind it and hands on the"
        " keyboard; second cut transitions smoothly to an angle showing part"
        " of the front screen in use with the person looking directly at the"
        " device screen the entire time, never looking away to the side."
        " Keep the exact appearance, colors, and proportions faithful to the"
        " reference, with no peeling film and no screen on the back lid. "
        + REGRA_PTBR_VIDEO
    )
    aviso_seguranca = (
        "Games/Eletrônicos: destacar ergonomia, compatibilidade e uso real sem"
        " exageros."
    )
  elif any(
      k in t_lower
      for k in [
          "shampoo",
          "condicionador",
          "cabelo",
          "infantil",
          "salon line",
          "litro",
      ]
  ):
    angulo_copy = "bom rendimento e praticidade na rotina de cuidados"
    frase_destaque = (
        "Embalagem de 1 litro com bom rendimento para a rotina de cuidados"
        " capilares."
    )
    beneficio_curto = "Rendimento alto e praticidade no dia a dia"
    insight_formato = (
        "🎬 FORMATO IDEAL: VÍDEO DE ECONOMIA E ESCALA (Mostrar o tamanho real"
        " dos frascos de 1L)."
    )
    prompt_base_ia = (
        f"Vertical 9:16 UGC video showing {nome_puro[:45]} in a bright modern"
        " bathroom, natural lighting, emphasizing the large 1L bottle size and"
        " clean packaging identical to reference, authentic everyday"
        " aesthetic. "
        + REGRA_PTBR_VIDEO
    )
    aviso_seguranca = (
        "Cabelos: destacar rendimento, tamanho e cuidado diário sem promessas"
        " milagrosas."
    )
  elif any(
      k in t_lower for k in ["trento", "chocolate", "wafer", "doce", "snack"]
  ):
    angulo_copy = "textura, sabor e pausa gostosa no dia a dia"
    frase_destaque = (
        "Crocância na medida certa e recheio cremoso para acompanhar a pausa"
        " do café."
    )
    beneficio_curto = "Crocante e cremoso na medida certa"
    insight_formato = (
        "📸 FORMATO IDEAL: VÍDEO CURTO DE PAUSA (Close na textura e consumo"
        " real)."
    )
    prompt_base_ia = (
        f"Vertical 9:16 close-up lifestyle video of {nome_puro[:45]} next to a"
        " cup of coffee on a clean table, soft natural side lighting, crisp"
        " macro texture, keeping exact packaging design unchanged. "
        + REGRA_PTBR_VIDEO
    )
    aviso_seguranca = "Alimentos: foco em sabor, crocância e momento de consumo."
  else:
    angulo_copy = "utilidade prática e solução rápida na rotina"
    frase_destaque = (
        "Solução prática que resolve um perrengue real do dia a dia com"
        " facilidade."
    )
    beneficio_curto = "Resolve na prática e facilita a rotina"
    insight_formato = (
        "🎬 FORMATO IDEAL: VÍDEO DE DEMONSTRAÇÃO PRÁTICA (Mostrar o produto"
        " resolvendo o problema na prática)."
    )
    prompt_base_ia = (
        f"Vertical 9:16 UGC lifestyle video showing {nome_puro[:45]} in real"
        " everyday use, natural daylight, clean home environment, keeping"
        " exact product appearance unchanged, authentic handheld camera feel. "
        + REGRA_PTBR_VIDEO
    )
    aviso_seguranca = (
        "Geral: copy direta, sem clichês vazios e fiel ao que o produto"
        " realmente entrega."
    )

  palavras = nome_puro.split()
  nome_curto = " ".join(palavras[:6]).rstrip(",-:")
  if not nome_curto:
    nome_curto = "Achado Imperdível"
    nome_puro = "Produto"

  return (
      nome_puro,
      nome_curto,
      link_puro,
      frase_destaque,
      insight_formato,
      prompt_base_ia,
      aviso_seguranca,
      angulo_copy,
      beneficio_curto,
  )


def gerar_textos_hibridos(
    nome_curto,
    nome_longo,
    link,
    categoria,
    destaque,
    insight,
    prompt_fallback_ia,
    aviso_seguranca="",
    angulo_copy="",
    beneficio_curto="",
    estilo_video="Automático (IA decide conforme o produto)",
    usar_ia_forcado=False,
):
  plataforma = detectar_plataforma(link)
  cerebro = carregar_cerebro()
  categorias_dict = cerebro.get("categorias_e_regras", {})
  cat_data = categorias_dict.get(categoria, {})

  raw_tags = cat_data.get("tags_obrigatorias", [])
  if plataforma == "TikTok Shop":
    tags_filtradas = [t for t in raw_tags if "shopee" not in t.lower()]
    base_tags = ["#achadostiktok", "#tiktokshopbrasil", "#achados"]
    cta_tiktok = "na sacolinha laranja aqui embaixo"
    cta_insta = "no link da bio (direto no TikTok Shop)"
  elif plataforma == "Shopee":
    tags_filtradas = [t for t in raw_tags if "tiktok" not in t.lower()]
    base_tags = ["#achadosshopee", "#shopeebrasil", "#achados"]
    cta_tiktok = "no link da bio / sacolinha"
    cta_insta = "no link da bio (oferta na Shopee)"
  else:
    tags_filtradas = raw_tags
    base_tags = ["#achados", "#dicasdecompras", "#achadinhos"]
    cta_tiktok = "no link da bio / sacolinha"
    cta_insta = "no link da bio"

  tags_finais = []
  for t in base_tags + tags_filtradas:
    if t.lower() not in [x.lower() for x in tags_finais]:
      tags_finais.append(t)
  tags = " ".join(tags_finais[:5])

  diretriz_estilo_video = (
      "Avalie se o produto pede formato curto direto (7–10s) ou estrutura com"
      " mais cenas/cortes (para montagem de ~15s quando aplicável, como"
      " notebooks/eletrônicos/kits)."
  )
  if "Avatar" in estilo_video:
    diretriz_estilo_video = (
        "Crie a cena com um apresentador/avatar brasileiro natural falando"
        " para a câmera em pt-BR e demonstrando o produto em uso real."
    )
  elif "Movimento" in estilo_video:
    diretriz_estilo_video = (
        "Foque 100% no produto em movimento contínuo (smooth dynamic camera"
        " push-in, macro close-up on details and textures, realistic lighting),"
        " sem pessoa falando e SEM parecer slide estático (para evitar"
        " restrição do TikTok)."
    )
  elif "Multi-Cenas" in estilo_video:
    diretriz_estilo_video = (
        "Estruture em 2 a 3 cortes limpos (Two/Three clean cuts: tomada geral,"
        " detalhe/uso prático e fechamento) para montagem de vídeo mais"
        " completo (~15s)."
    )

  erro_ia_detalhe = ""
  if usar_ia_forcado and IA_DISPONIVEL:
    prompt = f"""Você é o estrategista sênior de conteúdo do canal "Achados do Felipe" (Felipe de Oliveira Gonçalves).
Seu estilo de escrita é idêntico ao de um criador experiente conversando direto com o seguidor: afiado, direto ao ponto, focado em utilidade prática, quebra de objeção e naturalidade.

PROIBIÇÕES E REGRAS:
1. NUNCA mencione "Shopee" se a PLATAFORMA DE ORIGEM for "{plataforma}" (se for TikTok Shop, trate 100% como achado do TikTok Shop / sacolinha laranja; só fale Shopee se a plataforma for Shopee).
2. NÃO repita muletas de preço como "sem gastar uma fortuna" ou "custo-benefício" quando não fizer sentido para o item; foque em {angulo_copy} e só cite preço/economia quando combinar de verdade com o produto.
3. PROIBIDO usar frases bobas ou clichês robóticos como: "Olha o que achei para facilitar", "Sabe aquele produto que vale cada centavo?", "Design funcional e excelente acabamento", "Produto imperdível", "Vibe", "Stans".
4. ANTI-VIOLAÇÃO TIKTOK: Nunca faça promessas médicas, de cura, tratamento clínico ou resultados garantidos/milagrosos. Respeite: {aviso_seguranca}

DADOS DO PRODUTO:
- Produto: '{nome_longo}'
- Plataforma de Origem: {plataforma}
- Link: {link}
- Categoria / Pasta: {categoria}
- Tags permitidas: {tags}
- Diretriz de Estilo de Vídeo: {diretriz_estilo_video}

COMO ESTRUTURAR A COPY:
- Gancho (0-3s): Ataque uma situação real da rotina ou mostre o benefício principal do produto de forma direta.
- Corpo: Explique em linguagem falada e natural por que esse item específico funciona na prática sem parecer texto de catálogo.
- CTA: Chamada clara para {cta_tiktok} (TikTok) ou {cta_insta} (Instagram).

GERE OS 9 CAMPOS ABAIXO:
1. TIK_TITULO: Gancho viral curto para abrir o vídeo no TikTok/Reels (máximo 55 caracteres).
2. TIK_LEGENDA: Legenda estilo criador real para TikTok, chamando para {cta_tiktok} e fechando com: {tags}.
3. INSTA_TITULO: Headline forte para capa de Reels ou primeiro card de carrossel no Instagram.
4. INSTA_LEGENDA: Legenda persuasiva e fluida para Instagram + chamada para {cta_insta} + {tags}.
5. PIN_TITULO: Título limpo e forte para SEO no Pinterest (até 100 caracteres), focado em como o público busca o produto, sem parênteses robóticos de plataforma.
6. PIN_DESCRICAO: Descrição completa para SEO no Pinterest (700 a 850 caracteres), detalhando especificações, situações de uso, benefício prático, link direto {link} e tags: {tags}.
7. SHP_LEGENDA: Legenda curta, rápida e chamativa para Shopee Vídeo (o produto JÁ vai anexado no vídeo, então NÃO coloque link/URL!). Combine frase chamativa + hashtags relevantes até no máximo 150 caracteres no total.
8. PROMPT_IA: Escreva o prompt detalhado em inglês (formato vertical 9:16) seguindo a Diretriz de Estilo de Vídeo acima para o produto '{nome_longo}', mantendo 100% da aparência, cores, logos e formato do produto idênticos ao original e movimento real contínuo (nunca slide parado). Nunca inclua "peeling off protective film" nem tela em tampa traseira, e finalize com: "Any on-screen text, labels, UI elements, or spoken narration/voiceover must be strictly in natural Brazilian Portuguese (pt-BR)."
9. TRADUCAO_PROMPT: Tradução clara e fiel em Português do Brasil do PROMPT_IA para o criador entender facilmente o que acontece na cena.

Responda EXATAMENTE no formato CHAVE: VALOR (cada chave iniciando uma linha):
TIK_TITULO: ...
TIK_LEGENDA: ...
INSTA_TITULO: ...
INSTA_LEGENDA: ...
PIN_TITULO: ...
PIN_DESCRICAO: ...
SHP_LEGENDA: ...
PROMPT_IA: ...
TRADUCAO_PROMPT: ..."""

    for modelo_nome in ["gemini-2.5-flash", "gemini-2.0-flash"]:
      try:
        res = client.models.generate_content(
            model=modelo_nome, contents=prompt
        ).text

        campos = {
            "TIK_TITULO": "",
            "TIK_LEGENDA": "",
            "INSTA_TITULO": "",
            "INSTA_LEGENDA": "",
            "PIN_TITULO": "",
            "PIN_DESCRICAO": "",
            "SHP_LEGENDA": "",
            "PROMPT_IA": "",
            "TRADUCAO_PROMPT": "",
        }
        chave_atual = None
        for linha in res.split("\n"):
          linha_limpa = linha.strip()
          encontrou_chave = False
          for k in campos.keys():
            if linha_limpa.upper().startswith(f"{k}:"):
              chave_atual = k
              campos[k] = linha_limpa.split(":", 1)[1].strip()
              encontrou_chave = True
              break
          if not encontrou_chave and chave_atual and linha_limpa:
            campos[chave_atual] += "\n" + linha_limpa

        if campos["TIK_TITULO"] and campos["PIN_DESCRICAO"]:
          shp_ok = campos["SHP_LEGENDA"].strip()
          if (
              not shp_ok
              or len(shp_ok) > 150
              or "#" not in shp_ok
              or "http" in shp_ok.lower()
          ):
            shp_ok = montar_legenda_shopee_video(
                nome_curto, beneficio_curto, tags_finais
            )

          prompt_ok = finalizar_prompt_video(
              campos["PROMPT_IA"] if campos["PROMPT_IA"] else prompt_fallback_ia
          )
          traducao_ok = (
              campos["TRADUCAO_PROMPT"].strip()
              if campos["TRADUCAO_PROMPT"].strip()
              else traduzir_prompt_para_ptbr(prompt_ok)
          )

          return (
              f"IA Estratégica ({plataforma} | {modelo_nome}) 🤖",
              campos["TIK_TITULO"],
              campos["TIK_LEGENDA"],
              campos["INSTA_TITULO"],
              campos["INSTA_LEGENDA"],
              campos["PIN_TITULO"],
              campos["PIN_DESCRICAO"],
              shp_ok,
              prompt_ok,
              traducao_ok,
          )
      except Exception as e:
        erro_ia_detalhe = str(e)
        continue

  tik_tit = f"Olha como fica no uso: {nome_curto}"
  tik_leg = (
      f"Para quem quer {angulo_copy}, o {nome_curto} entra na rotina com"
      f" {destaque.lower()} Acesso direto {cta_tiktok} 👇\n{link}\n\n{tags}"
  )

  insta_tit = f"Na prática: {nome_curto}"
  insta_leg = (
      f"Sem promessa exagerada — só o que entrega no dia a dia.\n\n"
      f"O {nome_curto} faz sentido quando o foco é {angulo_copy}. Detalhes e"
      f" disponibilidade {cta_insta}.\n\n{tags}"
  )

  pin_tit = f"{nome_curto} - Especificações e Uso Diário ({plataforma})"
  pin_desc = (
      f"Guia rápido sobre {nome_longo} na pasta {categoria}. Veja como o item"
      " se comporta no uso cotidiano e avalie se encaixa no seu objetivo"
      " antes de comprar. Informações e link direto em"
      f" {plataforma}: {link}\n\n"
      f"Curadoria Achados do Felipe.\n\n{tags}"
  )

  shp_leg = montar_legenda_shopee_video(nome_curto, beneficio_curto, tags_finais)
  prompt_ia = finalizar_prompt_video(prompt_fallback_ia)
  traducao_ia = traduzir_prompt_para_ptbr(prompt_ia)
  motivo_fallback = (
      f" | Motivo IA: {erro_ia_detalhe[:120]}" if erro_ia_detalhe else ""
  )
  estrategia_final = (
      f"Motor Offline ({plataforma}){motivo_fallback} | {insight}"
  )

  return (
      estrategia_final,
      tik_tit,
      tik_leg,
      insta_tit,
      insta_leg,
      pin_tit,
      pin_desc,
      shp_leg,
      prompt_ia,
      traducao_ia,
  )


# --- GERADOR LOCAL DE VÍDEO VERTICAL 9:16 COM MOVIMENTO REAL (CUSTO ZERO) ---
def _quebrar_linhas_texto(texto, max_chars=26):
  palavras = (texto or "").split()
  linhas = []
  atual = ""
  for p in palavras:
    if len(atual) + len(p) + 1 <= max_chars:
      atual = f"{atual} {p}".strip()
    else:
      if atual:
        linhas.append(atual)
      atual = p
  if atual:
    linhas.append(atual)
  return linhas[:4]


def gerar_video_local_dinamico(
    arquivos_imagem,
    texto_gancho,
    texto_legenda_tela,
    duracao_por_foto=4.0,
    fps=24,
):
  """
  Gera vídeo MP4 vertical 9:16 (720x1280) com zoom/pan suave contínuo (anti-slide estático),
  gancho no topo e legenda embaixo, usando apenas CPU/Python sem custo de API.
  """
  if not (PIL_DISPONIVEL and MOVIEPY_DISPONIVEL):
    return None, (
        "Bibliotecas Pillow/MoviePy não instaladas neste ambiente. Use o"
        " prompt para Google Flow/YouTube Create ou adicione `moviepy` e"
        " `pillow` no requirements.txt."
    )

  largura, altura = 720, 1280
  imagens_base = []
  for arq in arquivos_imagem:
    img = Image.open(arq).convert("RGB")
    imagens_base.append(img)

  if not imagens_base:
    return None, "Envie pelo menos 1 imagem do produto."

  try:
    fonte_topo = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 40
    )
    fonte_base = ImageFont.truetype(
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34
    )
  except Exception:
    fonte_topo = ImageFont.load_default()
    fonte_base = ImageFont.load_default()

  linhas_topo = _quebrar_linhas_texto(texto_gancho, max_chars=24)
  linhas_base = _quebrar_linhas_texto(texto_legenda_tela, max_chars=28)

  total_fotos = len(imagens_base)
  duracao_total = total_fotos * duracao_por_foto

  def make_frame(t):
    idx = min(int(t // duracao_por_foto), total_fotos - 1)
    progresso = (t - idx * duracao_por_foto) / duracao_por_foto
    img_orig = imagens_base[idx]

    # Fundo desfocado / preenchido + produto central com zoom progressivo contínuo
    fundo = ImageOps.fit(img_orig, (largura, altura), method=Image.Resampling.BILINEAR)
    # Escurece suavemente o fundo para destacar o produto
    fundo = Image.blend(fundo, Image.new("RGB", (largura, altura), (18, 18, 18)), 0.65)

    # Zoom suave alternando entrada (1.0 -> 1.16) e saída (1.16 -> 1.0)
    if idx % 2 == 0:
      fator_zoom = 1.0 + 0.16 * progresso
    else:
      fator_zoom = 1.16 - 0.16 * progresso

    box_w = int(640 * fator_zoom)
    box_h = int(640 * fator_zoom)
    produto_fit = ImageOps.contain(img_orig, (box_w, box_h), method=Image.Resampling.BILINEAR)

    # Pan horizontal leve para dar sensação de câmera na mão
    desloc_x = int(14 * np.sin(progresso * np.pi))
    pos_x = (largura - produto_fit.width) // 2 + desloc_x
    pos_y = (altura - produto_fit.height) // 2
    fundo.paste(produto_fit, (pos_x, pos_y))

    draw = ImageDraw.Draw(fundo)

    # Tarja superior (Gancho)
    if linhas_topo:
      y_top = 110
      for linha in linhas_topo:
        bbox = draw.textbbox((0, 0), linha, font=fonte_topo)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        x_txt = (largura - tw) // 2
        draw.rounded_rectangle(
            [x_txt - 22, y_top - 10, x_txt + tw + 22, y_top + th + 14],
            radius=14,
            fill=(255, 69, 0),
        )
        draw.text((x_txt, y_top), linha, font=fonte_topo, fill=(255, 255, 255))
        y_top += th + 28

    # Legenda inferior dinâmica (aparece progressivamente conforme o tempo)
    if linhas_base:
      qtd_visivel = max(1, int(np.ceil((t / max(duracao_total, 0.1)) * len(linhas_base))))
      visiveis = linhas_base[:qtd_visivel]
      y_bot = altura - 260
      for linha in visiveis:
        bbox = draw.textbbox((0, 0), linha, font=fonte_base)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        x_txt = (largura - tw) // 2
        draw.rounded_rectangle(
            [x_txt - 20, y_bot - 8, x_txt + tw + 20, y_bot + th + 12],
            radius=12,
            fill=(0, 0, 0),
        )
        draw.text((x_txt, y_bot), linha, font=fonte_base, fill=(255, 255, 255))
        y_bot += th + 24

    return np.array(fundo)

  tmp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
  tmp_path = tmp_file.name
  tmp_file.close()

  clip = VideoClip(make_frame, duration=duracao_total)
  clip.write_videofile(
      tmp_path,
      fps=fps,
      codec="libx264",
      audio=False,
      preset="ultrafast",
      logger=None,
  )
  clip.close()

  with open(tmp_path, "rb") as f:
    video_bytes = f.read()
  try:
    os.remove(tmp_path)
  except Exception:
    pass

  return video_bytes, ""


def _resumo_canais_badge(row):
  canais = row.get("canais_postados") or {}
  mapa = [
      ("Shopee", "SHP"),
      ("TikTok", "TIK"),
      ("Instagram", "IG"),
      ("Pinterest", "PIN"),
  ]
  marcados = [sigla for nome, sigla in mapa if canais.get(nome)]
  if not marcados:
    return "Nenhum canal marcado"
  return "Postado: " + " • ".join(marcados)


# ==========================================
# TELAS DO SISTEMA
# ==========================================
banco = carregar_banco()
lista_produtos = banco.get("produtos", [])
lista_conteudos = banco.get("conteudos", [])

if menu == "🎬 Gerar":
  st.markdown("### 🎬 Central de Geração Estratégica")
  if IA_DISPONIVEL:
    st.caption("🟢 Chave GEMINI_API_KEY detectada nos Secrets.")
  else:
    st.caption(
        "🔴 Chave GEMINI_API_KEY não detectada ou biblioteca google-genai"
        " ausente (usará Motor Offline)."
    )

  ids_ja_gerados = {c.get("produto_id") for c in lista_conteudos}
  pendentes_geracao = [
      p for p in lista_produtos if p.get("id") not in ids_ja_gerados
  ]

  if pendentes_geracao:
    with st.form("form_gerador"):
      opcoes_map = {
          f"#{p['id']} - {p['nome']}": p for p in pendentes_geracao
      }
      escolha_label = st.selectbox(
          "Selecione o Produto", list(opcoes_map.keys())
      )

      estilo_video_escolhido = st.selectbox(
          "Estilo de Vídeo Sugerido para o Prompt:",
          [
              "Automático (IA decide conforme o produto)",
              "Avatar / Pessoa falando em pt-BR (UGC)",
              "Produto em movimento / Zoom dinâmico sem fala (Anti-slide)",
              "Multi-Cenas / 2 a 3 cortes limpos (~15s)",
          ],
      )

      modo_gen = "⚡ Motor Offline Profissional"
      if IA_DISPONIVEL:
        modo_gen = st.radio(
            "Escolha o Motor:",
            [
                "🤖 Usar Inteligência Artificial (Gemini)",
                "⚡ Motor Offline Profissional",
            ],
        )

      btn_gerar = st.form_submit_button("Gerar Pacote de Roteiros 🚀")

      if btn_gerar:
        prod_row = opcoes_map[escolha_label]
        prod_id = int(prod_row["id"])
        link_af = str(prod_row.get("link_afiliado", ""))
        nicho = str(prod_row.get("nicho", "Geral"))
        n_longo = str(prod_row.get("nome", "Produto"))
        n_curto = str(prod_row.get("nome_curto") or n_longo[:25])
        destaque = str(
            prod_row.get("destaques") or "Uso prático no dia a dia."
        )

        (
            _,
            _,
            _,
            _,
            insight_gerado,
            prompt_base_ia,
            aviso_seg,
            angulo_cp,
            benef_curto,
        ) = limpar_e_extrair_shopee(n_longo)
        usar_ia = "Inteligência Artificial" in modo_gen

        with st.spinner("Processando roteiros e salvando na nuvem..."):
          (
              estrategia,
              tik_tit,
              tik_leg,
              insta_tit,
              insta_leg,
              pin_tit,
              pin_desc,
              shp_leg,
              prompt_ia,
              traducao_ia,
          ) = gerar_textos_hibridos(
              n_curto,
              n_longo,
              link_af,
              nicho,
              destaque,
              insight_gerado,
              prompt_base_ia,
              aviso_seguranca=aviso_seg,
              angulo_copy=angulo_cp,
              beneficio_curto=benef_curto,
              estilo_video=estilo_video_escolhido,
              usar_ia_forcado=usar_ia,
          )

          novo_id = (
              max([c.get("id", 0) for c in lista_conteudos], default=0) + 1
          )
          lista_conteudos.append({
              "id": novo_id,
              "produto_id": prod_id,
              "estrategia_ia": estrategia,
              "tik_titulo_video": tik_tit,
              "tik_legenda": tik_leg,
              "insta_titulo_video": insta_tit,
              "insta_legenda": insta_leg,
              "pin_titulo": pin_tit,
              "pin_descricao": pin_desc,
              "shp_legenda": shp_leg,
              "prompt_ia": prompt_ia,
              "traducao_prompt": traducao_ia,
              "prompt_aprovado": False,
              "canais_postados": {
                  "Shopee": False,
                  "TikTok": False,
                  "Instagram": False,
                  "Pinterest": False,
              },
              "link_secundario": "",
              "status": "Pendente 🟡",
          })
          banco["conteudos"] = lista_conteudos
          salvar_banco(banco, msg=f"Gera roteiro #{novo_id}")

        st.success("🎉 Sucesso! Roteiro gerado e salvo na nuvem.")
        st.rerun()
  else:
    st.info("Catálogo vazio ou todos os produtos já gerados!")

elif menu == "📋 Pendentes":
  st.markdown("### 📋 Central de Pendentes e Controle por Canal")
  mapa_produtos = {p.get("id"): p for p in lista_produtos}

  filtro_pendentes = st.selectbox(
      "Filtrar visualização:",
      [
          "Todos os itens",
          "Falta postar na Shopee",
          "Falta postar no TikTok",
          "Somente Pendentes 🟡",
          "Somente Concluídos ✔️",
      ],
  )

  itens_ordenados = sorted(
      lista_conteudos, key=lambda x: x.get("id", 0), reverse=True
  )
  itens_filtrados = []
  for item in itens_ordenados:
    canais = item.get("canais_postados") or {}
    st_str = str(item.get("status", ""))
    if filtro_pendentes == "Falta postar na Shopee" and canais.get("Shopee"):
      continue
    if filtro_pendentes == "Falta postar no TikTok" and canais.get("TikTok"):
      continue
    if filtro_pendentes == "Somente Pendentes 🟡" and "Concluído" in st_str:
      continue
    if filtro_pendentes == "Somente Concluídos ✔️" and "Concluído" not in st_str:
      continue
    itens_filtrados.append(item)

  if itens_filtrados:
    for row in itens_filtrados:
      prod_info = mapa_produtos.get(row.get("produto_id"), {})
      nome_p = prod_info.get("nome_curto", "Produto")
      nome_longo_p = prod_info.get("nome", nome_p)
      plat_origem = detectar_plataforma(prod_info.get("link_afiliado", ""))
      status_ico = (
          "✔️ Concluído"
          if "Concluído" in str(row.get("status", ""))
          else "🟡 Pendente"
      )
      badge_canais = _resumo_canais_badge(row)
      aprov_badge = (
          " | Prompt ✅" if row.get("prompt_aprovado") else ""
      )

      with st.expander(
          f"[{status_ico}] {nome_p} ({plat_origem}) — {badge_canais}{aprov_badge}"
      ):
        st.info(f"💡 {row.get('estrategia_ia', '')}")

        # --- CHECKLIST DE PUBLICAÇÃO POR CANAL ---
        st.markdown("**📌 Controle de Publicação (Marque onde já postou):**")
        canais_atuais = row.get("canais_postados") or {
            "Shopee": False,
            "TikTok": False,
            "Instagram": False,
            "Pinterest": False,
        }
        cc1, cc2, cc3, cc4 = st.columns(4)
        with cc1:
          chk_shp = st.checkbox(
              "Shopee",
              value=bool(canais_atuais.get("Shopee")),
              key=f"chk_shp_{row['id']}",
          )
        with cc2:
          chk_tik = st.checkbox(
              "TikTok",
              value=bool(canais_atuais.get("TikTok")),
              key=f"chk_tik_{row['id']}",
          )
        with cc3:
          chk_ig = st.checkbox(
              "Instagram",
              value=bool(canais_atuais.get("Instagram")),
              key=f"chk_ig_{row['id']}",
          )
        with cc4:
          chk_pin = st.checkbox(
              "Pinterest",
              value=bool(canais_atuais.get("Pinterest")),
              key=f"chk_pin_{row['id']}",
          )

        link_sec = st.text_input(
            "Link cruzado / Observação (ex: link equivalente no TikTok ou"
            " Shopee, se existir):",
            value=row.get("link_secundario", ""),
            key=f"link_sec_{row['id']}",
        )

        if st.button(
            "Salvar Controle de Canais 💾", key=f"save_canais_{row['id']}"
        ):
          for item in lista_conteudos:
            if item.get("id") == row.get("id"):
              item["canais_postados"] = {
                  "Shopee": chk_shp,
                  "TikTok": chk_tik,
                  "Instagram": chk_ig,
                  "Pinterest": chk_pin,
              }
              item["link_secundario"] = link_sec.strip()
          banco["conteudos"] = lista_conteudos
          salvar_banco(
              banco, msg=f"Atualiza canais postados roteiro #{row['id']}"
          )
          st.success("Controle de canais atualizado na nuvem!")
          st.rerun()

        st.markdown("---")
        st.markdown("**TikTok Gancho**")
        st.code(row.get("tik_titulo_video") or "", language="text")

        st.markdown("**TikTok Legenda**")
        st.code(row.get("tik_legenda") or "", language="text")

        shp_txt = row.get("shp_legenda") or ""
        st.markdown(f"**Legenda Curta Shopee ({len(shp_txt)}/150 caracteres)**")
        st.code(shp_txt, language="text")

        prompt_atual = row.get("prompt_ia") or ""
        traducao_atual = row.get("traducao_prompt") or traduzir_prompt_para_ptbr(
            prompt_atual
        )

        st.markdown(
            "**🎥 Prompt de Vídeo / B-Roll (Para IA — Inglês + pt-BR)**"
        )
        st.code(prompt_atual, language="text")

        st.markdown("**🌐 Tradução do Prompt (Português do Brasil)**")
        st.code(traducao_atual, language="text")

        ajuste_txt = st.text_input(
            "Ajuste fino no prompt (opcional — só gera ao clicar em Refazer):",
            placeholder=(
                "Ex: deixar em 2 cenas com traseira e tela, sem olhar para o"
                " lado"
            ),
            key=f"ajuste_prompt_{row['id']}",
        )
        col_aj1, col_aj2 = st.columns(2)
        with col_aj1:
          if st.button(
              "Refazer Prompt com Ajuste 🔄", key=f"btn_aj_{row['id']}"
          ):
            novo_p, nova_t = refazer_prompt_com_ajuste(
                prompt_atual, traducao_atual, ajuste_txt, nome_longo_p
            )
            for item in lista_conteudos:
              if item.get("id") == row.get("id"):
                item["prompt_ia"] = novo_p
                item["traducao_prompt"] = nova_t
                item["prompt_aprovado"] = False
            banco["conteudos"] = lista_conteudos
            salvar_banco(banco, msg=f"Ajusta prompt roteiro #{row['id']}")
            st.rerun()
        with col_aj2:
          if st.button(
              "Aprovar Prompt ✅", key=f"btn_aprov_{row['id']}"
          ):
            for item in lista_conteudos:
              if item.get("id") == row.get("id"):
                item["prompt_aprovado"] = True
                if not item.get("traducao_prompt"):
                  item["traducao_prompt"] = traducao_atual
            banco["conteudos"] = lista_conteudos
            salvar_banco(banco, msg=f"Aprova prompt roteiro #{row['id']}")
            st.rerun()

        with st.expander("Ver textos de Instagram e Pinterest (Opcional)"):
          st.markdown("**Instagram Capa / Título**")
          st.code(row.get("insta_titulo_video") or "", language="text")

          st.markdown("**Instagram Legenda**")
          st.code(row.get("insta_legenda") or "", language="text")

          st.markdown("**Pinterest Título**")
          st.code(row.get("pin_titulo") or "", language="text")

          st.markdown("**Pinterest Descrição SEO (Rica, ~800 caracteres)**")
          st.code(row.get("pin_descricao") or "", language="text")

        st.markdown("---")
        c1, c2 = st.columns(2)
        with c1:
          if st.button("Marcar Concluído ✔️", key=f"ok_{row['id']}"):
            for item in lista_conteudos:
              if item.get("id") == row.get("id"):
                item["status"] = "Concluído ✔️"
            banco["conteudos"] = lista_conteudos
            salvar_banco(banco, msg=f"Conclui roteiro #{row['id']}")
            st.rerun()
        with c2:
          if st.button("Excluir 🗑️", key=f"del_{row['id']}"):
            banco["conteudos"] = [
                c for c in lista_conteudos if c.get("id") != row.get("id")
            ]
            salvar_banco(banco, msg=f"Exclui roteiro #{row['id']}")
            st.rerun()
  else:
    st.info("Nenhum conteúdo encontrado para este filtro.")

elif menu == "🎥 Estúdio Mídia":
  st.markdown("### 🎥 Estúdio de Vídeo & Mídia Híbrido (Google Flow + Local)")
  st.caption(
      "Cenário completo para produzir vídeos verticais 9:16: monte vídeos"
      " dinâmicos gratuitamente a partir das fotos ou prepare cenas e"
      " prompts prontos para Google Flow / YouTube Create."
  )

  mapa_produtos = {p.get("id"): p for p in lista_produtos}
  opcoes_estudio = {}
  for c in sorted(lista_conteudos, key=lambda x: x.get("id", 0), reverse=True):
    p_info = mapa_produtos.get(c.get("produto_id"), {})
    opcoes_estudio[
        f"#{c.get('id')} - {p_info.get('nome_curto', 'Produto')}"
    ] = (c, p_info)

  if opcoes_estudio:
    sel_est = st.selectbox(
        "Carregar roteiro do banco para o Estúdio:", list(opcoes_estudio.keys())
    )
    roteiro_sel, prod_sel = opcoes_estudio[sel_est]

    col_e1, col_e2 = st.columns(2)
    with col_e1:
      st.markdown("#### 1️⃣ Camada Externa / IA (Google Flow & CapCut)")
      st.code(roteiro_sel.get("prompt_ia") or "", language="text")
      st.caption("Tradução rápida para conferir antes de gerar:")
      st.info(
          roteiro_sel.get("traducao_prompt")
          or traduzir_prompt_para_ptbr(roteiro_sel.get("prompt_ia") or "")
      )

    with col_e2:
      st.markdown(
          "#### 2️⃣ Montador Local 9:16 com Movimento Contínuo (Custo Zero)"
      )
      st.caption(
          "Aplica zoom/pan contínuo suave (anti-slide estático), gancho no"
          " topo e legenda queimada embaixo sem gastar créditos de API."
      )
      fotos_up = st.file_uploader(
          "Suba de 1 a 4 fotos do produto:",
          type=["png", "jpg", "jpeg", "webp"],
          accept_multiple_files=True,
      )
      gancho_vid = st.text_input(
          "Texto do Gancho (Topo do vídeo):",
          value=roteiro_sel.get("tik_titulo_video") or "",
      )
      legenda_vid = st.text_area(
          "Legenda dinâmica na tela (Parte inferior):",
          value=prod_sel.get("destaques") or "",
      )
      seg_foto = st.slider(
          "Duração por cena (segundos):", min_value=2.5, max_value=6.0, value=4.0, step=0.5
      )

      if st.button("Renderizar Vídeo MP4 Dinâmico (9:16) 🎬"):
        if not fotos_up:
          st.error("Envie pelo menos 1 foto do produto para renderizar.")
        else:
          with st.spinner("Renderizando vídeo vertical 9:16 com movimento..."):
            vid_bytes, err_vid = gerar_video_local_dinamico(
                fotos_up, gancho_vid, legenda_vid, duracao_por_foto=seg_foto
            )
            if err_vid:
              st.warning(err_vid)
            elif vid_bytes:
              st.success("Vídeo pronto!")
              st.video(vid_bytes)
              st.download_button(
                  "Baixar Vídeo MP4 9:16 ⬇️",
                  data=vid_bytes,
                  file_name=f"achados_{roteiro_sel.get('id')}.mp4",
                  mime="video/mp4",
              )
  else:
    st.info("Gere pelo menos um roteiro em `🎬 Gerar` para usar o Estúdio.")

elif menu == "📦 Catálogo":
  st.markdown("### 📦 Catálogo de Produtos e Grupos do Pinterest")
  cerebro = carregar_cerebro()

  categorias_dict = cerebro.get("categorias_e_regras", {})
  lista_nichos = list(categorias_dict.keys())
  lista_nichos.append("➕ Criar Nova Categoria / Grupo...")

  st.markdown("#### Cadastrar Novo Produto")
  texto_zap = st.text_area(
      "Cole o Link (TikTok / Shopee) ou Mensagem do Produto:",
      placeholder="Ex: https://vt.tiktok.com/... ou Dê uma olhada em...",
      key="input_zap_cat",
  )
  titulo_rapido = st.text_input(
      "Título Rápido (Opcional — preencha se o link não trouxer o nome"
      " automaticamente):",
      placeholder="Ex: Tênis Fila Masculino Sprint",
      key="input_titulo_rapido",
  )

  nicho_escolhido = st.selectbox(
      "Pasta / Grupo do Pinterest:", lista_nichos, key="select_nicho_cat"
  )

  nova_categoria = ""
  if nicho_escolhido == "➕ Criar Nova Categoria / Grupo...":
    nova_categoria = st.text_input(
        "Digite o nome exato da nova pasta (ex: Calçados, Vestuário,"
        " Skincare, etc.):",
        key="input_nova_cat",
    )

  if st.button("Cadastrar Produto e Salvar Grupo 🚀", key="btn_salvar_cat"):
    if not texto_zap.strip() and not titulo_rapido.strip():
      st.error(
          "Cole um link/mensagem ou informe o título rápido antes de salvar."
      )
    else:
      categoria_final = nicho_escolhido
      if nicho_escolhido == "➕ Criar Nova Categoria / Grupo...":
        categoria_final = (
            nova_categoria.strip() if nova_categoria.strip() else "Geral"
        )

      if (
          categoria_final not in categorias_dict
          and categoria_final != "➕ Criar Nova Categoria / Grupo..."
      ):
        cerebro.setdefault("categorias_e_regras", {})[categoria_final] = {
            "tags_obrigatorias": [
                "#achados",
                "#dicasdecompras",
                f"#{categoria_final.lower().replace(' ', '')}",
            ],
        }
        salvar_cerebro(cerebro)

      nome_puro, nome_curto, link_limpo, frase_destaque, _, _, _, _, _ = (
          limpar_e_extrair_shopee(texto_zap, titulo_manual=titulo_rapido)
      )

      novo_prod_id = (
          max([p.get("id", 0) for p in lista_produtos], default=0) + 1
      )
      lista_produtos.append({
          "id": novo_prod_id,
          "nome": nome_puro,
          "nome_curto": nome_curto,
          "destaques": frase_destaque,
          "nicho": categoria_final,
          "link_afiliado": link_limpo,
      })
      banco["produtos"] = lista_produtos
      salvar_banco(banco, msg=f"Cadastra produto #{novo_prod_id}")

      plat = detectar_plataforma(link_limpo)
      st.success(
          f"Sucesso! Produto ({plat}) salvo na pasta '{categoria_final}'!"
      )
      st.rerun()

  st.markdown("---")
  st.markdown("#### Produtos Cadastrados")
  if lista_produtos:
    for row in sorted(
        lista_produtos, key=lambda x: x.get("id", 0), reverse=True
    ):
      c1, c2 = st.columns([4, 1])
      plat_item = detectar_plataforma(row.get("link_afiliado", ""))
      with c1:
        st.markdown(
            f"**📦 {row.get('nome_curto')}** `[{plat_item} | Pasta:"
            f" {row.get('nicho')}]`"
        )
        st.caption(f"💡 {row.get('destaques', '')}")
      with c2:
        if st.button("Excluir 🗑️", key=f"del_prod_{row['id']}"):
          banco["produtos"] = [
              p for p in lista_produtos if p.get("id") != row.get("id")
          ]
          salvar_banco(banco, msg=f"Exclui produto #{row['id']}")
          st.rerun()

elif menu == "🧠 Treinamento":
  st.markdown("### 🧠 Treinamento e Ajustes do Cérebro V3")
  st.json(carregar_cerebro())

elif menu == "🧬 Auto-Evolução":
  st.markdown("### 🧬 Painel de Auto-Evolução")
  st.info(
      "Módulo ativo: Sincronização GitHub, controle de publicação por canal,"
      " tradução pt-BR do prompt e Estúdio de Mídia Híbrido."
  )

elif menu == "📊 Dashboard":
  st.markdown("### 📊 Dashboard Consolidado")
  total_shp = sum(
      1
      for c in lista_conteudos
      if (c.get("canais_postados") or {}).get("Shopee")
  )
  total_tik = sum(
      1
      for c in lista_conteudos
      if (c.get("canais_postados") or {}).get("TikTok")
  )
  col1, col2, col3, col4 = st.columns(4)
  with col1:
    st.metric("Total de Produtos", len(lista_produtos))
  with col2:
    st.metric("Roteiros Gerados", len(lista_conteudos))
  with col3:
    st.metric("Postados na Shopee", total_shp)
  with col4:
    st.metric("Postados no TikTok", total_tik)
