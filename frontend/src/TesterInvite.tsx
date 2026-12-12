import { useMutation } from "@tanstack/react-query";
import { ArrowRight, Check, LoaderCircle, Mail } from "lucide-react";
import { useState } from "react";
import { inviteTester } from "./api";
import {
  AppleLogo,
  ButtonLink,
  type ButtonTone,
  buttonToneClasses,
} from "./LandingParts";
import { copy } from "./landingCopy";

const testflightAppUrl = "https://apps.apple.com/app/testflight/id899247664";

function focusOnMount(input: HTMLInputElement | null) {
  input?.focus();
}

export function TesterInvite({
  label,
  tone,
}: {
  label: string;
  tone: ButtonTone;
}) {
  const [isOpen, setIsOpen] = useState(false);
  const [email, setEmail] = useState("");
  const invite = useMutation({ mutationFn: inviteTester });
  return invite.isSuccess ? (
    <ButtonLink href={testflightAppUrl} icon={Check} tone={tone}>
      {copy.testflight}
    </ButtonLink>
  ) : isOpen ? (
    <form
      className={`flex min-h-11 items-stretch overflow-hidden rounded-button border bg-white ${invite.isError ? "border-fals" : "border-line"}`}
      onSubmit={(event) => {
        event.preventDefault();
        invite.mutate(email);
      }}
    >
      <label className="flex items-center gap-2 pl-4 text-grey">
        <Mail aria-hidden="true" size={16} />
        <input
          aria-invalid={invite.isError}
          aria-label={label}
          autoComplete="email"
          className="w-52 bg-transparent py-2 pr-2 text-[15px] text-ink outline-none"
          onChange={(event) => setEmail(event.target.value)}
          ref={focusOnMount}
          required
          type="email"
          value={email}
        />
      </label>
      <button
        aria-label="Envia"
        className={`${buttonToneClasses[tone]} rounded-none`}
        disabled={invite.isPending}
        type="submit"
      >
        {invite.isPending ? (
          <LoaderCircle aria-hidden="true" className="animate-spin" size={16} />
        ) : (
          <ArrowRight aria-hidden="true" size={16} />
        )}
      </button>
    </form>
  ) : (
    <button
      className={buttonToneClasses[tone]}
      onClick={() => setIsOpen(true)}
      type="button"
    >
      <AppleLogo aria-hidden="true" size={16} strokeWidth={2} />
      {label}
    </button>
  );
}
