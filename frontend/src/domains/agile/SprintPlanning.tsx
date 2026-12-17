import { tr } from '../../lib/i18n'
import { itemBox } from '../../components/ui/Card'
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type DragEvent } from "react";

import {
  api,
  type AgileData,
  type SprintItem,
  type StoryItem,
  type StoryStatus,
  type TaskLine,
} from "../../api";
import { backlogOf, kindLabel, statusLabel } from "../../lib/agile";
import { usePhone } from "../../lib/breakpoint";
import { cn } from "../../lib/cn";
import { frDate } from "../../lib/instances";
import { TaskLines } from "../../components/TaskLines";
import { Badge } from "../../components/ui/Badge";
import { CodeMark } from "../../components/ui/CodeMark";
import { Initials } from "../../components/ui/Initials";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { Select } from "../../components/ui/Field";
import { Segmented } from "../../components/ui/Tabs";
import { toast } from "../../components/ui/toast";

type Run = (fn: () => Promise<AgileData>) => void;
const points = (list: StoryItem[]) =>
  list.reduce((s, x) => s + (x.points ?? 0), 0);
const hours = (h: number) => `${Math.round(h * 10) / 10} h`;

function Gauge({
  label,
  value,
  max,
  unit,
}: {
  label: string;
  value: number;
  max: number | null;
  unit: string;
}) {
  const over = max !== null && value > max;
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-muted">{label}</span>
        <span className={cn("font-data font-semibold", over && "text-rough")}>
          {value} {unit}
          {max !== null ? ` / ${max} ${unit}` : ""}
        </span>
      </div>
      <span
        className="h-2 overflow-hidden rounded-full bg-sunken"
        aria-hidden="true"
      >
        <span
          className={cn(
            "block h-full rounded-full",
            over ? "bg-rough" : "bg-accent",
          )}
          style={{ width: `${max ? Math.min(100, (100 * value) / max) : 0}%` }}
        />
      </span>
    </div>
  );
}

/**
 * Sprint Planning (lot CJ) : à gauche le backlog, à droite le sprint en préparation. Chaque
 * story ajoutée se découpe en tâches estimées en heures, sur place ; l'engagement se lit en
 * points (vélocité) et en heures (disponibilité de chacun). « Démarrer le sprint » le fige.
 */
