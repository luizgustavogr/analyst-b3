import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { forum } from "../api/client";
import type { ForumReply, ForumTopic } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { NicknameField } from "../components/forum";
import { Bone } from "../components/Skeleton";
import { readAdminToken } from "../lib/adminToken";
import { ago, formatDateTime } from "../lib/format";
import { useNicknameState } from "../lib/nickname";

/**
 * Posts are plain text: React escapes them, and they are never rendered as HTML or
 * Markdown, nor are their links made clickable (see backend/app/api/forum.py).
 */
function PostText({ text }: { text: string }) {
  return <p className="text-[0.9375rem] leading-relaxed break-words whitespace-pre-line text-ink">{text}</p>;
}

/** "Denunciar": one click, then it says so; the API counts each person once. */
function ReportButton({ kind, id }: { kind: "topics" | "replies"; id: number }) {
  const queryClient = useQueryClient();
  const report = useMutation({
    mutationFn: () => forum.report(kind, id),
    onSuccess: (r) => {
      if (r.hidden) void queryClient.invalidateQueries({ queryKey: ["forum"] });
    },
  });
  if (report.isSuccess) return <span className="label">denúncia enviada</span>;
  return (
    <button
      type="button"
      className="label transition-colors duration-150 hover:text-danger"
      disabled={report.isPending}
      onClick={() => {
        if (window.confirm("Denunciar esta publicação para a moderação?")) report.mutate();
      }}
    >
      denunciar
    </button>
  );
}

function AdminButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="label text-accent transition-colors duration-150 hover:text-ink">
      {label}
    </button>
  );
}

function Reply({
  r,
  topic,
  admin,
  refresh,
}: {
  r: ForumReply;
  topic: ForumTopic;
  admin: boolean;
  refresh: () => void;
}) {
  const solution = topic.solution_reply_id === r.id;
  if (r.hidden && !admin) {
    return (
      <li className="border-l-2 border-l-line px-4 py-3 text-sm text-faint italic">Resposta removida pela moderação.</li>
    );
  }
  return (
    <li
      id={`resposta-${r.id}`}
      className={`border-l-2 px-4 py-3.5 ${
        solution ? "border-l-pos bg-pos-soft/40" : r.is_staff ? "border-l-accent" : "border-l-line-strong"
      } ${r.hidden ? "opacity-60" : ""}`}
    >
      <div className="mb-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-medium text-ink">{r.nickname}</span>
        {r.is_staff && <span className="label border border-accent/50 bg-accent-soft px-1.5 text-accent">Equipe</span>}
        {solution && <span className="label text-pos">✓ solução</span>}
        {r.hidden && <span className="label text-danger">oculta</span>}
        <span className="text-xs text-faint" title={formatDateTime(r.created_at)}>
          {ago(r.created_at)}
        </span>
        <span className="ml-auto flex gap-3">
          {admin && (
            <>
              <AdminButton
                label={solution ? "desmarcar solução" : "marcar solução"}
                onClick={() => void forum.markSolution(topic.id, solution ? null : r.id).then(refresh)}
              />
              <AdminButton
                label={r.hidden ? "restaurar" : "ocultar"}
                onClick={() => void forum.moderate("replies", r.id, !r.hidden).then(refresh)}
              />
            </>
          )}
          {!admin && <ReportButton kind="replies" id={r.id} />}
        </span>
      </div>
      <PostText text={r.body ?? ""} />
    </li>
  );
}

