"""Cliente multi-provedor de IA para análises contextuais dos gráficos do Scholar Viz.

Suporta APIs oficiais e provedores compatíveis com OpenAI usando apenas a
biblioteca padrão do Python (urllib.request + json):
- OpenAI (ChatGPT)
- Anthropic (Claude)
- Google (Gemini)
- DeepSeek
- Qwen (Alibaba DashScope)
- Maritaca AI (Sabiá)
- Groq
- OpenRouter
- Outro provedor compatível com OpenAI (ex.: Ollama, LM Studio, vLLM)

Segurança:
- A chave de API fica apenas em memória ou em arquivo local do usuário
  (~/.config/scholar-viz/ai_config.json) com permissão 0600, caso o usuário
  marque a opção de lembrar a chave neste computador.
- Chaves de API NUNCA são gravadas em relatórios HTML/PDF nem em arquivos .sviz.
"""
import json
import os
import re
import stat
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

from .visualize import _termos_frequentes

PROVIDERS = {
    "openai": {
        "label": "OpenAI (ChatGPT)",
        "kind": "openai",
        "base_url": "https://api.openai.com/v1/chat/completions",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"],
        "requires_key": True,
        "key_hint": "sk-...",
    },
    "anthropic": {
        "label": "Anthropic (Claude)",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1/messages",
        "default_model": "claude-3-5-sonnet-latest",
        "models": [
            "claude-3-5-sonnet-latest",
            "claude-3-5-haiku-latest",
            "claude-sonnet-4-20250514",
            "claude-opus-4-20250514",
        ],
        "requires_key": True,
        "key_hint": "sk-ant-...",
    },
    "gemini": {
        "label": "Google (Gemini)",
        "kind": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/models",
        "default_model": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "requires_key": True,
        "key_hint": "AIza...",
    },
    "deepseek": {
        "label": "DeepSeek",
        "kind": "openai",
        "base_url": "https://api.deepseek.com/chat/completions",
        "default_model": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "requires_key": True,
        "key_hint": "sk-...",
    },
    "qwen": {
        "label": "Qwen (DashScope)",
        "kind": "openai",
        "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions",
        "default_model": "qwen-plus",
        "models": ["qwen-plus", "qwen-turbo", "qwen-max", "qwen2.5-72b-instruct"],
        "requires_key": True,
        "key_hint": "sk-...",
    },
    "maritaca": {
        "label": "Maritaca AI (Sabiá)",
        "kind": "openai",
        "base_url": "https://chat.maritaca.ai/api/chat/completions",
        "default_model": "sabia-3",
        "models": ["sabia-3", "sabiazinho-3"],
        "requires_key": True,
        "key_hint": "chave Maritaca...",
    },
    "groq": {
        "label": "Groq",
        "kind": "openai",
        "base_url": "https://api.groq.com/openai/v1/chat/completions",
        "default_model": "llama-3.3-70b-versatile",
        "models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "qwen-qwq-32b"],
        "requires_key": True,
        "key_hint": "gsk_...",
    },
    "openrouter": {
        "label": "OpenRouter",
        "kind": "openai",
        "base_url": "https://openrouter.ai/api/v1/chat/completions",
        "default_model": "openai/gpt-4o-mini",
        "models": [
            "openai/gpt-4o-mini",
            "anthropic/claude-3.5-sonnet",
            "google/gemini-2.5-flash",
            "deepseek/deepseek-chat",
            "qwen/qwen-2.5-72b-instruct",
        ],
        "requires_key": True,
        "key_hint": "sk-or-...",
    },
    "custom": {
        "label": "Outro (compatível OpenAI / Ollama)",
        "kind": "openai",
        "base_url": "http://localhost:11434/v1/chat/completions",
        "default_model": "llama3.1",
        "models": ["llama3.1", "qwen2.5", "mistral"],
        "requires_key": False,
        "key_hint": "opcional para local",
    },
}