export function SprintPlanningView({
  data,
  run,
  onOpen,
}: {
  data: AgileData;
  run: Run;
  onOpen: (id: string) => void;
}) {
  const qc = useQueryClient();
  const candidates = data.sprints.filter(
    (s) => s.kind === "sprint" && s.status !== "closed",
  );
  const [chosen, setChosen] = useState<string>(
    () =>
      (candidates.find((s) => s.status === "planned") ?? candidates[0])?.id ??
      "",
  );
  const sprint = candidates.find((s) => s.id === chosen) ?? candidates[0];
  const metrics = useQuery({
    queryKey: ["agile-metrics", data.project_id],
    queryFn: () => api.agile.metrics(data.project_id),
  });
  const plan = useQuery({
    queryKey: ["sprint-planning", sprint?.id],
    queryFn: () => api.agile.planning(sprint!.id),
    enabled: Boolean(sprint),
  });
  const [open, setOpen] = useState<string | null>(null);
  if (!sprint)
    return (
      <Card className="p-6 text-muted">{tr('Aucun sprint à planifier : planifiez-en un ci-dessus, puis composez-le ici selon la capacité de l’équipe.')}</Card>
    );
  const refresh = () =>
    qc.invalidateQueries({ queryKey: ["sprint-planning", sprint.id] });
  const velocity = metrics.data?.velocity.average ?? null;
  const inSprint = data.stories.filter((s) => s.sprint_id === sprint.id);
  const backlog = backlogOf(data.stories);
  const move = (s: StoryItem, to: SprintItem | null) =>
    run(async () => {
      const next = await api.agile.patchStory(s.id, {
        sprint_id: to?.id ?? null,
      });
      refresh();
      return next;
    });
  const p = plan.data;
  const otherActive = data.sprints.some(
    (s) => s.status === "active" && s.id !== sprint.id,
  );

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.4fr)] [&>*]:min-w-0">
      <Card className="flex flex-col self-start">
        <div className="border-b border-line px-4 py-3">
          <h2 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Backlog')}</h2>
          <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Par priorité. Ajoutez les stories prêtes du haut.')}</span>
        </div>
        <ol className="m-0 flex list-none flex-col p-0">
          {backlog.map((s) => (
            <li
              key={s.id}
              className="flex items-center gap-2 border-b border-line px-4 py-2 last:border-0"
            >
              <button
                type="button"
                onClick={() => onOpen(s.id)}
                className="min-w-0 flex-1 truncate text-left hover:text-accent"
              >
                <CodeMark code={s.code} fixed className="mr-1.5" />
                {s.title}
              </button>
              <Badge tone={s.points === null ? "swell" : "neutral"}>
                {s.points === null ? "?" : `${s.points}`}
              </Badge>
              {!s.ready && <Badge>{tr('pas prête')}</Badge>}
              {data.can_edit && (
                <Button
                  size="sm"
                  variant="secondary"
                  aria-label={tr('Ajouter {title} à {name}', { title: s.title, name: sprint.name })}
                  onClick={() => move(s, sprint)}
                >
                  →
                </Button>
              )}
            </li>
          ))}
          {!backlog.length && (
            <li className="px-4 py-3 text-muted">{tr('Backlog vide.')}</li>
          )}
        </ol>
      </Card>

      <div className="flex min-w-0 flex-col gap-4">
        <Card className="flex flex-col gap-3 p-4">
          <div className="flex flex-wrap items-center gap-3">
            {candidates.length > 1 ? (
              <span className="w-56">
                <Select
                  aria-label={tr('Sprint à planifier')}
                  value={sprint.id}
                  onChange={(e) => setChosen(e.target.value)}
                >
                  {candidates.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                      {s.status === "active" ? tr(' (en cours)') : ""}
                    </option>
                  ))}
                </Select>
              </span>
            ) : (
              <h2 className="m-0 text-[length:var(--sl-text)] font-semibold"><CodeMark code={sprint.code} />{sprint.name}</h2>
            )}
            <span className="text-[length:var(--sl-text-small)] text-muted">{tr('du {frDate} au {frDate2}{v}', { frDate: frDate(sprint.start_date), frDate2: frDate(sprint.end_date), v: p ? tr(' · {days} jours ouvrés', { days: p.days }) : "" })}</span>
            {data.can_edit && sprint.status === "planned" && (
              <Button
                className="ml-auto"
                disabled={otherActive || !inSprint.length}
                title={
                  otherActive
                    ? tr('Clôturez d’abord le sprint en cours')
                    : undefined
                }
                onClick={() =>
                  run(() =>
                    api.agile.patchSprint(sprint.id, { status: "active" }),
                  )
                }
              >{tr('Démarrer le sprint')}</Button>
            )}
          </div>
          {sprint.goal && (
            <p className="m-0 text-[length:var(--sl-text-small)]">{tr('Objectif : {goal}', { goal: sprint.goal })}</p>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <Gauge
              label={tr('Points engagés')}
              value={points(inSprint)}
              max={velocity}
              unit={tr('pts')}
            />
            <Gauge
              label={tr('Heures estimées')}
              value={Math.round(p?.hours ?? 0)}
              max={p ? Math.round(p.capacity) : null}
              unit="h"
            />
          </div>
          {p && (p.unestimated > 0 || p.unassigned_hours > 0) && (
            <p className="m-0 text-[length:var(--sl-text-small)] text-swell">
              {p.unestimated > 0
                ? tr('{unestimated} tâche{v} sans estimation', { unestimated: p.unestimated, v: p.unestimated > 1 ? "s" : "" })
                : ""}
              {p.unestimated > 0 && p.unassigned_hours > 0 ? " · " : ""}
              {p.unassigned_hours > 0
                ? tr('{hours} sans personne', { hours: hours(p.unassigned_hours) })
                : ""}
            </p>
          )}
        </Card>

        <Card className="flex flex-col">
          <div className="border-b border-line px-4 py-3">
            <h2 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Stories du sprint · découpage en tâches')}</h2>
            <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Ouvrez une story pour la découper : Entrée crée une tâche, Tab une sous-tâche, l’estimation se saisit en heures.')}</span>
          </div>
          {inSprint.map((s) => (
            <section key={s.id} className="border-b border-line last:border-0">
              <div className="flex items-center gap-2 px-4 py-2">
                <button
                  type="button"
                  aria-expanded={open === s.id}
                  onClick={() => setOpen(open === s.id ? null : s.id)}
                  className="w-5 text-muted hover:text-ink"
                  aria-label={tr('Découper {title}', { title: s.title })}
                >
                  {open === s.id ? "▾" : "▸"}
                </button>
                <button
                  type="button"
                  onClick={() => onOpen(s.id)}
                  className="min-w-0 flex-1 truncate text-left font-medium hover:text-accent"
                >
                  <CodeMark code={s.code} fixed className="mr-1.5 font-normal" />
                  {s.title}
                </button>
                <Badge>{tr('{v} pts', { v: s.points ?? "?" })}</Badge>
                <span className="text-[length:var(--sl-text-small)] text-muted">
                  {statusLabel[s.status]}
                </span>
                {data.can_edit && sprint.status === "planned" && (
                  <Button
                    size="sm"
                    variant="ghost"
                    aria-label={tr('Rendre {title} au backlog', { title: s.title })}
                    onClick={() => move(s, null)}
                  >
                    ←
                  </Button>
                )}
              </div>
              {open === s.id && (
                <div className="px-4 pb-3 pl-11">
                  <TaskLines
                    projectId={data.project_id}
                    holder={{ story_id: s.id }}
                    canUpdate={data.can_contribute}
                    canDelete={data.can_edit}
                    estimates
                    onChange={refresh}
                  />
                </div>
              )}
            </section>
          ))}
          {!inSprint.length && (
            <p className="m-0 px-4 py-3 text-muted">{tr('Aucune story : ajoutez-en depuis le backlog (→).')}</p>
          )}
        </Card>

        {p && (
          <Card className="flex flex-col">
            <div className="border-b border-line px-4 py-3">
              <h2 className="m-0 text-[length:var(--sl-text)] font-semibold">{tr('Capacité de l’équipe')}</h2>
              <span className="text-[length:var(--sl-text-small)] text-muted">{tr('Par défaut, 6 h par jour ouvré ; ajustez pour les congés et temps partiels.')}</span>
            </div>
            {p.people.map((person) => (
              <div
                key={person.user_id}
                className="grid grid-cols-[minmax(0,1fr)_88px_minmax(0,1.2fr)] items-center gap-3 border-b border-line px-4 py-2 last:border-0"
              >
                <span className="truncate">
                  {person.name}
                  <span className="block text-[length:var(--sl-text-min)] text-muted">
                    {tr('{tasks} tâche{v}', { tasks: person.tasks, v: person.tasks > 1 ? "s" : "" })}
                    {person.po && ` · ${tr('product owner, hors capacité')}`}
                  </span>
                  {data.can_edit && sprint.kind === 'sprint' && sprint.status !== 'closed' && (
                    <label className="flex items-center gap-1.5 text-[length:var(--sl-text-min)] text-muted">
                      <input
                        type="checkbox"
                        checked={person.po}
                        onChange={async (e) => {
                          try {
                            qc.setQueryData(['sprint-planning', sprint.id], await api.agile.setProductOwner(sprint.id, e.target.checked ? person.user_id : null))
                            await qc.invalidateQueries({ queryKey: ['agile', data.project_id] })
                          } catch (err) {
                            toast.error((err as Error).message)
                          }
                        }}
                      />
                      {tr('Product owner')}
                    </label>
                  )}
                </span>
                {data.can_edit ? (
                  <input
                    type="number"
                    min={0}
                    aria-label={tr('Capacité de {name} en heures', { name: person.name })}
                    defaultValue={person.capacity}
                    onBlur={async (e) => {
                      const v =
                        e.target.value === "" ? null : Number(e.target.value);
                      if (v === person.capacity) return;
                      try {
                        qc.setQueryData(
                          ["sprint-planning", sprint.id],
                          await api.agile.setCapacity(
                            sprint.id,
                            person.user_id,
                            v,
                          ),
                        );
                      } catch (err) {
                        toast.error((err as Error).message);
                      }
                    }}
                    className="h-8 rounded-ui-sm border border-line bg-surface px-2 text-right font-data"
                  />
                ) : (
                  <span className="text-right font-data">
                    {hours(person.capacity)}
                  </span>
                )}
                <Gauge
                  label=""
                  value={Math.round(person.assigned * 10) / 10}
                  max={person.capacity}
                  unit="h"
                />
              </div>
            ))}
          </Card>
        )}
      </div>
    </div>
  );
}

