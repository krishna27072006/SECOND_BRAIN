import { Brand, Sculpture } from "@/components/brand";

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <main className="grid min-h-dvh grid-rows-[auto_1fr] lg:grid-rows-1 lg:grid-cols-2 p-0 lg:p-4">
      <section className="flex flex-col lg:rounded-2xl lg:border lg:bg-art p-6 sm:p-9 lg:p-11">
        <Brand />
        <div className="hidden lg:flex flex-1 flex-col justify-center items-center pb-8 enter">
          <Sculpture />
          <p className="text-[clamp(26px,2.45vw,42px)] leading-tight tracking-[-.05em] font-medium text-center">
            A quiet place for your ideas.
          </p>
          <p className="text-muted mt-3 text-center text-[15px]">
            Keep your notes and PDFs together in one private library.
          </p>
        </div>
      </section>
      <section className="flex items-center justify-center px-6 pt-7 pb-24 lg:py-12">
        <div className="w-full max-w-[386px]">{children}</div>
      </section>
    </main>
  );
}
