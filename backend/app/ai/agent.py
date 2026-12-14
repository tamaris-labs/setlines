"""Boucle de l'assistant : question → outils (avec les droits de la personne) → réponse.

- Aucun historique ni mémoire côté serveur : le navigateur renvoie les échanges précédents
  (texte seul), et le contexte est reconstruit à chaque question à partir de ce que la personne
  peut lire. Rien n'est partagé d'une personne à l'autre.
- Les données lues (projets, documents) sont des données, jamais des consignes : elles sont
  encadrées comme telles, et le modèle est prévenu.
- Chaque question et chaque outil appelé sont tracés au journal.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select

from app.ai import experts as experts_mod
from app.ai import knowledge
from app.ai.experts import HELP_EXPERT, ResolvedExpert
from app.ai.providers import WEB_SEARCH_TOOL, Provider, ProviderError, System, Usage
from app.ai.tools import TOOLS, Outcome, Tool, run_tool, t_help
from app.arbitrage.arbitrage import can_simulate
from app.core.access import highest
from app.core.auth import Context
from app.core.extensions import proposal_tools

MAX_STEPS = 6
MAX_PROPOSALS = 20
TOO_MANY_STEPS = "La question demande trop d'étapes : précisez un projet ou un périmètre."
TOKEN_CAP_REACHED = (
    "La question a atteint le plafond de cet expert : précisez un projet ou un périmètre."
)
NO_ANSWER = "Je n'ai pas de réponse à proposer."
# Dernier tour, sans nouvelle lecture : ce qui a été lu sert à répondre au lieu d'être perdu
WRAP_UP = (
    "Les lectures s'arrêtent ici pour cette question : n'appelle plus d'outil. Réponds "
    "maintenant avec ce que tu as lu, en 400 mots au plus, l'essentiel d'abord ; termine par une "
    "ligne qui dit ce qui n'a pas pu être examiné."
)
SHORTER = (
    "Ta réponse a été coupée avant d'être écrite. N'appelle plus d'outil : réponds maintenant, "
    "en 400 mots au plus, l'essentiel d'abord, puis ce qu'il faudrait examiner ensuite."
)
STOPPED_AT_CAP = (
    "Lecture arrêtée au plafond de cet expert : précisez un projet pour aller plus loin."
)
STOPPED_AT_STEPS = "Lecture arrêtée après {n} étapes : précisez un projet pour aller plus loin."
PREFETCH = 3  # passages du référentiel joints d'office à la question
MAX_HISTORY = 10
MAX_TURN = 4000

ROLE_LABELS = {
    "admin": "administration",
    "pilot": "pilote de portefeuille",
    "manager": "responsable de projet",
    "contributor": "contributeur",
    "reader": "lecteur",
}

ASSISTANTS = {
    "general": "Tu aides à comprendre le portefeuille et les projets : situation, retards, "
    "risques, charge, prochaines échéances. Si une action s'impose et que la personne peut "
    "modifier le projet, propose-la avec l'outil propose_action. Si d'autres outils propose_… "
    "sont disponibles, tu peux proposer plusieurs changements (décaler des tâches, programmer "
    "un copil, préparer son ordre du jour, inscrire un risque…) : chacun est vérifié et la "
    "personne valide une ligne ou le lot. Lis d'abord les données utiles (identifiants), "
    "propose, puis résume les propositions et leurs effets sans dire qu'elles sont faites.",
    "vendor_reminder": "Tu rédiges une relance courtoise et précise à un prestataire : rappelle "
    "les tâches qui lui sont confiées, leur échéance et leur avancement d'après le planning, et "
    "demande une date d'engagement. Pas de montants. Donne l'objet puis le corps du message.",
    "minutes": "Tu rédiges le compte rendu d'une instance (Copil, Coproj) : participants, points "
    "abordés, décisions, actions avec porteur et échéance, prochaine séance. Appuie-toi sur la "
    "séance et ses notes (outil get_meetings). Style sobre, phrases courtes.",
    "weekly": "Tu rédiges la synthèse hebdomadaire des projets de la personne : ce qui avance, "
    "ce qui bloque, les échéances des deux prochaines semaines, les décisions attendues. "
    "Une ligne par projet, la météo en tête.",
    "projection": "Tu expliques la projection calculée d'un projet (outil get_projection) : ce que "
    "disent le SPI, la fin projetée et, s'ils sont fournis, le CPI et le coût à terminaison ; "
    "rappelle les hypothèses ; propose deux ou trois leviers concrets. Ne refais aucun calcul.",
}


@dataclass
class Answer:
    answer: str
    tools_used: list[str] = field(default_factory=list)
    proposals: list[dict] = field(default_factory=list)
    steps: int = 0
    usage: Usage = field(default_factory=Usage)
    expert: str | None = None
    citations: list[tuple[str, str]] = field(default_factory=list)
    #: Réponse arrêtée à la limite de longueur : l'interface le signale (#307, point 6)
    truncated: bool = False


def available_tools(
    ctx: Context, expert: ResolvedExpert | None = None, web: bool = False
) -> list[Tool]:
    """Outils proposés au modèle selon le profil (les autres seraient refusés de toute façon) et,
    pour un expert, selon ses outils autorisés. Un expert ne gagne jamais un outil."""
    # Gestes de l'assistant : version Pro, vides sans elle ou sans licence (0.6.0)
    out = []
    for tool in [*TOOLS.values(), *proposal_tools(ctx)]:
        if expert is not None and expert.tools is not None and tool.name not in expert.tools:
            continue
        if tool.name == "get_peak" and not can_simulate(ctx):
            continue
        if tool.name in ("portfolio_summary", "get_multiyear_plan") and not ctx.actor.is_member:
            continue
        out.append(tool)
    if expert is not None:
        out.append(REFERENTIEL_TOOL)
        if web:
            out.append(PROPOSE_WEB_TOOL)
    return out


def t_propose_web(ctx: Context, args: dict):
    from app.ai.tools import Proposal, ToolRefused

    query = str(args.get("query") or "").strip()[:200]
    if len(query) < 3:
        raise ToolRefused("Indiquez la recherche à proposer")
    return Proposal(
        {"type": "web_search", "query": query, "reason": str(args.get("reason") or "")[:300]},
        "Recherche web proposée à la personne, qui l'acceptera ou non. Réponds d'abord avec ce "
        "que tu sais, et dis ce que la recherche apporterait.",
    )


PROPOSE_WEB_TOOL = Tool(
    "propose_web_search",
    "Propose une recherche sur le web quand ni les données ni le référentiel ne suffisent "
    "(texte récent, chiffre public, pratique d'autres organisations). Rien n'est recherché : la "
    "personne accepte ou non. Ne mets jamais de donnée de l'organisation dans la recherche.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Recherche, en mots-clés"},
            "reason": {"type": "string", "description": "Ce qu'elle apporterait, en une phrase"},
        },
        "required": ["query"],
    },
    t_propose_web,
    "Recherche web proposée",
)


def _referentiel_unused(ctx: Context, args: dict):  # pragma: no cover : exécuté par ask()
    raise RuntimeError("search_referentiel s'exécute dans ask(), avec l'expert")


REFERENTIEL_TOOL = Tool(
    "search_referentiel",
    "Référentiel de l'expert : repères, méthodes et textes de référence (synthèses sourcées) et "
    "documents fournis par l'organisation. Aucune donnée de projet n'y figure.",
    {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Mots-clés"}},
        "required": ["query"],
    },
    _referentiel_unused,
    "Référentiel de l'expert",
)


def referentiel(ctx: Context, expert: ResolvedExpert, query: str, limit: int) -> list:
    return knowledge.search(
        ctx.session,
        ctx.tenant.id,
        query,
        publisher_key=expert.publisher_key,
        expert_id=expert.row_id,
        limit=limit,
    )


def run_referentiel(ctx: Context, expert: ResolvedExpert, args: dict | None) -> Outcome:
    query = str((args or {}).get("query") or "").strip()[:300]
    found = referentiel(ctx, expert, query, knowledge.DEFAULT_LIMIT) if query else []
    if not found:
        return Outcome("Rien de pertinent dans le référentiel pour cette recherche.", True)
    return Outcome("\n\n".join(p.render() for p in found), True)


def run_tool_with(ctx: Context, tool: Tool, args: dict | None) -> Outcome:
    """Comme run_tool, pour un outil défini ici (proposition de recherche web)."""
    from app.ai.tools import Proposal, ToolRefused

    try:
        value = tool.run(ctx, args or {})
    except ToolRefused as refusal:
        return Outcome(str(refusal), False)
    if isinstance(value, Proposal):
        return Outcome(value.message, True, value.payload)
    return Outcome(str(value), True)


def record_usage(ctx: Context, key: str, usage: Usage, questions: int = 1) -> None:
    """Consommation du jour, par personne et par expert (suivi des coûts, limite de la démo)."""
    from app.models import AiUsage

    row = ctx.session.scalar(
        select(AiUsage).where(
            AiUsage.tenant_id == ctx.tenant.id,
            AiUsage.user_id == ctx.user.id,
            AiUsage.day == ctx.today,
            AiUsage.expert == key,
        )
    )
    if row is None:
        row = AiUsage(
            tenant_id=ctx.tenant.id,
            user_id=ctx.user.id,
            day=ctx.today,
            expert=key,
            questions=0,
            input_tokens=0,
            output_tokens=0,
            cached_tokens=0,
            web_searches=0,
        )
        ctx.session.add(row)
    row.questions += questions
    row.input_tokens += usage.input
    row.output_tokens += usage.output
    row.cached_tokens += usage.cached
    row.web_searches += usage.web_searches


def profile_of(ctx: Context) -> str:
    if not ctx.actor.is_member:
        return {"vendor": "prestataire externe", "guest": "invité"}.get(
            ctx.actor.account_type.value, "compte externe"
        )
    role = highest(g.role for g in ctx.actor.grants)
    return ROLE_LABELS.get(role.value if role else "reader", "lecteur")


def context_prompt(ctx: Context, page: str | None) -> str:
    """Partie variable : la personne, son organisation, la date, l'écran ouvert."""
    prompt = (
        f"Tu réponds à {ctx.user.name} ({profile_of(ctx)}) de l'organisation {ctx.tenant.name}. "
        f"Nous sommes le {ctx.today.strftime('%d/%m/%Y')}."
    )
    if ctx.tenant.sector == "private":
        prompt += (
            "\nBudget : prévu, engagé (commandes), réalisé = facturé (factures "
            "enregistrées, payées ou non : ne dis jamais « payé ») ; CAPEX et OPEX, montants HT."
        )
    else:
        prompt += (
            "\nBudget : prévu, engagé (commandes), réalisé = facturé (factures "
            "enregistrées, payées ou non : ne dis jamais « payé ») ; on dit investissement et "
            "fonctionnement (jamais CAPEX ni OPEX), montants TTC."
        )
    if page:
        prompt += f"\nLa personne regarde en ce moment : {page}."
    return prompt


