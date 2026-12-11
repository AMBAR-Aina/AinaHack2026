import { useMutation } from "@tanstack/react-query";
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
    <section
      aria-labelledby="sign-in-heading"
      className="mx-auto max-w-sm space-y-4"
    >
      <div>
        <p className="eyebrow">Àmbar</p>
        <h1 id="sign-in-heading" className="screen-title">
          {mode === "sign-in" ? "Entra." : "Crea un compte."}
        </h1>
      </div>
      <form
        className="editor-card"
        onSubmit={(event) => {
          event.preventDefault();
          setNotice("");
          submit.mutate();
        }}
      >
        <label className="text-sm font-bold" htmlFor="email">
          Correu electrònic
        </label>
        <input
          autoComplete="email"
          className="rounded-xl border border-stone-200 bg-[#faf8f2] p-3"
          id="email"
          onChange={(event) => setEmail(event.target.value)}
          required
          type="email"
          value={email}
        />
        <label className="text-sm font-bold" htmlFor="password">
          Contrasenya
        </label>
        <input
          autoComplete={
            mode === "sign-in" ? "current-password" : "new-password"
          }
          className="rounded-xl border border-stone-200 bg-[#faf8f2] p-3"
          id="password"
          minLength={mode === "sign-up" ? 6 : 1}
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <button
          className="primary-button"
          disabled={submit.isPending}
          type="submit"
        >
          {mode === "sign-in" ? "Entra" : "Crea el compte"}
        </button>
        <button
          className="secondary-button"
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
      <div aria-live="polite" className="text-sm">
        {notice && <p>{notice}</p>}
        {submit.isError && <p role="alert">{submit.error.message}</p>}
      </div>
    </section>
  );
}