SYSTEM_PROMPT = (
    "Você é um pesquisador especialista em bibliometria e análise cienciométrica. "
    "Escreva sempre em português do Brasil claro, objetivo e acadêmico natural. "
    "Regras estritas: "
    "(1) baseie-se EXCLUSIVAMENTE nos dados fornecidos para este gráfico específico; "
    "(2) nunca invente números, autores, periódicos, títulos ou datas; "
    "(3) destaque tendências, concentrações, valores de destaque e implicações analíticas concretas; "
    "(4) evite travessão (use vírgulas, pontos, dois-pontos ou parênteses); "
    "(5) responda em 1 a 2 parágrafos diretos (cerca de 80 a 150 palavras), sem título e sem listas em markdown."
)


@dataclass
class AIConfig:
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    api_key: str = ""
    base_url: str = ""
    remember_key: bool = False
    extra: dict = field(default_factory=dict)

    def resolved_endpoint(self) -> str:
        spec = PROVIDERS.get(self.provider, PROVIDERS["custom"])
        url = (self.base_url or spec["base_url"]).strip()
        if spec["kind"] == "openai" and url and not url.rstrip("/").endswith("/chat/completions"):
            if url.rstrip("/").endswith("/v1"):
                url = url.rstrip("/") + "/chat/completions"
        return url

    def provider_label(self) -> str:
        return PROVIDERS.get(self.provider, PROVIDERS["custom"])["label"]

    def is_ready(self) -> bool:
        spec = PROVIDERS.get(self.provider, PROVIDERS["custom"])
        if spec.get("requires_key", True) and not (self.api_key or "").strip():
            return False
        if not (self.model or "").strip():
            return False
        return True


def _config_path() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "scholar-viz", "ai_config.json")


def load_ai_config() -> AIConfig:
    path = _config_path()
    if not os.path.exists(path):
        return AIConfig()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        provider = data.get("provider", "openai")
        if provider not in PROVIDERS:
            provider = "openai"
        spec = PROVIDERS[provider]
        return AIConfig(
            provider=provider,
            model=data.get("model") or spec["default_model"],
            api_key=data.get("api_key", ""),
            base_url=data.get("base_url", ""),
            remember_key=bool(data.get("remember_key", False)),
        )
    except Exception:
        return AIConfig()


def save_ai_config(cfg: AIConfig) -> None:
    path = _config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {
        "provider": cfg.provider,
        "model": cfg.model,
        "base_url": cfg.base_url,
        "remember_key": bool(cfg.remember_key),
        # Só grava a chave em disco se o usuário autorizou explicitamente
        "api_key": cfg.api_key if cfg.remember_key else "",
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


def _sanitize_text(text: str) -> str:
    """Limpeza leve da resposta do modelo (remove cercas de código e normaliza espaços)."""
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _http_post_json(url: str, headers: dict, payload: dict, timeout: int = 45) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "ScholarViz/1.7 (+https://github.com/moisescostapinto/scholar-viz)")
    for k, v in headers.items():
        if v:
            req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        detail = err_body
        try:
            parsed = json.loads(err_body)
            if isinstance(parsed, dict):
                err = parsed.get("error")
                if isinstance(err, dict):
                    detail = err.get("message") or str(err)
                elif isinstance(err, str):
                    detail = err
                elif "message" in parsed:
                    detail = parsed["message"]
        except Exception:
            pass
        raise RuntimeError(f"Erro HTTP {exc.code} do provedor: {(detail or exc.reason)[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Falha de conexão com a API de IA: {exc.reason}") from exc