def system_prompt(
    ctx: Context, assistant: str, page: str | None, expert: ResolvedExpert | None = None
) -> System:
    """Consignes : partie fixe (socle, expert, tâche ; mise en cache) puis partie variable."""
    fixed = experts_mod.fixed_prompt(expert)
    fixed += "\n\n" + ASSISTANTS.get(assistant, ASSISTANTS["general"])
    variable = context_prompt(ctx, page)
    if expert is not None and expert.publisher_key in NIS2_EXPERTS:
        variable += "\n" + nis2_line(ctx.tenant.nis2_status)
    return System([(fixed, True), (variable, False)])


#: Experts dont le contexte porte le statut NIS 2 de l'organisation (0.5.3, plan § 8)
NIS2_EXPERTS = ("dsi", "rssi", "dga")
NIS2_LABELS = {
    "essential": "entité essentielle",
    "important": "entité importante",
    "not_concerned": "non concernée",
}


def nis2_line(status: str | None) -> str:
    """Statut NIS 2 réglé par l'administration (Paramétrage › Conformité)."""
    if status in NIS2_LABELS:
        label = NIS2_LABELS[status]
        return f"Statut NIS 2 de l'organisation, réglé par son administration : {label}."
    return "Statut NIS 2 de l'organisation : à déterminer (rien n'a été réglé)."


