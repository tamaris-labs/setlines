"""Dossier d'un projet ou d'un programme en PDF (demande du 24/11, 0.3.0).

Le dossier le plus complet que la personne peut lire : fiche, jalons, météos, planning, budget,
risques, décisions, documents et journal. Chaque partie vient de la fonction de lecture de la
route correspondante, avec les droits de la personne : une partie qu'elle ne lit pas est absente
(budget sans les montants, risques et météos passées selon le rôle), jamais vidée en silence.

Programme : la partie consolidée (sous-projets lisibles, leur météo, leurs montants si elle les
voit ; un sous-projet confidentiel compte, sans son nom) puis, sur demande, le dossier de chacun
des sous-projets qu'elle lit. Invités et prestataires n'exportent pas (cahier des charges, 8 bis).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Response

from app.core.auth import Context, Ctx
from app.core.codes import with_code as coded
from app.core.i18n import lang_of
from app.core.pdf import PDF_TYPE, Cell, Pdf, response_headers, say
from app.core.richtext import plain
from app.models import Project
from app.projects.projects import FICHE, detail, forbidden, project_for

router = APIRouter(prefix="/api", tags=["dossiers"])

#: Garde-fou : au-delà, le dossier d'un programme s'arrête et le dit
MAX_PROJECTS = 60


def day(value: date | datetime | None) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        value = value.date()
    return value.strftime("%d/%m/%Y")


def amount(value: float | None) -> str:
    if value is None:
        return ""
    return f"{value:,.0f} €".replace(",", " ")


def percent(value: int | None) -> str:
    return "" if value is None else f"{value} %"


class Writer:
    """Écrit un ou plusieurs projets dans le même PDF, dans la langue de la personne."""

    def __init__(self, ctx: Context, pdf: Pdf) -> None:
        self.ctx, self.pdf = ctx, pdf
        self.lang = lang_of(ctx.user)
        self.count = 0

    def s(self, text: str, **values) -> str:
        return say(self.lang, text, **values)

    def weather(self, value: str | None) -> Cell:
        label = {"calm": "Calme", "swell": "Houle", "rough": "Grosse mer"}.get(value or "", "")
        return Cell(self.s(label) if label else "", sea=value)

    def status(self, value: str) -> str:
        return self.s(
            {
                "draft": "En préparation",
                "active": "En cours",
                "suspended": "Suspendu",
                "done": "Terminé",
                "stopped": "Arrêté",
            }.get(value, value)
        )

    # --- Un projet ---

    def project(self, project: Project, with_children: bool, top: bool) -> None:
        ctx, pdf, s = self.ctx, self.pdf, self.s
        access = ctx.access(project.id)
        self.count += 1
        if not top:
            pdf.new_page()
        d = detail(ctx, project)
        pdf.heading(coded(d.code, d.name), 0 if top else 1)
        if d.breadcrumb:
            pdf.note(" › ".join(coded(b.code, b.name) for b in d.breadcrumb))
        last = d.weather_history[0] if d.weather_history else None
        pdf.facts(
            [
                (s("État"), self.status(d.status)),
                (s("Météo"), self.weather(d.weather).text),
                (
                    s("Dernier point"),
                    f"{day(last.created_at)} · {last.author or ''}" if last else None,
                ),
                (s("Avancement"), percent(d.progress)),
                (s("Début"), day(d.start_date)),
                (s("Fin prévue"), day(d.end_date)),
                (s("Responsable"), d.manager),
                (s("Commanditaire"), d.sponsor_name),
                (s("Type"), d.type_name),
                (s("Méthode"), self.method(d)),
                (s("Thèmes"), ", ".join(t.name for t in d.themes)),
                (s("Portefeuille"), d.portfolio.name if d.portfolio else None),
                (s("Budget prévu"), amount(d.budget_planned)),
                (s("Engagé"), amount(d.budget_committed)),
                (s("Réalisé"), amount(d.budget_spent)),
                (s("Client"), d.client_name),
                (s("Recette prévue"), amount(d.revenue_planned)),
                *self.reference(d),
            ]
        )
        if d.objective:
            pdf.heading(s("Description et objectif"), 2)
            pdf.paragraph(plain(d.objective))
        if last and last.comment:
            pdf.heading(s("Dernière météo"), 2)
            pdf.paragraph(plain(last.comment))
        children = self.children(project, d)
        if not d.children and d.status == "active":
            self.projection(project, access)
        self.crew(project)
        self.milestones(d)
        self.weathers(d)
        self.plan(project)
        if access.can_see_amounts and not access.vendor_view:
            self.budget(project, access)
        self.risks(d)
        self.decisions(project)
        self.files(project, access)
        self.journal(project)
        if with_children:
            for child in children:
                if self.count >= MAX_PROJECTS:
                    pdf.new_page()
                    pdf.note(s("Dossier arrêté à {n} projets.", n=MAX_PROJECTS))
                    return
                self.project(child, True, False)

    def method(self, d) -> str:
        if d.simple:
            return self.s("Projet simple")
        return {"waterfall": self.s("Par phases"), "scrum": "Scrum", "kanban": "Kanban"}.get(
            d.method, d.method
        )

    def reference(self, d) -> list[tuple[str, object]]:
        """Référence figée au lancement : dates, et budget à qui voit les montants."""
        ref = d.reference or {}
        if not ref.get("end_date"):
            return []
        start = ref.get("start_date")
        dates = f"{day(date.fromisoformat(start)) if start else ''} -> "
        dates += day(date.fromisoformat(ref["end_date"]))
        return [
            (self.s("Référence du lancement"), dates),
            (self.s("Budget de la référence"), amount(ref.get("budget_planned"))),
        ]

    def projection(self, project: Project, access) -> None:
        """Fin et coût projetés au rythme constaté, comme l'onglet Synthèse."""
        from app.core.i18n import translate
        from app.projects.projection import projection_of

        try:
            out = projection_of(self.ctx, project, access)
        except HTTPException:
            return
        if out.forecast_end is None and out.estimate_at_completion is None:
            return
        s = self.s
        self.pdf.heading(s("Projection"), 1)
        self.pdf.facts(
            [
                (s("Fin projetée"), day(out.forecast_end)),
                (s("Coût projeté à terminaison"), amount(out.estimate_at_completion)),
                (s("Constat"), translate(out.verdict, self.lang)),
            ]
        )

    def crew(self, project: Project) -> None:
        from app.organisation.crew import crew_out

        members = crew_out(self.ctx, project).members
        if not members:
            return
        s = self.s
        roles = {
            "reader": "Lecteur",
            "contributor": "Contributeur",
            "manager": "Responsable",
            "pilot": "Pilote",
            "admin": "Administrateur",
        }
        self.pdf.heading(s("Équipe"), 1)
        rows = [
            [
                m.user.name if m.user else m.team.name if m.team else "",
                s(roles.get(m.role, m.role)),
                m.company.name if m.company else "",
            ]
            for m in members
        ]
        self.pdf.table([s("Personne"), s("Rôle"), s("Entreprise")], rows, [4, 2, 3])

    def children(self, project: Project, d) -> list[Project]:
        """Partie consolidée d'un programme ; rend les sous-projets que la personne lit."""
        from app.portfolio.api import visible_children

        if not d.children:
            return []
        s = self.s
        self.pdf.heading(s("Sous-projets"), 1)
        rows, hidden = [], 0
        for c in d.children:
            if c.masked:
                hidden += 1
                continue
            rows.append(
                [
                    c.code or "",
                    c.name,
                    self.weather(c.weather),
                    self.status(c.status),
                    percent(c.progress),
                    day(c.end_date),
                    amount(c.budget_planned),
                    amount(c.budget_committed),
                ]
            )
        headers = [s("Code"), s("Projet"), s("Météo"), s("État"), s("Avancement"), s("Fin prévue")]
        self.pdf.table(
            [*headers, s("Budget prévu"), s("Engagé")],
            rows,
            [0.9, 3.4, 1.5, 1.5, 1.3, 1.4, 1.6, 1.6],
        )
        if hidden:
            self.pdf.note(s("{n} sous-projet(s) confidentiel(s) : comptés, sans détail.", n=hidden))
        return [c for c in visible_children(self.ctx, project) if self.ctx.access(c.id).can_read]

    def milestones(self, d) -> None:
        if not d.milestones:
            return
        s = self.s
        self.pdf.heading(s("Jalons"), 1)
        rows = []
        for m in sorted(d.milestones, key=lambda m: m.due_date):
            state = s("Atteint") if m.done else s("Menacé") if m.late else ""
            if not m.done and m.overdue:
                state = s("En retard")
            name = f"{m.name} ({s('date protégée')})" if m.protected else m.name
            rows.append([m.code or "", name, day(m.due_date), day(m.planned_date), state])
        self.pdf.table(
            [s("Code"), s("Jalon"), s("Date due"), s("Prévu"), s("État")],
            rows,
            [0.9, 4.5, 1.5, 1.5, 1.5],
        )

    def weathers(self, d) -> None:
        if not d.weather_history:
            return
        s = self.s
        self.pdf.heading(s("Météos"), 1)
        rows = [
            [day(w.created_at), self.weather(w.weather), plain(w.comment or "")[:600], w.author]
            for w in d.weather_history
        ]
        self.pdf.table([s("Date"), s("Météo"), s("Commentaire"), s("Par")], rows, [1.3, 1.5, 6, 2])

    def plan(self, project: Project) -> None:
        from app.planning.plan import plan_out

        out = plan_out(self.ctx, project)
        if not out.tasks:
            return
        s = self.s
        self.pdf.heading(s("Planning"), 1)
        depth: dict[uuid.UUID, int] = {}
        for t in out.tasks:
            depth[t.id] = depth.get(t.parent_id, -1) + 1 if t.parent_id else 0
        rows = []
        for t in out.tasks:
            name = "   " * depth[t.id] + t.name
            if t.kind == "milestone":
                name += f" ({s('jalon')})"
            rows.append(
                [
                    t.code or "",
                    Cell(name, bold=t.kind == "phase"),
                    day(t.start_date),
                    day(t.end_date),
                    percent(t.progress),
                    t.owner or "",
                ]
            )
        headers = [s("Code"), s("Tâche"), s("Début"), s("Fin"), s("Avancement"), s("Responsable")]
        self.pdf.table(headers, rows, [0.9, 5.4, 1.4, 1.4, 1.3, 2.3])

    def budget(self, project: Project, access) -> None:
        from app.budget.budget import budget_out

        out = budget_out(self.ctx, project, access)
        s = self.s
        self.pdf.heading(s("Budget"), 1)
        self.pdf.facts(
            [
                (f"{s('Prévu')} ({out.unit})", amount(out.planned)),
                (s("Engagé"), amount(out.committed)),
                (s("Réalisé"), amount(out.spent)),
            ]
        )
        if out.lines:
            rows = [
                [
                    out.labels.get(line.section, line.section),
                    line.fiscal_year,
                    line.label,
                    amount(line.amount),
                    amount(line.committed),
                ]
                for line in out.lines
            ]
            headers = [s("Section"), s("Exercice"), s("Ligne"), s("Prévu"), s("Engagé")]
            self.pdf.table(headers, rows, [2, 1.2, 5, 1.6, 1.6])
        if out.orders:
            rows = [
                [
                    o.number,
                    day(o.ordered_on),
                    o.label,
                    (o.company or {}).get("name", ""),
                    amount(o.amount),
                    amount(o.invoiced),
                ]
                for o in out.orders
            ]
            headers = [s("Commande"), s("Date"), s("Objet"), s("Fournisseur")]
            self.pdf.table(
                [*headers, s("Montant"), s("Facturé")], rows, [1.4, 1.3, 4, 2.4, 1.6, 1.6]
            )

    def risks(self, d) -> None:
        if not d.risks:
            return
        s = self.s
        self.pdf.heading(s("Risques"), 1)
        rows = [
            [
                r.code or "",
                r.label,
                r.criticality,
                plain(r.action or "")[:400],
                day(r.due_date),
                s("Clos") if r.closed else s("Ouvert"),
            ]
            for r in sorted(d.risks, key=lambda r: (r.closed, -r.criticality))
        ]
        headers = [s("Code"), s("Risque"), s("Criticité"), s("Action"), s("Échéance"), s("État")]
        self.pdf.table(headers, rows, [0.9, 3.6, 1.1, 4.1, 1.4, 1.1])

    def decisions(self, project: Project) -> None:
        from app.governance.instances import register

        try:
            rows = register(project.id, self.ctx)
        except HTTPException:
            return
        if not rows:
            return
        s = self.s
        self.pdf.heading(s("Décisions"), 1)
        lines = [
            [
                r.code or "",
                day(r.decided_on),
                plain(r.text)[:800] + (f" ({s('remplacée')})" if r.replaced else ""),
                r.meeting or "",
                r.author or "",
            ]
            for r in rows
        ]
        self.pdf.table(
            [s("Code"), s("Date"), s("Décision"), s("Instance"), s("Par")],
            lines,
            [1, 1.3, 6.3, 2.0, 1.9],
        )

    def files(self, project: Project, access) -> None:
        from app.collaboration.files import files_out

        if access.vendor_view:
            return
        out = files_out(self.ctx, project, access)
        if not out.files:
            return
        s = self.s
        folders = {f.id: f.name for f in out.folders}
        self.pdf.heading(s("Documents"), 1)
        rows = [
            [
                f.filename,
                folders.get(f.folder_id, "") if f.folder_id else "",
                f"v{f.version}",
                f.author,
                day(f.created_at),
            ]
            for f in out.files
        ]
        headers = [s("Document"), s("Dossier"), s("Version"), s("Déposé par"), s("Le")]
        self.pdf.table(headers, rows, [5, 2.5, 1, 2, 1.3])

    def journal(self, project: Project) -> None:
        from app.projects.projects import project_activity

        rows = project_activity(project.id, self.ctx)
        if not rows:
            return
        s = self.s
        self.pdf.heading(s("Journal"), 1)
        lines = [[day(r.created_at), r.summary, r.author or ""] for r in rows]
        self.pdf.table([s("Date"), s("Événement"), s("Par")], lines, [1.3, 8, 2])


