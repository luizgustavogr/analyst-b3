import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { forum } from "../api/client";
import type { ForumTopicSummary } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { NicknameField } from "../components/forum";
import { Bone } from "../components/Skeleton";
import { readAdminToken } from "../lib/adminToken";
import { COMPANIES } from "../lib/companies";
import { pick } from "../i18n";
import { forumTexts } from "../i18n/forum";
import { ago } from "../lib/format";
import { useNicknameState as useNickname } from "../lib/nickname";

// "GERAL" asks the API for topics with no company.
const filters = () => [
  { value: null, label: pick(forumTexts).all },
  { value: "GERAL", label: pick(forumTexts).general },
  ...COMPANIES.map((c) => ({ value: c.ticker, label: c.ticker })),
];

function TickerTag({ ticker }: { ticker: string | null }) {
  return (
    <span className="num border border-line-strong px-1.5 py-px text-[0.7rem] text-muted">{ticker ?? pick(forumTexts).generalTag}</span>
  );
}

function TopicRow({ t }: { t: ForumTopicSummary }) {
  const x = pick(forumTexts);
  return (
    <li>
      <Link
        to={`/forum/${t.id}`}
        className="group grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 px-4 py-3.5 transition-colors duration-150 hover:bg-surface"
      >
        {/* On phones the title wraps; from sm up it stays on one line. */}
        <span className="flex min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1 sm:flex-nowrap">
          <TickerTag ticker={t.ticker} />
          <span className="min-w-0 font-medium text-ink group-hover:text-accent sm:truncate">{t.title}</span>
          {t.solved && <span className="label shrink-0 text-pos">{x.solved}</span>}
          {t.hidden && <span className="label shrink-0 text-danger">{x.hidden}</span>}
        </span>
        <span className="num row-span-2 text-right text-sm text-ink">
          {t.reply_count}
          <span className="label block">{x.replies(t.reply_count)}</span>
        </span>
        <span className="text-xs text-faint">
          {x.by} <span className="text-muted">{t.nickname}</span> · {ago(t.last_activity_at)}
        </span>
      </Link>
    </li>
  );
}

function NewTopicForm({ onDone }: { onDone: () => void }) {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [nickname, setNickname] = useNickname();
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [ticker, setTicker] = useState<string>("");
  const create = useMutation({
    mutationFn: () => forum.createTopic({ title, body, nickname, ticker: ticker || null }),
    onSuccess: (topic) => {
      void queryClient.invalidateQueries({ queryKey: ["forum"] });
      onDone();
      void navigate(`/forum/${topic.id}`);
    },
  });
  const valid = title.trim().length >= 5 && body.trim().length >= 2 && nickname.trim().length >= 2;
  const t = pick(forumTexts);
  const field =
    "block w-full border border-line-strong bg-panel px-3 py-2 text-ink transition-colors duration-150 placeholder:text-faint focus:border-accent focus:outline-none";

  return (
    <form
      className="card enter border-t-2 border-t-accent"
      onSubmit={(e) => {
        e.preventDefault();
        if (valid && !create.isPending) create.mutate();
      }}
    >
      <div className="card-head">
        <span className="label text-ink">{t.newTopic}</span>
        <span className="label">{t.plainText}</span>
      </div>
      <div className="grid gap-4 p-4 sm:grid-cols-[1fr_12rem]">
        <label className="block">
          <span className="label">{t.title}</span>
          <input
            className={`${field} mt-1`}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            maxLength={120}
            placeholder={t.titlePlaceholder}
          />
        </label>
        <label className="block">
          <span className="label">{t.company}</span>
          <select className={`${field} mt-1`} value={ticker} onChange={(e) => setTicker(e.target.value)}>
            <option value="">{t.generalOption}</option>
            {COMPANIES.map((c) => (
              <option key={c.ticker} value={c.ticker}>
                {c.ticker} · {c.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block sm:col-span-2">
          <span className="label">{t.question}</span>
          <textarea
            className={`${field} mt-1 resize-y`}
            rows={5}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            maxLength={4000}
            placeholder={t.questionPlaceholder}
          />
        </label>
        <NicknameField value={nickname} onChange={setNickname} />
        <div className="flex items-end justify-end gap-3 sm:col-span-1">
          <button type="button" onClick={onDone} className="btn btn-secondary">
            {t.cancel}
          </button>
          <button type="submit" disabled={!valid || create.isPending} className="btn btn-primary">
            {create.isPending ? t.publishing : t.publish}
          </button>
        </div>
      </div>
      {create.isError && (
        <div className="px-4 pb-4">
          <ErrorMessage error={create.error} limitOf={t.posts} />
        </div>
      )}
    </form>
  );
}

export function ForumPage() {
  const [params, setParams] = useSearchParams();
  const ticker = params.get("empresa");
  const [writing, setWriting] = useState(false);
  const admin = readAdminToken() !== "";
  const topics = useInfiniteQuery({
    queryKey: ["forum", "topics", ticker, admin],
    queryFn: ({ pageParam }) => forum.topics(ticker, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((n, p) => n + p.topics.length, 0);
      return loaded < last.total ? loaded : undefined;
    },
  });
  const rows = topics.data?.pages.flatMap((p) => p.topics) ?? [];
  const total = topics.data?.pages[0]?.total;
  const t = pick(forumTexts);

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="label flex items-center gap-2">
            <span className="text-accent">●</span> {t.eyebrow}
          </p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-ink sm:text-[2rem]">{t.heading}</h1>
          <p className="mt-1.5 max-w-2xl text-sm text-muted">
            {t.leadBefore} <span className="label text-accent">{t.team}</span>.
          </p>
        </div>
        {!writing && (
          <button type="button" className="btn btn-primary" onClick={() => setWriting(true)}>
            {t.addTopic}
          </button>
        )}
      </div>

      {writing && <NewTopicForm onDone={() => setWriting(false)} />}

      <section className="card">
        <div className="card-head flex-wrap">
          <div className="flex flex-wrap gap-1.5" role="group" aria-label={t.filter}>
            {filters().map((f) => {
              const active = ticker === f.value;
              return (
                <button
                  key={f.label}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setParams(f.value ? { empresa: f.value } : {})}
                  className={`border px-2 py-0.5 font-mono text-[0.7rem] tracking-[0.06em] uppercase transition-colors duration-150 ${
                    active ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:text-ink"
                  }`}
                >
                  {f.label}
                </button>
              );
            })}
          </div>
          {total !== undefined && (
            <span className="label">
              {t.topics(total)}
            </span>
          )}
        </div>

        {topics.isPending ? (
          <ul className="divide-y divide-line" aria-busy="true">
            {Array.from({ length: 4 }, (_, i) => (
              <li key={i} className="space-y-2 px-4 py-4">
                <Bone className="h-4 w-2/3" />
                <Bone className="h-3 w-1/3" />
              </li>
            ))}
          </ul>
        ) : topics.isError ? (
          <div className="p-4">
            <ErrorMessage error={topics.error} />
          </div>
        ) : rows.length === 0 ? (
          <div className="px-4 py-10 text-center">
            <p className="text-ink">{t.none(Boolean(ticker))}</p>
            <p className="mt-1 text-sm text-muted">{t.start}</p>
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {rows.map((row) => (
              <TopicRow key={row.id} t={row} />
            ))}
          </ul>
        )}

        {topics.hasNextPage && (
          <div className="border-t border-line p-3 text-center">
            <button
              type="button"
              className="btn btn-secondary"
              disabled={topics.isFetchingNextPage}
              onClick={() => void topics.fetchNextPage()}
            >
              {topics.isFetchingNextPage ? t.loading : t.more}
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