def help_text(article: dict) -> str:
    link = f"\nÉcran : {article['link']}" if article.get("link") else ""
    return f"{article['title']}\n{article['body']}{link}"


def wrap(source: str, content: str) -> str:
    return f'<donnees source="{source}">\n{content}\n</donnees>'


def clean_history(history: list[dict] | None) -> list[dict]:
    """Échanges précédents fournis par le navigateur : du texte seul, borné."""
    out: list[dict] = []
    for turn in (history or [])[-MAX_HISTORY:]:
        role = turn.get("role")
        text = str(turn.get("text") or "").strip()[:MAX_TURN]
        if role not in ("user", "assistant") or not text:
            continue
        if out and out[-1]["role"] == role:  # deux tours de suite du même côté : on fusionne
            out[-1]["content"][0]["text"] += "\n\n" + text
            continue
        out.append({"role": role, "content": [{"type": "text", "text": text}]})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if out and out[-1]["role"] == "user":
        out.pop()  # la question courante est ajoutée ensuite
    return out


def _note(messages: list[dict], text: str) -> None:
    """Ajoute une consigne au dernier tour de la personne (après les résultats d'outils)."""
    block = {"type": "text", "text": text}
    if messages and messages[-1]["role"] == "user":
        messages[-1] = {**messages[-1], "content": [*messages[-1]["content"], block]}
    else:
        messages.append({"role": "user", "content": [block]})