def call_llm(cfg: AIConfig, user_prompt: str, system_prompt: str = SYSTEM_PROMPT,
             max_tokens: int = 420, timeout: int = 45) -> str:
    """Envia um prompt ao provedor configurado e retorna o texto gerado."""
    spec = PROVIDERS.get(cfg.provider, PROVIDERS["custom"])
    kind = spec["kind"]
    api_key = (cfg.api_key or "").strip()
    model = (cfg.model or spec["default_model"]).strip()

    if spec.get("requires_key", True) and not api_key:
        raise ValueError(f"Informe a API key para {spec['label']} antes de gerar análises.")

    if kind == "anthropic":
        url = cfg.resolved_endpoint()
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        data = _http_post_json(url, headers, payload, timeout=timeout)
        blocks = data.get("content") or []
        parts = [b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        text = "\n".join(parts).strip()
        if not text:
            raise RuntimeError("A API da Anthropic retornou uma resposta vazia.")
        return _sanitize_text(text)

    if kind == "gemini":
        base = (cfg.base_url or spec["base_url"]).rstrip("/")
        model_enc = urllib.parse.quote(model, safe=".-_")
        url = f"{base}/{model_enc}:generateContent?key={urllib.parse.quote(api_key, safe='')}"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.35},
        }
        data = _http_post_json(url, {}, payload, timeout=timeout)
        cands = data.get("candidates") or []
        if not cands:
            raise RuntimeError("A API do Gemini não retornou conteúdo.")
        parts = (cands[0].get("content") or {}).get("parts") or []
        text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
        if not text:
            raise RuntimeError("A API do Gemini retornou uma resposta vazia.")
        return _sanitize_text(text)

    # Padrão compatível com OpenAI (OpenAI, DeepSeek, Qwen, Maritaca, Groq, OpenRouter, custom)
    url = cfg.resolved_endpoint()
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.35,
        "max_tokens": max_tokens,
    }
    data = _http_post_json(url, headers, payload, timeout=timeout)
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"A API de {spec['label']} não retornou escolhas.")
    msg = choices[0].get("message") or {}
    content = msg.get("content", "")
    if isinstance(content, list):
        content = "\n".join(p.get("text", "") for p in content if isinstance(p, dict))
    text = str(content).strip()
    if not text:
        raise RuntimeError(f"A API de {spec['label']} retornou uma resposta vazia.")
    return _sanitize_text(text)


def test_ai_connection(cfg: AIConfig) -> str:
    """Testa conectividade com uma chamada curta."""
    return call_llm(
        cfg,
        "Responda apenas: Conexão confirmada.",
        system_prompt="Responda em português de forma extremamente curta.",
        max_tokens=30,
        timeout=25,
    )