function ReplyForm({ topicId, admin, onPosted }: { topicId: number; admin: boolean; onPosted: () => void }) {
  const [nickname, setNickname] = useNicknameState();
  const [body, setBody] = useState("");
  const send = useMutation({
    mutationFn: () => forum.reply(topicId, body, nickname),
    onSuccess: () => {
      setBody("");
      onPosted();
    },
  });
  const valid = body.trim().length >= 2 && nickname.trim().length >= 2;
  return (
    <form
      className="card"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid && !send.isPending) send.mutate();
      }}
    >
      <div className="card-head">
        <span className="label text-ink">Responder</span>
        {admin && <span className="label text-accent">você responde como Equipe</span>}
      </div>
      <div className="space-y-3 p-4">
        <label className="block">
          <span className="sr-only">Sua resposta</span>
          <textarea
            className="block w-full resize-y border border-line-strong bg-panel px-3 py-2 text-ink transition-colors duration-150 placeholder:text-faint focus:border-accent focus:outline-none"
            rows={4}
            maxLength={4000}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Escreva sua resposta (texto simples)."
          />
        </label>
        <div className="grid items-end gap-3 sm:grid-cols-[16rem_1fr]">
          <NicknameField value={nickname} onChange={setNickname} />
          <div className="flex justify-end">
            <button type="submit" disabled={!valid || send.isPending} className="btn btn-primary">
              {send.isPending ? "Enviando…" : "Responder"}
            </button>
          </div>
        </div>
        {send.isError && <ErrorMessage error={send.error} limitOf="publicações" />}
      </div>
    </form>
  );
}

export function ForumTopicPage() {
  const id = Number(useParams().id);
  const queryClient = useQueryClient();
  const admin = readAdminToken() !== "";
  const topic = useQuery({
    queryKey: ["forum", "topic", id, admin],
    queryFn: () => forum.topic(id),
    enabled: Number.isInteger(id),
  });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["forum"] });

  const back = (
    <Link to="/forum" className="label link inline-block hover:text-ink">
      ← Fórum de dúvidas
    </Link>
  );

  if (topic.isPending) {
    return (
      <div className="space-y-6" aria-busy="true">
        {back}
        <div className="card space-y-3 p-6">
          <Bone className="h-6 w-2/3" />
          <Bone className="h-4 w-full" />
          <Bone className="h-4 w-4/5" />
        </div>
      </div>
    );
  }
  if (topic.isError) {
    return (
      <div className="space-y-6">
        {back}
        <ErrorMessage error={topic.error} />
      </div>
    );
  }

  const t = topic.data;
  return (
    <div className="space-y-6">
      {back}
      <article className="card border-t-2 border-t-accent">
        <div className="card-head">
          <span className="flex items-center gap-2.5">
            <span className="num border border-line-strong px-1.5 py-px text-[0.7rem] text-muted">{t.ticker ?? "GERAL"}</span>
            {t.solved && <span className="label text-pos">✓ resolvido</span>}
            {t.hidden && <span className="label text-danger">oculto</span>}
          </span>
          <span className="flex gap-3">
            {admin ? (
              <AdminButton
                label={t.hidden ? "restaurar tópico" : "ocultar tópico"}
                onClick={() => void forum.moderate("topics", t.id, !t.hidden).then(refresh)}
              />
            ) : (
              <ReportButton kind="topics" id={t.id} />
            )}
          </span>
        </div>
        <div className="p-6">
          <h1 className="text-xl font-semibold tracking-tight text-ink sm:text-2xl">{t.title}</h1>
          <p className="mt-1 mb-4 text-xs text-faint">
            por <span className="text-muted">{t.nickname}</span> ·{" "}
            <span title={formatDateTime(t.created_at)}>{ago(t.created_at)}</span>
          </p>
          <PostText text={t.body} />
        </div>
      </article>

      <section>
        <h2 className="label mb-3 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
          {t.replies.length} {t.replies.length === 1 ? "resposta" : "respostas"}
        </h2>
        {t.replies.length > 0 ? (
          <ul className="card divide-y divide-line">
            {t.replies.map((r) => (
              <Reply key={r.id} r={r} topic={t} admin={admin} refresh={refresh} />
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">Ninguém respondeu ainda.</p>
        )}
      </section>

      <ReplyForm topicId={t.id} admin={admin} onPosted={refresh} />
    </div>
  );
}