/**
 * Tableau du sprint par tâches (lot CJ) : un couloir par story, ses tâches avancent de colonne
 * en colonne. La story passe « Fini » quand ses tâches le sont et que le fini est respecté.
 */
export function SprintTaskBoard({
  data,
  sprint,
  onOpen,
  person = "",
}: {
  data: AgileData;
  sprint: SprintItem;
  onOpen: (id: string) => void;
  /** Filtre par personne (D7) : vide = tout le monde */
  person?: string;
}) {
  const qc = useQueryClient();
  const key = ["task-lines", data.project_id, { sprint_id: sprint.id }];
  const q = useQuery({
    queryKey: key,
    queryFn: () => api.items.list(data.project_id, { sprint_id: sprint.id }),
  });
  const [dragged, setDragged] = useState<string | null>(null);
  const phone = usePhone();
  const [picked, setPhoneCol] = useState<StoryStatus | null>(null);
  const stories = data.stories.filter((s) => s.sprint_id === sprint.id);
  const owner = new Map(stories.map((s) => [s.id, s.owner_id]));
  // Ses tâches, et celles des stories qu'elle porte que personne n'a prises (D7, D15)
  const items = (q.data ?? []).filter(
    (w) => !person || w.assignee_id === person || (!w.assignee_id && owner.get(w.story_id ?? "") === person),
  );
  const lanes = person ? stories.filter((s) => s.owner_id === person || items.some((w) => w.story_id === s.id)) : stories;
  // Au téléphone, « En cours » d'abord, sinon la première colonne qui a des tâches (audit du 16/11)
  const phoneCol: StoryStatus =
    picked ??
    (["doing", "todo", "done"] as StoryStatus[]).find((c) =>
      items.some((w) => !w.parent_id && w.status === c),
    ) ??
    "doing";
  const setStatus = async (w: TaskLine, to: StoryStatus) => {
    if (w.status === to || !data.can_contribute) return;
    qc.setQueryData<TaskLine[]>(key, (all) =>
      (all ?? []).map((x) => (x.id === w.id ? { ...x, status: to } : x)),
    );
    try {
      await api.items.patch(w.id, { status: to });
      qc.invalidateQueries({ queryKey: ["task-lines", data.project_id] });
      qc.invalidateQueries({ queryKey: ["me", "work"] });
    } catch (e) {
      toast.error((e as Error).message);
      qc.invalidateQueries({ queryKey: key });
    }
  };
  const drop = (e: DragEvent, to: StoryStatus) => {
    e.preventDefault();
    const w = items.find((x) => x.id === dragged);
    if (w) setStatus(w, to);
    setDragged(null);
  };
  const card = (w: TaskLine, c: StoryStatus) => {
    const subs = items.filter((x) => x.parent_id === w.id);
    return (
      <li
        key={w.id}
        draggable={data.can_contribute}
        onDragStart={(e) => {
          e.dataTransfer.setData("text/plain", w.id);
          setDragged(w.id);
        }}
        onDragEnd={() => setDragged(null)}
        className={`flex flex-col gap-1 ${itemBox} p-2`}
      >
        <span
          className={cn(
            "leading-snug",
            c === "done" && "text-muted line-through",
          )}
        >
          <CodeMark code={w.code} className="mr-1.5 font-normal" />{w.title}
        </span>
        <span className="flex items-center gap-2 text-[length:var(--sl-text-min)] text-muted">
          {w.estimate_hours !== null && (
            <span className="font-data">
              {hours(w.estimate_hours)}
            </span>
          )}
          {subs.length > 0 && (
            <span>{tr('{length}/{length2} sous-tâches', { length: subs.filter((x) => x.status === "done").length, length2: subs.length })}</span>
          )}
          <span className="ml-auto flex min-w-0 items-center gap-1">
            <Initials name={w.assignee_name} size={18} />
            <span className="truncate">{w.assignee_name ?? ""}</span>
          </span>
          {data.can_contribute && (
            <span className="flex">
              {c !== "todo" && (
                <button
                  type="button"
                  aria-label={tr('{title} : reculer', { title: w.title })}
                  onClick={() =>
                    setStatus(
                      w,
                      c === "done" ? "doing" : "todo",
                    )
                  }
                  className="inline-flex min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] items-center justify-center px-1 hover:text-ink"
                >
                  ←
                </button>
              )}
              {c !== "done" && (
                <button
                  type="button"
                  aria-label={tr('{title} : avancer', { title: w.title })}
                  onClick={() =>
                    setStatus(
                      w,
                      c === "todo" ? "doing" : "done",
                    )
                  }
                  className="inline-flex min-h-[var(--sl-target-min)] min-w-[var(--sl-target-min)] items-center justify-center px-1 hover:text-ink"
                >
                  →
                </button>
              )}
            </span>
          )}
        </span>
      </li>
    );

  };
  const cols = ["todo", "doing", "done"] as const;
  // Au téléphone (rc.13, étude gestion de projet G2) : une colonne à l'écran, comme le Kanban ;
  // on choisit le statut, les tâches restent rangées par story et avancent d'un appui
  if (phone) {
    const count = (c: StoryStatus) => items.filter((w) => !w.parent_id && w.status === c).length;
    return (
      <div className="flex flex-col gap-3">
        <Segmented
          label={tr('Statut des tâches du sprint')}
          value={phoneCol}
          options={cols.map((c) => [c, `${statusLabel[c]} · ${count(c)}`] as const)}
          onChange={setPhoneCol}
        />
        {count(phoneCol) === 0 && stories.length > 0 && (
          <p className="m-0 text-muted">{tr('Aucune tâche « {toLowerCase} » dans ce sprint.', { toLowerCase: statusLabel[phoneCol].toLowerCase() })}</p>
        )}
        {lanes.map((s) => {
          const mine = items.filter((w) => w.story_id === s.id && !w.parent_id && w.status === phoneCol);
          // Seules les stories qui ont des tâches dans ce statut : l'écran reste court
          if (!mine.length) return null;
          return (
            <section key={s.id} aria-label={s.title} className="flex flex-col gap-1.5 rounded-ui bg-sunken p-2">
              <button type="button" onClick={() => onOpen(s.id)} className="flex flex-col items-start gap-0.5 rounded-ui-sm p-1.5 text-left">
                <span className="font-semibold leading-snug"><CodeMark code={s.code} className="mr-1.5 font-normal" />{s.title}</span>
                {s.kind && s.kind !== "story" && <Badge>{kindLabel[s.kind]}</Badge>}
                <span className="text-[length:var(--sl-text-min)] text-muted">{tr('{v} pts · {toLowerCase}', { v: s.points ?? "?", toLowerCase: statusLabel[s.status].toLowerCase() })}</span>
              </button>
              <ul className="m-0 flex list-none flex-col gap-1.5 p-0">{mine.map((w) => card(w, phoneCol))}</ul>
            </section>
          );
        })}
        {!stories.length && <Card className="p-4 text-muted">{tr('Aucune story dans ce sprint.')}</Card>}
      </div>
    );
  }
  return (
    <div role="region" tabIndex={0} aria-label={tr('Tâches du sprint par état, défilant')} className="flex flex-col gap-2 overflow-x-auto">
      <div className="grid min-w-[760px] grid-cols-[220px_repeat(3,minmax(0,1fr))] gap-2 px-1 text-[length:var(--sl-text-small)] font-semibold text-muted">
        <span>{tr('Story')}</span>
        {cols.map((c) => (
          <span key={c}>
            {statusLabel[c]} ·{" "}
            {items.filter((w) => !w.parent_id && w.status === c).length}
          </span>
        ))}
      </div>
      {lanes.map((s) => {
        const mine = items.filter((w) => w.story_id === s.id && !w.parent_id);
        const done = mine.filter((w) => w.status === "done").length;
        return (
          <div
            key={s.id}
            className="grid min-w-[760px] grid-cols-[220px_repeat(3,minmax(0,1fr))] gap-2 rounded-ui bg-sunken p-2"
          >
            <button
              type="button"
              onClick={() => onOpen(s.id)}
              className="flex flex-col items-start gap-1 rounded-ui-sm p-1.5 text-left hover:bg-surface"
            >
              <span className="font-semibold leading-snug"><CodeMark code={s.code} className="mr-1.5 font-normal" />{s.title}</span>
              {s.kind && s.kind !== "story" && <Badge>{kindLabel[s.kind]}</Badge>}
              <span className="text-[length:var(--sl-text-min)] text-muted">{tr('{v} pts · {done}/{length} tâches · {toLowerCase}', { v: s.points ?? "?", done, length: mine.length, toLowerCase: statusLabel[s.status].toLowerCase() })}</span>
            </button>
            {cols.map((c) => (
              <ul
                key={c}
                aria-label={`${s.title} : ${statusLabel[c]}`}
                onDragOver={(e) => dragged && e.preventDefault()}
                onDrop={(e) => drop(e, c)}
                className="m-0 flex min-h-12 list-none flex-col gap-1.5 rounded-ui-sm p-1 p-0"
              >
                {mine
                  .filter((w) => w.status === c)
                  .map((w) => card(w, c))}
              </ul>
            ))}
          </div>
        );
      })}
      {!stories.length && (
        <Card className="p-4 text-muted">{tr('Aucune story dans ce sprint.')}</Card>
      )}
    </div>
  );
}
