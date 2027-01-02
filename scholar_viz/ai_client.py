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

from . import __version__
from .countries import aggregate_citations_by_country
from .visualize import STOPWORDS, _termos_frequentes

PROVIDERS = {
    "openai": {
        "label": "OpenAI (ChatGPT)",
        "kind": "openai",
        "base_url": "https://api.openai.com/v1/chat/completions",
        "models_url": "https://api.openai.com/v1/models",
        "default_model": "gpt-6.2-sol",
        "models": [
            "gpt-6.2-sol",
            "gpt-6.3-astra",
            "gpt-6.1-terra",
            "gpt-6-luna",
            "gpt-5.6-sol",
            "gpt-5.6-luna",
            "gpt-oss-120b",
            "gpt-oss-20b",
        ],
        "requires_key": True,
        "key_hint": "sk-...",
    },
    "anthropic": {
        "label": "Anthropic (Claude)",
        "kind": "anthropic",
        "base_url": "https://api.anthropic.com/v1/messages",
        "models_url": "https://api.anthropic.com/v1/models",
        "default_model": "claude-sonnet-5-6",
        "models": [
            "claude-sonnet-5-6",
            "claude-opus-5-6",
            "claude-haiku-5-5",
            "claude-fable-5-2",
            "claude-sonnet-4-6",
            "claude-opus-4-8",
            "claude-haiku-4-5-20251001",
        ],
        "requires_key": True,
        "key_hint": "sk-ant-...",
    },
    "gemini": {
        "label": "Google (Gemini)",
        "kind": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/models",
        "models_url": "https://generativelanguage.googleapis.com/v1beta/models",
        "default_model": "gemini-3.8-flash",
        "models": [
            "gemini-3.8-flash",
            "gemini-helium",
            "gemini-4-neon",
            "gemini-4-carbon",
            "gemini-3.5-flash-lite",
        ],
        "requires_key": True,
        "key_hint": "AIza...",
    },
    "deepseek": {
        "label": "DeepSeek",
        "kind": "openai",
        "base_url": "https://api.deepseek.com/chat/completions",
        "models_url": "https://api.deepseek.com/models",
        "default_model": "deepseek-flash",
        "models": [
            "deepseek-flash",
            "deepseek-v4-pro",
        ],
        "requires_key": True,
        "key_hint": "sk-...",
    },
    "qwen": {
        "label": "Qwen (DashScope)",
        "kind": "openai",
        "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions",
        "models_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/models",
        "default_model": "qwen3.6-plus",
        "models": [
            "qwen3.6-plus",
            "qwen3.7-max",
            "qwen3.6-flash",
            "qwen-plus",
            "qwen-max",
        ],
        "requires_key": True,
        "key_hint": "sk-...",
    },
    "maritaca": {
        "label": "Maritaca AI (Sabiá)",
        "kind": "openai",
        "base_url": "https://chat.maritaca.ai/api/chat/completions",
        "models_url": "https://chat.maritaca.ai/api/models",
        "default_model": "S5.1",
        "models": [
            "S5.1",
            "S5.1-br-sp",
            "S5-nano",
            "S5-br-sp",
            "sabia-4-thinking",
        ],
        "requires_key": True,
        "key_hint": "chave Maritaca...",
    },
    "groq": {
        "label": "Groq",
        "kind": "openai",
        "base_url": "https://api.groq.com/openai/v1/chat/completions",
        "models_url": "https://api.groq.com/openai/v1/models",
        "default_model": "openai/gpt-oss-120b",
        "models": [
            "openai/gpt-oss-120b",
            "openai/gpt-oss-20b",
            "qwen/qwen3.8-27b",
            "llama-3.3-70b-versatile",
        ],
        "requires_key": True,
        "key_hint": "gsk_...",
    },
    "openrouter": {
        "label": "OpenRouter",
        "kind": "openai",
        "base_url": "https://openrouter.ai/api/v1/chat/completions",
        "models_url": "https://openrouter.ai/api/v1/models",
        "default_model": "openai/gpt-6.2-sol",
        "models": [
            "openai/gpt-6.2-sol",
            "anthropic/claude-sonnet-5-6",
            "google/gemini-3.8-flash",
            "deepseek/deepseek-v4-pro",
            "qwen/qwen3.7-max",
        ],
        "requires_key": True,
        "key_hint": "sk-or-...",
    },
    "custom": {
        "label": "Outro (compatível OpenAI / Ollama)",
        "kind": "openai",
        "base_url": "http://localhost:11434/v1/chat/completions",
        "models_url": "http://localhost:11434/v1/models",
        "default_model": "llama3.1",
        "models": ["llama3.1", "qwen3.6", "mistral"],
        "requires_key": False,
        "key_hint": "opcional para local",
    },
}

