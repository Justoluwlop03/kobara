import { SparkIcon } from "@/components/Icons";

export function ComingSoon({ title, phase, text }: { title: string; phase: number; text: string }) {
  return (
    <div>
      <h1 className="text-3xl font-extrabold tracking-tight text-brand">{title}</h1>
      <div className="relative mt-8 max-w-xl overflow-hidden rounded-3xl bg-white p-8 shadow-sm ring-1 ring-slate-200">
        <div className="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-accent/10 blur-2xl" />
        <span className="relative grid h-12 w-12 place-items-center rounded-2xl bg-accent-soft text-accent">
          <SparkIcon className="h-6 w-6" />
        </span>
        <p className="relative mt-5 text-lg font-bold text-brand">Arrives in Phase {phase}</p>
        <p className="relative mt-1 leading-relaxed text-slate-600">{text}</p>
      </div>
    </div>
  );
}
