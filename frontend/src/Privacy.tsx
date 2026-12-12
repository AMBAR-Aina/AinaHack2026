import symbolOnLight from "../../Brand/logo/symbol/svg/falc-symbol-on-light.svg";

const sections = [
  {
    title: "Què recollim",
    body: "El correu del teu compte, quan entres amb correu o amb Google. El text que verifiques, la transcripció de l'àudio i el text que surt a la pantalla, amb el veredicte i les fonts. Si demanes ser provador, el teu correu.",
  },
  {
    title: "Què no desem",
    body: "Les captures de pantalla i l'àudio en directe es fan servir només per verificar i no es desen.",
  },
  {
    title: "Per a què ho fem servir",
    body: "Per verificar afirmacions, mostrar-te el teu historial i millorar Falç. No venem les teves dades ni les fem servir per a publicitat.",
  },
  {
    title: "Qui les tracta",
    body: "Supabase desa el compte i l'historial. Vercel allotja el servei. OpenAI, Google, ElevenLabs i el Barcelona Supercomputing Center analitzen el text, les imatges i l'àudio per fer cada verificació.",
  },
  {
    title: "Els teus drets",
    body: "Pots demanar una còpia de les teves dades o que les esborrem escrivint a hola@falc.cat. Si esborrem el compte, també s'esborra el teu historial.",
  },
];

export function Privacy() {
  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <a href="/">
        <img alt="Falç" className="h-10" src={symbolOnLight} />
      </a>
      <h1 className="mt-10 font-display text-[30px]/[34px] font-bold tracking-[-0.9px]">
        Privacitat
      </h1>
      <p className="mt-3 text-[15px]/[22px] text-grey">
        Darrera actualització: 12 de desembre de 2026
      </p>
      {sections.map((section) => (
        <section className="mt-10" key={section.title}>
          <h2 className="font-display text-[20px]/[26px] font-bold">
            {section.title}
          </h2>
          <p className="mt-3 text-[15px]/[24px]">{section.body}</p>
        </section>
      ))}
    </main>
  );
}