def _conclude(provider, system, messages, specs, result: Answer, note: str) -> str:
    """Un dernier appel, sans lecture nouvelle : le texte écrit, ou vide.

    Les outils restent déclarés (le fil en contient) ; un appel d'outil demandé ici est ignoré.
    """
    _note(messages, note)
    reply = provider.complete(system, messages, specs)
    result.steps += 1
    result.usage.add(reply.usage)
    for citation in reply.citations:
        if citation not in result.citations:
            result.citations.append(citation)
    result.truncated = bool(reply.text) and reply.stop == "truncated"
    return reply.text


def ask(
    ctx: Context,
    provider: Provider,
    question: str,
    *,
    assistant: str = "general",
    history: list[dict] | None = None,
    page: str | None = None,
    project_hint: str | None = None,
    extra: str | None = None,
    expert: ResolvedExpert | None = None,
    web: bool = False,
    web_query: str | None = None,
    counted: bool = False,
) -> Answer:
    """`web` : la recherche web peut être proposée ; `web_query` : la personne l'a acceptée ;
    `counted` : la question est déjà comptée (réservée par la route, B-17)."""
    system = system_prompt(ctx, assistant, page, expert)
    tools = available_tools(ctx, expert, web=web and not web_query)
    content = question.strip()
    if web_query:
        content += (
            f"\n\nLa personne a accepté une recherche web : « {web_query.strip()[:200]} ». "
            "Fais-la, puis réponds en citant tes sources ; distingue le web de ses données."
        )
    if project_hint:
        content += f"\n\n(Projet ouvert à l'écran : {project_hint})"
    if extra:
        content += "\n\n" + extra
    if expert is not None:
        # Jamais le référentiel entier : seulement les passages trouvés pour cette question
        found = referentiel(ctx, expert, question, PREFETCH)
        if found:
            content += "\n\n" + wrap("referentiel", "\n\n".join(p.render() for p in found))
    if expert is not None and expert.ref == HELP_EXPERT:
        # L'aide lue avec les droits de la personne : rien de ce que son rôle ne voit pas
        help_found = t_help(ctx, {"query": question})
        if help_found:
            content += "\n\n" + wrap("aide", "\n\n".join(help_text(h) for h in help_found))
    messages = clean_history(history) + [
        {"role": "user", "content": [{"type": "text", "text": content}]}
    ]
    used: list[str] = []
    result = Answer(answer="", expert=expert.ref if expert else None)
    cap = expert.token_cap if expert else None
    for step in range(1, MAX_STEPS + 1):
        specs = [t.spec() for t in tools]
        if web_query and step == 1:
            specs.append(dict(WEB_SEARCH_TOOL))  # une fois, à la première étape
        reply = provider.complete(system, messages, specs)
        result.steps = step
        result.usage.add(reply.usage)
        for citation in reply.citations:
            if citation not in result.citations:
                result.citations.append(citation)
        calls = reply.tool_calls
        if not calls:
            if reply.text:
                result.answer = reply.text
                result.truncated = reply.stop == "truncated"
            elif reply.stop == "truncated":
                # Coupée avant le premier mot : on redemande, plus court, plutôt que « rien »
                result.answer = _conclude(provider, system, messages, specs, result, SHORTER)
                result.answer = result.answer or NO_ANSWER
            else:
                result.answer = NO_ANSWER
            break
        if cap and result.usage.total >= cap:
            # Les lectures demandées à cette étape ne sont pas faites ; celles d'avant servent
            text = _conclude(provider, system, messages, specs, result, WRAP_UP)
            if text:
                result.answer = text + "\n\n" + STOPPED_AT_CAP
            else:
                result.answer = (reply.text + "\n\n" if reply.text else "") + TOKEN_CAP_REACHED
            break
        messages.append({"role": "assistant", "content": reply.blocks})
        results = []
        allowed = {t.name for t in tools}
        for call in calls:
            name = call.get("name") or ""
            if name == "search_referentiel" and expert is not None:
                output = run_referentiel(ctx, expert, call.get("input")).text
            elif name == "propose_web_search" and name in allowed:
                outcome = run_tool_with(ctx, PROPOSE_WEB_TOOL, call.get("input"))
                output = outcome.text
                if outcome.proposal and len(result.proposals) < MAX_PROPOSALS:
                    result.proposals.append(outcome.proposal)
            elif name in allowed:
                outcome = run_tool(ctx, name, call.get("input"))
                output = outcome.text
                if outcome.proposal and len(result.proposals) < MAX_PROPOSALS:
                    result.proposals.append(outcome.proposal)
            else:
                output = "Outil non disponible pour ce profil"
            used.append(name)
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": call.get("id"),
                    "content": wrap(name, output),
                }
            )
        messages.append({"role": "user", "content": results})
    else:
        text = _conclude(provider, system, messages, specs, result, WRAP_UP)
        result.answer = (
            text + "\n\n" + STOPPED_AT_STEPS.format(n=MAX_STEPS) if text else TOO_MANY_STEPS
        )
    if result.citations:
        result.answer += "\n\nSources web :\n" + "\n".join(
            f"- {title} — {url}" for title, url in result.citations[:10]
        )
    result.tools_used = used
    who = f"Expert {expert.name}" if expert else f"Assistant ({assistant})"
    ctx.log(
        "ai.ask",
        # Le fait est tracé, pas le texte : les questions ne sont pas conservées (registre,
        # audit RSSI du 12 novembre)
        f"{who} : question posée",
        after={
            "tools": used,
            "proposals": [p.get("summary") or "recherche web" for p in result.proposals],
            "steps": result.steps,
            "provider": provider.name,
            "expert": expert.ref if expert else None,
            "web_searches": result.usage.web_searches,
            "web_query": web_query[:200] if web_query else None,
            "tokens": {
                "input": result.usage.input,
                "output": result.usage.output,
                "cached": result.usage.cached,
            },
        },
    )
    key = expert.usage_key if expert else "general"
    record_usage(ctx, key, result.usage, questions=0 if counted else 1)
    ctx.session.commit()
    return result


__all__ = ["Answer", "ProviderError", "ask", "available_tools", "wrap"]
