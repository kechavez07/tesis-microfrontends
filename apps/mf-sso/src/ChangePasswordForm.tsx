import { type FormEvent, useState } from 'react';

type Props = {
  busy: boolean;
  onSubmit: (current: string, next: string, repeated: string) => void;
};

export default function ChangePasswordForm({ busy, onSubmit }: Props) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [repeated, setRepeated] = useState('');

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit(current, next, repeated);
  }

  return (
    <form onSubmit={submit}>
      <label htmlFor="current-password">Contraseña actual</label>
      <input
        id="current-password"
        type="password"
        autoComplete="current-password"
        maxLength={256}
        required
        value={current}
        onChange={(event) => setCurrent(event.target.value)}
      />
      <label htmlFor="new-password">Contraseña nueva</label>
      <input
        id="new-password"
        type="password"
        autoComplete="new-password"
        aria-describedby="password-policy"
        maxLength={256}
        required
        value={next}
        onChange={(event) => setNext(event.target.value)}
      />
      <p id="password-policy">Entre 12 y 256 caracteres, distinta de la actual.</p>
      <label htmlFor="repeated-password">Repita la contraseña nueva</label>
      <input
        id="repeated-password"
        type="password"
        autoComplete="new-password"
        maxLength={256}
        required
        value={repeated}
        onChange={(event) => setRepeated(event.target.value)}
      />
      <button type="submit" disabled={busy}>
        Cambiar contraseña
      </button>
    </form>
  );
}