_NON_CHAT_PATTERNS = re.compile(
    r"(embedding|embed|whisper|tts|audio|speech|transcribe|dall-e|gpt-image|"
    r"imagen|veo|sora|moderation|realtime|rerank|babbage|davinci|aqa|"
    r"prompt-guard|safeguard|robotics|computer-use-preview)",
    re.IGNORECASE,
)

_OPENAI_MODERN_TOKEN_RE = re.compile(
    r"^(o[1-9]|gpt-5|gpt-6|gpt-7|gpt-8|gpt-9|gpt-oss|chatgpt-5|chatgpt-6)",
    re.IGNORECASE,
)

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
    model: str = "gpt-6.2-sol"
    api_key: str = ""
    base_url: str = ""
    remember_key: bool = False
    extra: dict = field(default_factory=dict)

    def resolved_endpoint(self) -> str:
        spec = PROVIDERS.get(self.provider, PROVIDERS["custom"])
        url = (self.base_url or spec["base_url"]).strip()
        if spec["kind"] == "openai" and url and not url.rstrip("/").endswith("/chat/completions"):
            if url.rstrip("/").endswith("/v1") or url.rstrip("/").endswith("/api"):
                url = url.rstrip("/") + "/chat/completions"
        return url

    def resolved_models_endpoint(self) -> str:
        spec = PROVIDERS.get(self.provider, PROVIDERS["custom"])
        if self.provider != "custom" and not (self.base_url or "").strip():
            return spec.get("models_url", "")
        url = (self.base_url or spec["base_url"]).strip().rstrip("/")
        if spec["kind"] == "gemini":
            return url
        if spec["kind"] == "anthropic":
            return re.sub(r"/messages$", "/models", url) if url.endswith("/messages") else spec.get("models_url", "")
        if url.endswith("/chat/completions"):
            return url[: -len("/chat/completions")] + "/models"
        if url.endswith("/models"):
            return url
        return url + "/models"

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