def build_chart_context(slug: str, title: str, refs: list, stats: dict,
                        top_n: int | None = None, incluir_resumo: bool = False) -> str:
    """Monta resumo factual exato dos dados que alimentam o gráfico específico."""
    header = [
        f"Gráfico: {title} (identificador: {slug})",
        f"Recorte total: {stats['total']} referências, {stats['autores']} autores, "
        f"período {stats['ano_inicial'] or '-'}-{stats['ano_final'] or '-'}, "
        f"citações totais: {stats['citacoes_total'] if stats['citacoes_total'] is not None else 'indisponível'}, "
        f"média citações: {stats['media_citacoes'] if stats['media_citacoes'] is not None else 'indisponível'}, "
        f"índice h: {stats['h_index'] if stats['h_index'] is not None else '-'}, "
        f"i10: {stats['i10_index'] if stats['i10_index'] is not None else '-'}, "
        f"média autores/artigo: {stats['media_autores']}, "
        f"coautoria: {stats['pct_coautoria']}%, "
        f"CAGR: {stats['cagr'] if stats['cagr'] is not None else '-'}%/ano.",
    ]

    details = []
    if slug == "publicacoes_por_ano":
        ordered = sorted(Counter(r.year for r in refs if r.year).items())
        if top_n and len(ordered) > top_n:
            ordered = ordered[-top_n:]
        pico_ano, pico_val = max(ordered, key=lambda kv: kv[1]) if ordered else ("-", 0)
        details.append("Distribuição anual (ano: publicações): " + ", ".join(f"{y}: {c}" for y, c in ordered))
        details.append(f"Ano de pico: {pico_ano} com {pico_val} publicação(ões).")

    elif slug == "autores_mais_publicados":
        counts = Counter(a for r in refs for a in r.authors)
        top = counts.most_common(top_n or 10)
        cit_a = Counter()
        for r in refs:
            if r.citations:
                for a in r.authors:
                    cit_a[a] += r.citations
        details.append("Principais autores (nome: artigos, citações acumuladas):")
        for a, c in top:
            details.append(f"- {a}: {c} artigo(s), {cit_a.get(a, 0)} citações")

    elif slug in ("termos_frequentes", "nuvem_de_palavras"):
        counts, has_kw = _termos_frequentes(refs, incluir_resumo=incluir_resumo)
        fonte = "palavras-chave e resumos" if (has_kw and incluir_resumo) else (
            "títulos e resumos" if incluir_resumo else ("palavras-chave" if has_kw else "títulos")
        )
        top = counts.most_common(top_n or 20)
        details.append(f"Fonte dos termos: {fonte}. Total de termos distintos: {len(counts)}.")
        details.append("Termos mais frequentes (termo: ocorrências): " + ", ".join(f"{t}: {c}" for t, c in top))

    elif slug == "periodicos_e_eventos":
        counts = Counter(r.venue for r in refs if r.venue)
        top = counts.most_common(top_n or 10)
        total_v = sum(counts.values()) or 1
        details.append(f"Total de veículos distintos: {len(counts)}.")
        for v, c in top:
            details.append(f"- {v}: {c} ({100.0 * c / total_v:.1f}%)")

    elif slug == "mais_citadas":
        cited = sorted([r for r in refs if r.citations is not None], key=lambda r: r.citations, reverse=True)
        top = cited[: (top_n or 10)]
        details.append("Obras mais citadas:")
        for r in top:
            a0 = r.authors[0] if r.authors else "Sem autor"
            details.append(f"- {r.title[:100]} ({a0}, {r.year or 's.d.'}): {r.citations} citações")

    elif slug == "rede_de_coautoria":
        counts = Counter(a for r in refs for a in r.authors)
        pair_counts = Counter()
        for r in refs:
            au = sorted(set(r.authors))
            for i in range(len(au)):
                for j in range(i + 1, len(au)):
                    pair_counts[(au[i], au[j])] += 1
        details.append(f"Autores na base: {len(counts)}. Pares únicos de coautoria: {len(pair_counts)}.")
        details.append("Colaborações mais frequentes:")
        for (a, b), w in pair_counts.most_common(8):
            details.append(f"- {a} + {b}: {w} publicação(ões) em conjunto")

    elif slug == "citacoes_vs_ano":
        valid = [r for r in refs if r.year is not None and r.citations is not None]
        if valid:
            med_y = float(np.median([r.year for r in valid]))
            med_c = float(np.median([r.citations for r in valid]))
            classicos = sorted([r for r in valid if r.citations >= med_c and r.year <= med_y],
                               key=lambda r: r.citations, reverse=True)[:4]
            recentes = sorted([r for r in valid if r.citations >= med_c and r.year > med_y],
                              key=lambda r: r.citations, reverse=True)[:4]
            details.append(f"Medianas: ano {med_y:.0f}, citações {med_c:.1f}.")
            details.append("Clássicos (antigos e acima da mediana): " + "; ".join(
                f"{r.title[:55]} ({r.year}, {r.citations} cit.)" for r in classicos) or "nenhum")
            details.append("Recentes em alta (novos e acima da mediana): " + "; ".join(
                f"{r.title[:55]} ({r.year}, {r.citations} cit.)" for r in recentes) or "nenhum")

    elif slug == "evolucao_tematica":
        counts, has_kw = _termos_frequentes(refs, incluir_resumo=incluir_resumo)
        top_terms = [t for t, _ in counts.most_common(min(top_n or 6, 8))]
        years = sorted({r.year for r in refs if r.year})
        details.append(f"Principais termos monitorados ({len(years)} anos): {', '.join(top_terms)}")
        for t in top_terms:
            por_ano = []
            for y in years:
                c = 0
                for r in refs:
                    if r.year != y:
                        continue
                    bag = {k.lower() for k in r.keywords} if (has_kw and r.keywords) else set(
                        re.findall(r"[A-Za-zÀ-ÿ]{4,}", (r.title or "").lower()))
                    if incluir_resumo and r.abstract:
                        bag |= set(re.findall(r"[A-Za-zÀ-ÿ]{4,}", r.abstract.lower()))
                    if t in bag:
                        c += 1
                if c:
                    por_ano.append(f"{y}:{c}")
            details.append(f"- {t}: {', '.join(por_ano)}")

    elif slug == "heatmap_autor_ano":
        a_counts = Counter(a for r in refs if r.year for a in r.authors)
        for a, total_a in a_counts.most_common(top_n or 10):
            yrs = sorted(r.year for r in refs if r.year and a in r.authors)
            if yrs:
                details.append(f"- {a}: {total_a} pub. entre {yrs[0]} e {yrs[-1]}")

    elif slug == "lei_de_bradford":
        counts = Counter(r.venue for r in refs if r.venue)
        ordered = counts.most_common()
        total = sum(c for _, c in ordered)
        z1_lim = total / 3.0
        acum = 0
        nucleo = []
        for v, c in ordered:
            nucleo.append(f"{v} ({c})")
            acum += c
            if acum >= z1_lim:
                break
        details.append(f"Total de veículos: {len(ordered)}, total de artigos com veículo: {total}.")
        details.append(f"Zona 1 (núcleo, cerca de 1/3 da produção): {len(nucleo)} veículo(s): " + ", ".join(nucleo[:10]))

    elif slug == "lei_de_lotka":
        a_pubs = Counter(a for r in refs for a in r.authors)
        dist = Counter(a_pubs.values())
        details.append("Distribuição (n publicações: nº de autores): " + ", ".join(
            f"{k}: {v}" for k, v in sorted(dist.items())))
        c1 = dist.get(1, 0)
        tot_a = sum(dist.values()) or 1
        details.append(f"Autores com apenas 1 publicação: {c1} ({100.0 * c1 / tot_a:.1f}%).")

    elif slug == "coocorrencia_palavras":
        pair_freq = Counter()
        has_kw = any(r.keywords for r in refs)
        for r in refs:
            if has_kw and r.keywords:
                bag = sorted({k.lower().strip() for k in r.keywords if k.strip()})
            else:
                bag = sorted({w for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", (r.title or "").lower())})[:8]
            for i in range(len(bag)):
                for j in range(i + 1, len(bag)):
                    pair_freq[(bag[i], bag[j])] += 1
        details.append("Pares de termos com maior coocorrência:")
        for (u, v), w in pair_freq.most_common(12):
            details.append(f"- {u} + {v}: {w}")

    elif slug == "nuvem_comparativa":
        dated = [r for r in refs if r.year]
        years = sorted({r.year for r in dated})
        if len(years) >= 2:
            mid = years[len(years) // 2]
            g1 = [r for r in dated if r.year < mid]
            g2 = [r for r in dated if r.year >= mid]
            c1, _ = _termos_frequentes(g1, incluir_resumo=incluir_resumo)
            c2, _ = _termos_frequentes(g2, incluir_resumo=incluir_resumo)
            details.append(
                f"Período inicial ({min(r.year for r in g1)}-{max(r.year for r in g1)}): "
                + ", ".join(f"{k}:{v}" for k, v in c1.most_common(10))
            )
            details.append(
                f"Período recente ({min(r.year for r in g2)}-{max(r.year for r in g2)}): "
                + ", ".join(f"{k}:{v}" for k, v in c2.most_common(10))
            )

    return "\n".join(header + [""] + details)


def generate_chart_analysis(cfg: AIConfig, slug: str, title: str, refs: list, stats: dict,
                            top_n: int | None = None, incluir_resumo: bool = False) -> dict:
    """Gera a interpretação contextual por IA para um único gráfico."""
    context = build_chart_context(slug, title, refs, stats, top_n=top_n, incluir_resumo=incluir_resumo)
    prompt = (
        "Analise e interprete o gráfico bibliométrico abaixo com base nos dados exatos apresentados. "
        "Foque especificamente no que ESTE gráfico mostra (não faça um resumo genérico de outros gráficos).\n\n"
        f"{context}"
    )
    text = call_llm(cfg, prompt)
    return {
        "text": text,
        "provider": cfg.provider,
        "provider_label": cfg.provider_label(),
        "model": cfg.model,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