def project_pdf(ctx: Context, project_id: uuid.UUID, children: bool) -> tuple[bytes, Project]:
    ctx.require_member()
    project, access = project_for(ctx, project_id, "read", FICHE)
    if access.vendor_view:
        raise forbidden()
    lang = lang_of(ctx.user)
    title = say(lang, "Dossier · {name}", name=project.name)
    pdf = Pdf(title, lang=lang)
    pdf.note(
        say(lang, "Édité le {d}, avec les droits de {who}.", d=day(ctx.today), who=ctx.user.name)
    )
    Writer(ctx, pdf).project(project, children, True)
    return pdf.output(), project


@router.get("/projects/{project_id}/dossier.pdf")
def project_dossier(project_id: uuid.UUID, ctx: Ctx, children: bool = False) -> Response:
    """Dossier du projet ; pour un programme, `children=true` y ajoute celui de chaque
    sous-projet que la personne lit."""
    from app.arbitrage.workbooks import slug
    from app.core.exports import trace

    content, project = project_pdf(ctx, project_id, children)
    kind = "programme-pdf" if project.children else "project-pdf"
    trace(ctx, kind, project)
    stem = "dossier-" + (slug(project.name) or "projet")
    return Response(
        content, media_type=PDF_TYPE, headers=response_headers(f"{stem}-{ctx.today.isoformat()}")
    )
