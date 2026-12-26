import { type FormEvent, useState } from 'react';

type Props = {
  busy: boolean;
  submitLabel?: string;
  onSubmit: (code: string) => void;
};

export default function TotpForm({ busy, submitLabel = 'Verificar', onSubmit }: Props) {
  const [code, setCode] = useState('');

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(code);
  }

  return (
    <form onSubmit={submit}>
      <label htmlFor="totp">Código de 6 dígitos</label>
      <input
        id="totp"
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]{6}"
        maxLength={6}
        required
        value={code}
        onChange={(event) => setCode(event.target.value)}
      />
      <button type="submit" disabled={busy}>
        {submitLabel}
      </button>
    </form>
  );
}