def _http_request_json(url: str, headers: dict, payload: dict | None = None,
                       method: str = "POST", timeout: int = 45) -> dict:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=body, method=method)
    if payload is not None:
        req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", f"ScholarViz/{__version__} (+https://github.com/moisescostapinto/scholar-viz)")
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
        raise RuntimeError(f"Erro HTTP {exc.code} do provedor: {(detail or exc.reason)[:350]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Falha de conexão com a API de IA: {exc.reason}") from exc


def _http_post_json(url: str, headers: dict, payload: dict, timeout: int = 45) -> dict:
    return _http_request_json(url, headers, payload=payload, method="POST", timeout=timeout)


def _http_get_json(url: str, headers: dict, timeout: int = 15) -> dict:
    return _http_request_json(url, headers, payload=None, method="GET", timeout=timeout)


def _version_sort_key(model_id: str) -> tuple:
    """Ordena modelos colocando versões mais recentes e principais primeiro."""
    low = model_id.lower()
    nums = [int(x) for x in re.findall(r"\d+", low)[:3]]
    nums += [0] * (3 - len(nums))
    preferred = 1 if any(k in low for k in ("astra", "sol", "opus", "sonnet", "helium", "neon", "carbon", "flash", "pro", "max", "plus", "s5.1", "sabia")) else 0
    return (nums[0], nums[1], nums[2], preferred, low)


def fetch_available_models(cfg: AIConfig, timeout: int = 15) -> list[str]:
    """Consulta os modelos ativos diretamente na API do provedor configurado."""
    spec = PROVIDERS.get(cfg.provider, PROVIDERS["custom"])
    kind = spec["kind"]
    api_key = (cfg.api_key or "").strip()
    url = cfg.resolved_models_endpoint()
    if not url:
        return list(spec["models"])

    # OpenRouter publica lista de modelos sem exigir chave
    needs_key = spec.get("requires_key", True) and cfg.provider != "openrouter"
    if needs_key and not api_key:
        raise ValueError(f"Informe a API key para {spec['label']} antes de buscar os modelos.")

    if kind == "anthropic":
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
        data = _http_get_json(url, headers, timeout=timeout)
        raw_ids = [item.get("id", "") for item in (data.get("data") or []) if isinstance(item, dict)]
    elif kind == "gemini":
        sep = "&" if "?" in url else "?"
        full_url = f"{url}{sep}key={urllib.parse.quote(api_key, safe='')}"
        data = _http_get_json(full_url, {}, timeout=timeout)
        raw_ids = []
        for item in (data.get("models") or []):
            if not isinstance(item, dict):
                continue
            methods = item.get("supportedGenerationMethods") or []
            if methods and "generateContent" not in methods:
                continue
            name = (item.get("name") or "").strip()
            if name.startswith("models/"):
                name = name[len("models/"):]
            if name:
                raw_ids.append(name)
    else:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        data = _http_get_json(url, headers, timeout=timeout)
        items = data.get("data") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        raw_ids = [
            (item.get("id") or item.get("name") or "").strip()
            for item in (items or [])
            if isinstance(item, dict)
        ]

    cleaned = []
    seen = set()
    for mid in raw_ids:
        if not mid or mid in seen:
            continue
        if _NON_CHAT_PATTERNS.search(mid):
            continue
        seen.add(mid)
        cleaned.append(mid)

    if not cleaned:
        raise RuntimeError(f"A API de {spec['label']} não retornou modelos compatíveis.")

    # Mantém IDs mais recentes no topo e evita listas gigantescas ilegíveis no dropdown
    cleaned.sort(key=_version_sort_key, reverse=True)
    return cleaned[:120]


def _uses_max_completion_tokens(provider: str, model: str) -> bool:
    if provider == "openai" and _OPENAI_MODERN_TOKEN_RE.search(model or ""):
        return True
    return False


def _post_openai_compatible_adaptive(url: str, headers: dict, model: str,
                                     system_prompt: str, user_prompt: str,
                                     max_tokens: int, provider: str,
                                     timeout: int = 45) -> dict:
    """Envia requisição compatível com OpenAI adaptando parâmetros para modelos novos.

    Trata diferenças de modelos mais recentes:
    - max_completion_tokens vs max_tokens (GPT-5+, GPT-6+, série o1/o3/o4, gpt-oss)
    - Omissão de temperature em modelos de raciocínio que rejeitam temperatura customizada
    """
    use_mct = _uses_max_completion_tokens(provider, model)
    send_temp = not (use_mct or "reasoner" in (model or "").lower())

    for _attempt in range(3):
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if use_mct:
            payload["max_completion_tokens"] = max_tokens
        else:
            payload["max_tokens"] = max_tokens
        if send_temp:
            payload["temperature"] = 0.35

        try:
            return _http_post_json(url, headers, payload, timeout=timeout)
        except RuntimeError as exc:
            msg = str(exc).lower()
            changed = False
            if "400" in msg:
                if not use_mct and "max_completion_tokens" in msg:
                    use_mct = True
                    changed = True
                elif use_mct and "max_completion_tokens" in msg and "unsupported" in msg:
                    use_mct = False
                    changed = True
                if send_temp and "temperature" in msg:
                    send_temp = False
                    changed = True
            if not changed:
                raise
    raise RuntimeError("Não foi possível ajustar os parâmetros da API para este modelo.")


def call_llm(cfg: AIConfig, user_prompt: str, system_prompt: str = SYSTEM_PROMPT,
             max_tokens: int = 1400, timeout: int = 45) -> str:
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
        # Ignora blocos internos de raciocínio ("thought": true) para manter só a análise final
        text = "\n".join(
            p.get("text", "") for p in parts
            if isinstance(p, dict) and not p.get("thought", False)
        ).strip()
        if not text:
            raise RuntimeError("A API do Gemini retornou uma resposta vazia.")
        return _sanitize_text(text)

    # Padrão compatível com OpenAI (OpenAI, DeepSeek, Qwen, Maritaca, Groq, OpenRouter, custom)
    url = cfg.resolved_endpoint()
    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = _post_openai_compatible_adaptive(
        url, headers, model, system_prompt, user_prompt,
        max_tokens=max_tokens, provider=cfg.provider, timeout=timeout,
    )
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"A API de {spec['label']} não retornou escolhas.")
    msg = choices[0].get("message") or {}
    content = msg.get("content", "")
    if isinstance(content, list):
        content = "\n".join(
            p.get("text", "") for p in content
            if isinstance(p, dict) and p.get("type", "text") == "text"
        )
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
        max_tokens=200,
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

    elif slug == "autores_mais_citados":
        cit_autor = Counter()
        for r in refs:
            if r.citations:
                for a in r.authors:
                    cit_autor[a] += r.citations
        details.append(f"Total de citações acumuladas (por autoria): {sum(cit_autor.values())}")
        details.append("Autores mais citados:")
        for a, c in cit_autor.most_common(top_n or 10):
            details.append(f"- {a}: {c} citações")

    elif slug == "citacoes_por_ano":
        by_year = Counter()
        for r in refs:
            if r.year and r.citations is not None:
                by_year[r.year] += r.citations
        ordered = sorted(by_year.items())
        if top_n and len(ordered) > top_n:
            ordered = ordered[-top_n:]
        details.append("Total de citações por ano de publicação:")
        for y, c in ordered:
            details.append(f"- {y}: {c} citações")

    elif slug in ("citacoes_por_pais", "mapa_citacoes_pais"):
        agg, identified, total_refs = aggregate_citations_by_country(refs)
        ordered = sorted(agg.values(), key=lambda x: x["citations"], reverse=True)
        details.append(f"Cobertura geográfica: {identified} de {total_refs} trabalhos com país identificado")
        details.append("Citações por país (com trabalho mais citado e autor):")
        for e in ordered[: (top_n or 12)]:
            details.append(
                f"- {e['name']}: {e['citations']} citações em {e['papers']} trabalho(s); "
                f"mais citado: \"{e['top_title'][:70]}\" ({e['top_author']}, {e['top_citations']} cit.)"
            )

    elif slug == "termos_mais_citados":
        has_kw = any(r.keywords for r in refs)
        term_cit = Counter()
        for r in refs:
            if not r.citations:
                continue
            if has_kw and r.keywords:
                bag = {k.lower().strip() for k in r.keywords if k.strip()}
            else:
                bag = {w for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", (r.title or "").lower())
                       if w not in STOPWORDS}
            if incluir_resumo and getattr(r, "abstract", ""):
                bag |= {w for w in re.findall(r"[A-Za-zÀ-ÿ]{4,}", r.abstract.lower())
                        if w not in STOPWORDS}
            for t in bag:
                term_cit[t] += r.citations
        details.append("Termos com maior soma de citações:")
        for t, c in term_cit.most_common(top_n or 15):
            details.append(f"- {t}: {c} citações")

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
