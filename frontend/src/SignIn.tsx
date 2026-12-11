import { useMutation } from "@tanstack/react-query";
import { CircleExclamationPoint } from "lucide-react";
import { useState } from "react";
import { type Session, signIn, signUp } from "./api";

export function SignIn({
  onSignedIn,
}: {
  onSignedIn: (session: Session) => void;
}) {
  const [mode, setMode] = useState<"sign-in" | "sign-up">("sign-in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [notice, setNotice] = useState("");

  const submit = useMutation({
    mutationFn: async () => {
      if (mode === "sign-up") {
        await signUp(email, password);
        setNotice(
          "Compte creat. Si t'ha arribat un correu de confirmació, confirma'l i després entra.",
        );
        setMode("sign-in");
      } else {
        onSignedIn(await signIn(email, password));
      }
    },
  });

  return (
    <main className="mx-auto max-w-sm space-y-6 px-4 pt-12 pb-20 sm:pt-16">
      <div>
        <p className="eyebrow">Falç Studio</p>
        <h1
          className="mt-3 font-display text-[28px]/[32px] font-bold tracking-[-0.8px]"
          id="sign-in-heading"
        >
          {mode === "sign-in" ? "Entra." : "Crea un compte."}
        </h1>
        <p className="mt-3 text-[15px]/[22px] text-grey">
          Accedeix a Studio, al widget en directe i al tauler d'anàlisi.
        </p>
      </div>
      <form
        aria-labelledby="sign-in-heading"
        className="card-large space-y-3 p-5 sm:p-6"
        onSubmit={(event) => {
          event.preventDefault();
          setNotice("");
          submit.mutate();
        }}
      >
        <label className="label block text-grey" htmlFor="email">
          Correu electrònic
        </label>
        <input
          autoComplete="email"
          className="w-full rounded-[14px] border border-line bg-paper p-3 text-[15px] focus:border-ampolla-2"
          id="email"
          onChange={(event) => setEmail(event.target.value)}
          required
          type="email"
          value={email}
        />
        <label className="label block text-grey" htmlFor="password">
          Contrasenya
        </label>
        <input
          autoComplete={
            mode === "sign-in" ? "current-password" : "new-password"
          }
          className="w-full rounded-[14px] border border-line bg-paper p-3 text-[15px] focus:border-ampolla-2"
          id="password"
          minLength={mode === "sign-up" ? 6 : 1}
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <button
          className="button-primary mt-2 w-full"
          disabled={submit.isPending}
          type="submit"
        >
          {mode === "sign-in" ? "Entra" : "Crea el compte"}
        </button>
        <button
          className="button-secondary w-full"
          onClick={() => {
            setNotice("");
            submit.reset();
            setMode(mode === "sign-in" ? "sign-up" : "sign-in");
          }}
          type="button"
        >
          {mode === "sign-in"
            ? "No tens compte? Crea'n un"
            : "Ja tens compte? Entra"}
        </button>
      </form>
      <div aria-live="polite" className="space-y-3 text-sm">
        {notice && <p className="card p-4 text-grey">{notice}</p>}
        {submit.isError && (
          <p className="card flex items-center gap-3 p-4" role="alert">
            <CircleExclamationPoint
              aria-hidden="true"
              className="size-5 shrink-0 text-fusta-dark"
            />
            {submit.error.message}
          </p>
        )}
      </div>
    </main>
  );
}
